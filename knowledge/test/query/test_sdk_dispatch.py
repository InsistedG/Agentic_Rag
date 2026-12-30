"""候选规划和写作经真实同步 SDK 派发，传输层仅使用内存响应。"""
import json
from types import SimpleNamespace

import httpx
import pytest
from langchain_openai import ChatOpenAI

from knowledge.processor.query_process.agent.context import Budget
from knowledge.processor.query_process.agent.service import DecisionService
from knowledge.processor.query_process.exceptions import QueryProcessError
from knowledge.test.query.agent_samples import SamplePlanner
from knowledge.test.query.decision_samples import DecisionLab, chain, resolve_decision
from knowledge.test.query.test_agent_tools import run
from knowledge.test.query.test_model_decisions import FactWriter


_PRIVATE = "SYNTH_PRIVATE_SDK"


def _completion(role, messages, fault):
    # 计划和写作都从 SDK 真正发出的正文生成，保留本轮目标和引用编号。
    sample = SamplePlanner() if role == "planner" else FactWriter()
    content = sample.invoke([SimpleNamespace(content=m["content"]) for m in messages]).content
    message = {"role": "assistant", "content": content}
    if fault == "malformed":
        message["content"] = "{" + _PRIVATE
    if fault == "refusal":
        message["refusal"] = _PRIVATE
    reason = "length" if fault == "truncated" else "stop"
    choices = [] if fault == "no_choice" else [dict(index=0, finish_reason=reason, message=message)]
    return httpx.Response(200, json=dict(id="fixture", created=1, object="chat.completion",
                                         model="fixture", choices=choices))


@pytest.mark.parametrize("role", ["planner", "writer"])
@pytest.mark.parametrize("fault", [
    "ok", "429", "503", "timeout", "malformed", "no_choice", "refusal", "truncated",
    "cancel", "revoke",
])
def test_sdk_dispatch(isolated, monkeypatch, caplog, role, fault):
    """TEST-173 / SC-173 每次预留只允许一次 POST，失败不得以 SDK 隐式重试取得交付资格。"""
    lab = DecisionLab()
    lab.install(monkeypatch)
    current = run()
    budget = Budget(limit=1)
    sent = []
    planner = role == "planner"
    intent = chain("D2") if planner else resolve_decision("A1 有哪些接口？")

    def respond(request):
        data = json.loads(request.content)
        messages = data["messages"]
        cost = 128 + 2048 + sum(len(m["content"].encode("utf-8")) for m in messages)
        sent.append((request.method, request.url.path, request.headers.get("x-stainless-retry-count"),
                     data.get("stream", False), budget.total_calls, budget.total_used, cost))
        # 两次失败后提供可用的回复，确保任何隐式重试越过配额时都可见。
        if len(sent) <= 2:
            if fault == "timeout":
                raise httpx.ReadTimeout(_PRIVATE, request=request)
            if fault in ("429", "503", "cancel", "revoke"):
                if fault == "cancel":
                    current.cancelled.set()
                elif fault == "revoke":
                    current.authority._invalid_scope.set()
                return httpx.Response(429 if fault == "429" else 503, headers={"retry-after-ms": "1"},
                                      json={"error": {"message": _PRIVATE}})
        return _completion(role, messages, fault)

    with httpx.Client(transport=httpx.MockTransport(respond), trust_env=False) as http:
        shared = ChatOpenAI(model="fixture", api_key="fixture-only", http_client=http,
                            base_url="https://example.invalid/v1", max_retries=2, timeout=60.)
        root, completions = shared.root_client, shared.client
        options = (shared.max_retries, shared.request_timeout, root.max_retries, root.timeout, http.timeout)
        service = DecisionService(current, shared if planner else None, writer=None if planner else shared,
                                  budget=budget)
        if fault in ("cancel", "revoke"):
            reason = "cancelled" if fault == "cancel" else "invalid_scope"
            with pytest.raises(QueryProcessError if planner else ValueError,
                               match="node_failed" if planner else reason):
                service.respond(intent)
        else:
            result = service.respond(intent)
        assert shared.root_client is root and shared.client is completions
        assert (shared.max_retries, shared.request_timeout, root.max_retries, root.timeout, http.timeout) == options

    assert len(sent) == budget.calls == budget.total_calls == 1
    assert sent[0][:5] == ("POST", "/v1/chat/completions", "0", False, 1)
    assert sent[0][5] == sent[0][6] == budget.total_used == budget.used > 0
    assert _PRIVATE not in caplog.text
    retrievals = (4 if fault == "ok" else 0) if planner else 1
    assert lab.calls["encode"] == lab.calls["embedding"] == retrievals
    if fault in ("cancel", "revoke"):
        return
    assert result.attempts == retrievals and _PRIVATE not in repr(result)
    if fault != "ok":
        assert result.code == ("failed" if planner else "unknown")
        assert not result.eligible and not result.citations and "原片" not in result.text
        return
    assert result.code == ("yes" if planner else "facts") and result.eligible
    assert ("指定条件下可行" if planner else "USB-A") in result.text
    expected = {str(lab.entry(name, lab.catalog(name, "embedding")[0])["chunk_id"]) for name in intent.items}
    assert {clip.chunk_id for clip in result.citations} == expected
    assert result.text.count("原片") == len(expected) == retrievals
    assert all(f"原片 {ref}〕" in result.text for ref in expected)
