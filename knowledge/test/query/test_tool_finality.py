"""SC-164，受控工具校验模型回复后才允许向量编码、实体对齐和检索。"""
from types import SimpleNamespace

import pytest
from langchain_core.messages import AIMessage, AIMessageChunk

from knowledge.processor.query_process.agent.context import Budget
from knowledge.processor.query_process.nodes.query_kg import QueryKgNode
from knowledge.processor.query_process.nodes.search_embedding_hyde import SearchEmbeddingHydeNode
from knowledge.test.query.phase2_fixtures import Lab
from knowledge.test.query.test_agent_model_limits import _cost
from knowledge.test.query.test_agent_tools import action, run


@pytest.fixture
def lab(isolated, monkeypatch):
    instance = Lab()
    instance.install(monkeypatch)
    return instance


def _body(tool):
    return '{"entities":["接口"]}' if tool == "kg" else "SYNTH-HYPOTHESIS"


def _reply(tool, case):
    body = _body(tool)
    fields = dict(content=body, response_metadata={"finish_reason": "stop"})
    if case == "refusal":
        return AIMessage(**fields, additional_kwargs={"refusal": "SYNTH_PRIVATE"})
    if case == "action":
        return AIMessage(**fields, tool_calls=[dict(name="SYNTH_PRIVATE", id="1", args={})])
    if case == "invalid_action":
        return AIMessage(**fields, invalid_tool_calls=[
            dict(name="lookup", id="1", args="{", error="SYNTH_PRIVATE")])
    if case == "incomplete":
        fields["response_metadata"]["status"] = "incomplete"
        return AIMessage(**fields)
    if case == "chunk":
        return AIMessageChunk(**fields)
    if case == "unfinished":
        return AIMessage(content=body)
    if case == "empty_metadata":
        return SimpleNamespace(content=body, response_metadata={})
    if case == "legacy_refusal":
        return SimpleNamespace(content=body, additional_kwargs={"refusal": "SYNTH_PRIVATE"})
    if case == "bad_extra":
        return SimpleNamespace(**fields, additional_kwargs=[])
    raise AssertionError(case)


@pytest.mark.parametrize("tool", ["hyde", "kg"])
@pytest.mark.parametrize("case", [
    "refusal", "action", "invalid_action", "incomplete", "chunk", "unfinished",
    "empty_metadata", "legacy_refusal", "bad_extra",
])
def test_tool_finality_reject(lab, monkeypatch, caplog, tool, case):
    """TEST-164 / SC-164 结构合法的正文仍须服从结束信号，已调用的模型不退费也不重发。"""
    response = _reply(tool, case)
    costs, events = [], []

    def invoke(prompt):
        costs.append(_cost(prompt))
        return response

    monkeypatch.setattr(lab, "invoke", invoke)
    current = run(observer=events.append)
    budget = Budget(limit=1)
    current.bind_model_budget(budget)
    rejected = current.perform(*action("first", tool))
    assert (rejected.attempt.status, rejected.attempt.reason) == ("error", "invalid_response")
    assert rejected.attempt.started and not rejected.candidates and not rejected.extras
    retry = current.perform(*action("retry", tool))
    assert (retry.attempt.status, retry.attempt.reason) == ("error", "budget")
    assert len(costs) == budget.tool_calls == budget.total_calls == 1
    assert budget.tool_used == budget.total_used == costs[0]
    assert len(events) == 2 and not lab.calls
    assert "SYNTH_PRIVATE" not in repr((rejected, retry, events)) + caplog.text


@pytest.mark.parametrize("tool", ["hyde", "kg"])
def test_tool_finality_guarded(lab, monkeypatch, tool):
    """TEST-164 / SC-164 影子图的 ToolRun 即使未绑定模型账本，仍须拒绝矛盾回复。"""
    response = _reply(tool, "refusal")
    monkeypatch.setattr(lab, "invoke", lambda prompt: response)
    out = run().perform(*action(tool=tool))
    assert (out.attempt.status, out.attempt.reason) == ("error", "invalid_response")
    assert not lab.calls and not out.extras and not out.candidates


@pytest.mark.parametrize("tool", ["hyde", "kg"])
def test_tool_finality_snapshot(lab, monkeypatch, tool):
    """TEST-164 / SC-164 回复属性可能变化，实际编码的必须是校验时读取的同一份正文。"""
    class ChangingReply:
        response_metadata = {"finish_reason": "stop"}
        reads = 0

        @property
        def content(self):
            self.reads += 1
            if self.reads == 1:
                return _body(tool)
            return '{"entities":["SYNTH_PRIVATE"]}' if tool == "kg" else "SYNTH_PRIVATE"

    reply = ChangingReply()
    monkeypatch.setattr(lab, "invoke", lambda prompt: reply)
    current = run()
    current.bind_model_budget(Budget())
    out = current.perform(*action(tool=tool))
    assert reply.reads == 1
    assert out.attempt.status == "ok" and out.candidates
    assert set(lab.codes) == ({"接口"} if tool == "kg" else {"hypothesis"})
    assert "SYNTH_PRIVATE" not in repr(out)


@pytest.mark.parametrize("tool", ["hyde", "kg"])
@pytest.mark.parametrize("reason", ["stop", "completed", None])
def test_tool_finality_valid(lab, monkeypatch, tool, reason):
    """TEST-164 / SC-164 合法完整消息与没有结束元数据的旧轻量替身均可继续。"""
    body = _body(tool)
    reply = (AIMessage(content=body, response_metadata={"finish_reason": reason})
             if reason else SimpleNamespace(content=body))
    monkeypatch.setattr(lab, "invoke", lambda prompt: reply)
    current = run()
    budget = Budget()
    current.bind_model_budget(budget)
    out = current.perform(*action(tool=tool))
    assert out.attempt.status == "ok" and out.candidates
    assert budget.tool_calls == lab.calls["encode"] == lab.calls["hyde" if tool == "hyde" else "kg_load"] == 1


@pytest.mark.parametrize("tool", ["hyde", "kg"])
def test_tool_finality_independent(lab, monkeypatch, tool):
    """TEST-164 / SC-164 旧独立节点仍返回原响应实例，行为不随候选收紧而变化。"""
    reply = _reply(tool, "refusal")
    monkeypatch.setattr(lab, "invoke", lambda prompt: reply)
    node = QueryKgNode() if tool == "kg" else SearchEmbeddingHydeNode()
    assert node.invoke_tool_model(lab, "query") is reply
    result = node.process({"original_query": "A1 接口", "item_names": ["A1"]})
    assert result["kg_chunks" if tool == "kg" else "hyde_embedding_chunks"]
    assert lab.calls["encode"] == 1
