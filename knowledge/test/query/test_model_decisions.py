"""TEST-166 / SC-166 内存回放真实 SDK 消息转换与完整候选决策，不建立模型连接。"""
import json
from types import SimpleNamespace

import pytest
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_openai import ChatOpenAI
from openai.types.chat import ChatCompletion

from knowledge.processor.query_process.agent.service import DecisionService
from knowledge.test.query.agent_samples import SamplePlanner
from knowledge.test.query.decision_samples import DecisionLab, chain, resolve_decision
from knowledge.test.query.test_agent_tools import run
from knowledge.test.query.test_decision_service import ChangingJudge, ConfirmReview, semantic_catalog


PRIVATE = "SYNTH_PRIVATE_MODEL_REFUSAL"


class PacketModel(BaseChatModel):
    """仅用内存生成 ChatResult。由 LangChain 的 invoke 自动合并结束元数据。"""
    packet: ChatCompletion

    @property
    def _llm_type(self):
        return "offline-replay"

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        return ChatOpenAI._create_chat_result(SimpleNamespace(model_name="SYNTH"), self.packet)


class Replay:
    def __init__(self, sample, reject):
        self.sample = sample
        self.refusal = PRIVATE if reject else None
        self.receipts = []

    def invoke(self, messages):
        body = self.sample.invoke(messages).content
        packet = ChatCompletion.model_validate({
            "id": "offline", "created": 1, "object": "chat.completion", "model": "SYNTH",
            "choices": [{"index": 0, "finish_reason": "stop", "message": {
                "role": "assistant", "content": body, "refusal": self.refusal}}],
        })
        message = PacketModel(packet=packet).invoke(messages)
        # 在模型外断言转换结果，避免结构化层将 SDK 断言失败当作正常拒绝。
        self.receipts.append((type(message), message.response_metadata["finish_reason"],
                              message.additional_kwargs["refusal"], message.content == body))
        return message

    def check(self, calls):
        assert self.receipts == [(AIMessage, "stop", self.refusal, True)] * calls


@pytest.mark.parametrize("reject, code, attempts, counts", [
    ("none", "yes", 4, (1, 1, 1)),
    ("planner", "failed", 0, (1, 0, 0)),
    ("judge", "unknown", 5, (1, 1, 0)),
    ("verifier", "unknown", 4, (1, 1, 1)),
])
def test_model_decisions_semantic(isolated, monkeypatch, caplog, reject, code, attempts, counts):
    """TEST-166 / SC-166 拒绝的规划零派发，未通过的语义原句无肯定答案及写入资格。"""
    lab = DecisionLab(catalog=semantic_catalog)
    lab.install(monkeypatch)
    planner = Replay(SamplePlanner(), reject == "planner")
    judge = Replay(ChangingJudge("supports"), reject == "judge")
    verifier = Replay(ConfirmReview(), reject == "verifier")
    progress = []
    service = DecisionService(run(), planner, judge=judge, verifier=verifier, progress=progress.append)
    out = service.respond(chain("D2"))
    assert out.code == code and out.attempts == attempts
    assert out.eligible is (reject == "none")
    assert PRIVATE not in repr((out, progress)) + caplog.text
    for client, count in zip((planner, judge, verifier), counts, strict=True):
        client.check(count)
    assert service.budget.calls == sum(counts)
    if reject == "none":
        assert len(out.citations) == 4 and "指定条件下可行" in out.text
    else:
        assert not any(c.goal == "g2" for c in out.citations)
        assert "指定条件下可行" not in out.text
        if reject == "planner":
            assert not lab.calls


class FactWriter:
    def invoke(self, messages):
        payload = json.loads(messages[-1].content)
        goal, = payload["goals"]
        clip, = payload["evidence"]
        draft = {"conclusion": "facts", "claims": [
            {"target": goal, "status": "supports", "refs": [clip["ref"]]}]}
        return SimpleNamespace(content=json.dumps(draft, ensure_ascii=False))


@pytest.mark.parametrize("reject", [False, True])
def test_model_decisions_writer(isolated, monkeypatch, caplog, reject):
    """TEST-166 / SC-166 A1 的合法草稿和相同正文加拒绝信号必须产生不同的发布资格。"""
    lab = DecisionLab()
    lab.install(monkeypatch)
    writer = Replay(FactWriter(), reject)
    service = DecisionService(run(), SamplePlanner(), writer=writer)
    out = service.respond(resolve_decision("A1 有哪些接口"))
    writer.check(1)
    assert service.budget.calls == out.attempts == 1 and out.corrections == 0
    assert out.eligible is not reject
    assert PRIVATE not in repr(out) + caplog.text
    if reject:
        assert out.code == "unknown" and not out.citations and "USB-A" not in out.text
    else:
        assert out.code == "facts" and len(out.citations) == 1 and "USB-A" in out.text
