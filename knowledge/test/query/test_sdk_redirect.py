"""用 SDK 默认跟随跳转的客户端，核对候选调用的实际传输次数。"""
import json

import httpx
import pytest
from langchain_openai import ChatOpenAI
from openai import DefaultHttpxClient

from knowledge.processor.query_process.agent.context import Budget
from knowledge.processor.query_process.agent.service import DecisionService
from knowledge.processor.query_process.exceptions import QueryProcessError
from knowledge.test.query.decision_samples import DecisionLab, chain, resolve_decision
from knowledge.test.query.test_agent_tools import action, run
from knowledge.test.query.test_sdk_dispatch import _completion
from knowledge.tools import llm_utils


def _success(role, messages):
    if role in ("planner", "writer"):
        return _completion(role, messages, "ok")
    text = "SYNTH-HYPOTHESIS" if role == "hyde" else '{"entities":["接口"]}'
    choice = dict(index=0, finish_reason="stop", message=dict(role="assistant", content=text))
    return httpx.Response(200, json=dict(id="fixture", created=1, object="chat.completion",
                                         model="fixture", choices=[choice]))


@pytest.mark.parametrize("role", ["planner", "writer", "hyde", "kg"])
@pytest.mark.parametrize("status,cancel", [
    (200, False), (301, False), (302, False), (303, False),
    (307, False), (308, False), (307, True),
])
def test_sdk_redirect(isolated, monkeypatch, role, status, cancel):
    """TEST-176 / SC-176 每次预留至多发起一次传输，不能临时或永久修改共享客户端。"""
    lab = DecisionLab()
    lab.install(monkeypatch)
    current = run()
    budget = Budget(limit=1)
    tool = role in ("hyde", "kg")
    sent, control = [], []

    def respond(request):
        if request.url.path.startswith("/control"):
            control.append(request.url.path)
            if request.url.path == "/control":
                return httpx.Response(307, headers={"location": "/control/done"})
            return httpx.Response(200)
        sent.append((request.method, request.url.path, budget.total_calls, budget.total_used,
                     http.follow_redirects))
        if len(sent) == 1 and status != 200:
            if cancel:
                current.cancelled.set()
            return httpx.Response(status, headers={"location": "/v1/redirected"})
        # 307、308 会保留请求正文。若错误地跟随跳转，第二次 POST 甚至能取得可交付结果。
        if request.method != "POST":
            return httpx.Response(405)
        return _success(role, json.loads(request.content)["messages"])

    with DefaultHttpxClient(transport=httpx.MockTransport(respond), trust_env=False) as http:
        shared = ChatOpenAI(model="fixture", api_key="fixture-only", http_client=http,
                            base_url="https://example.invalid/v1", max_retries=2, timeout=60.)
        root, completions = shared.root_client, shared.client
        options = (root.max_retries, root.timeout, http.timeout)

        def invoke():
            if tool:
                monkeypatch.setattr(llm_utils, "get_llm_client", lambda *a, **kw: shared)
                current.bind_model_budget(budget)
                return current.perform(*action(tool=role))
            planner = role == "planner"
            service = DecisionService(current, shared if planner else None,
                                      writer=None if planner else shared, budget=budget)
            return service.respond(chain("D2") if planner else resolve_decision("A1 接口"))

        if cancel:
            planner = role == "planner"
            with pytest.raises(QueryProcessError if planner else ValueError,
                               match="node_failed" if planner else "cancelled"):
                invoke()
        else:
            result = invoke()

        assert shared.root_client is root and shared.client is completions
        assert (root.max_retries, root.timeout, http.timeout) == options
        assert http.follow_redirects and not http.is_closed
        assert http.get("https://example.invalid/control").status_code == 200
        assert control == ["/control", "/control/done"]

    assert budget.total_calls == 1 and budget.total_used > 0
    assert (budget.calls, budget.tool_calls) == ((0, 1) if tool else (1, 0))
    assert sent == [("POST", "/v1/chat/completions", 1, budget.total_used, True)]
    if status != 200:
        assert lab.calls["encode"] == lab.calls["embedding"] == int(role == "writer")
        assert not lab.calls["hyde"] and not lab.calls["kg_load"]
        if cancel:
            return
        if tool:
            assert result.attempt.status == "error" and not result.candidates
        else:
            assert result.code == ("failed" if role == "planner" else "unknown")
            assert not result.eligible and not result.citations
    elif tool:
        assert result.attempt.status == "ok" and result.candidates[0].item_name == "A1"
        assert lab.calls["hyde" if role == "hyde" else "kg_load"] == 1
    else:
        assert result.eligible and result.code == ("yes" if role == "planner" else "facts")
        assert len(result.citations) == (4 if role == "planner" else 1)
