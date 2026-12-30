"""TEST-265 / SC-265 模拟模型回报，只记录本轮五个 Chat Completions 回包。"""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
from types import SimpleNamespace

import httpx
from langchain_openai import ChatOpenAI
import pytest

from knowledge.processor.query_process.agent.context import Budget
from knowledge.processor.query_process.agent.service import DecisionService
from knowledge.test.query.agent_samples import SamplePlanner
from knowledge.test.query.decision_samples import DecisionLab
from knowledge.test.query.memory_samples import preview_chapters, resolve_preview
from knowledge.test.query.test_agent_tools import run
from knowledge.test.query.test_replan_execution import QUESTION
from knowledge.tools import llm_utils


# 只用于对账的合成值。各工具不同，避免汇总时把任务数量当成模型次数。
USAGE = {"plan": (120, 44), "hyde": (30, 7), "replan": (70, 18), "kg": (44, 9)}


@pytest.mark.parametrize("omit", [None, "plan", "hyde", "replan", "kg"])
def test_chat_usage_workflow(isolated, monkeypatch, omit):
    """TEST-265 / SC-265 两次规划、两次 HyDE 与一次图谱，去掉单个回报不改变答案。"""
    lab = DecisionLab(preview_chapters)
    lab.install(monkeypatch)
    sent = []

    def send(request):
        payload = json.loads(request.content)
        assert payload["max_completion_tokens"] == 2048
        text = payload["messages"][-1]["content"]
        if text.startswith("{"):
            stage = "replan" if "allowed" in json.loads(text) else "plan"
            content = SamplePlanner().invoke([SimpleNamespace(content=text)]).content
        elif text.startswith("用户问题："):
            stage, content = "kg", '{"entities":["接口"]}'
        else:
            stage, content = "hyde", "SYNTH-HYPOTHESIS"
        sent.append(stage)
        reply = dict(index=0, finish_reason="stop", message=dict(role="assistant", content=content))
        data = dict(model="fixture", id="fixture", object="chat.completion", created=1, choices=[reply])
        if stage != omit or (stage == "hyde" and "S5" not in text):
            prompt, completion = USAGE[stage]
            data["usage"] = dict(prompt_tokens=prompt, completion_tokens=completion,
                                 total_tokens=prompt + completion)
        return httpx.Response(200, json=data)

    with httpx.Client(transport=httpx.MockTransport(send), trust_env=False) as http:
        client = ChatOpenAI(model="fixture", api_key="fixture-only", base_url="https://example.invalid/v1",
                            http_client=http, http_socket_options=())
        structured = client.model_copy(update={"model_kwargs": {"response_format": {"type": "json_object"}}})
        monkeypatch.setattr(llm_utils, "get_llm_client", lambda json_mode=False: structured if json_mode else client)

        def check(question):
            budget = Budget()
            decision = DecisionService(run(), structured, budget=budget, collect_origins=True)
            return decision.respond(resolve_preview(question)), budget

        with ThreadPoolExecutor(max_workers=2) as pool:
            (answer, budget), (direct, other) = pool.map(check, (QUESTION, "A1 有哪些接口？"))
        assert not http.is_closed and client.max_tokens is None
    assert answer.code == "yes" and answer.eligible and answer.rounds == 2
    assert len(answer.citation_origins) == len(answer.citations) == 4
    assert answer.attempts == 7 and budget.calls == 2 and budget.tool_calls == 3
    assert direct.code == "facts" and direct.attempts == 1 and other.total_calls == 0
    assert Counter(sent) == {"plan": 1, "replan": 1, "hyde": 2, "kg": 1}
    assert lab.calls["embedding"] == 5 and lab.calls["hyde"] == 2 and lab.calls["kg_load"] == 1
    snapshot = budget.chat_usage()
    print("USAGE", omit, snapshot)
    assert snapshot == dict(reserved=5, reported=5 if omit is None else 4,
                            prompt_tokens=294 if omit is None else None,
                            completion_tokens=85 if omit is None else None,
                            total_tokens=379 if omit is None else None, cost=None)
    assert other.chat_usage() == dict(reserved=0, reported=0, prompt_tokens=None,
                                      completion_tokens=None, total_tokens=None, cost=None)
