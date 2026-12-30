"""候选工具应遵守执行器的单调时钟、动作截止和共享客户端的更短时限。"""
import json

import httpx
import pytest
from langchain_core.caches import InMemoryCache
from langchain_openai import ChatOpenAI

from knowledge.processor.query_process.agent.context import Budget
from knowledge.test.query.phase2_fixtures import Lab
from knowledge.test.query.test_agent_tools import action, run
from knowledge.test.query.test_sdk_scope import _ask, _model, _run
from knowledge.tools import llm_utils


@pytest.mark.parametrize("tool,limit", [("hyde", 20.), ("kg", 15.)])
@pytest.mark.parametrize("mode", ["clock", "short", "run", "reserve", "short_real", "cache"])
def test_sdk_tool_scope_limits(isolated, monkeypatch, tool, limit, mode):
    """TEST-179 / SC-179 同步普通及 JSON 工具从动作截止扣除预留耗时，不能延长原 I/O 时限。"""
    lab = Lab()
    lab.install(monkeypatch)
    now, sent = [50.], []
    budget = Budget()
    shorter = mode in ("short", "short_real")
    timeout = httpx.Timeout(21., read=.75, pool=1.) if shorter else None
    cache = InMemoryCache()
    real_clock = mode in ("short_real", "cache")

    def send(request):
        sent.append(request.extensions["timeout"].copy())
        body = '{"entities":["接口"]}' if tool == "kg" else "SYNTH-HYPOTHESIS"
        assert json.loads(request.content).get("stream", False) is False
        return httpx.Response(200, json={"model": "fixture", "id": "offline", "created": 1,
            "object": "chat.completion", "choices": [{"index": 0, "finish_reason": "stop",
            "message": {"role": "assistant", "content": body}}]})

    reserve = budget.reserve_tool
    def debit(*args):
        reserve(*args)
        if mode == "reserve":
            now[0] += 3.

    monkeypatch.setattr(budget, "reserve_tool", debit)
    kwargs = {"response_format": {"type": "json_object"}} if tool == "kg" else {}
    with httpx.Client(transport=httpx.MockTransport(send), trust_env=False) as http:
        client = ChatOpenAI(model="fixture", api_key="fixture-only", base_url="https://example.invalid/v1",
                            cache=cache, timeout=timeout, http_client=http, model_kwargs=kwargs)
        monkeypatch.setattr(llm_utils, "get_llm_client", lambda **kw: client)
        count = 2 if mode == "cache" else 1
        for _ in range(count):
            current = run() if real_clock else _run(now, 6. if mode == "run" else 25.)
            current.bind_model_budget(budget)
            result = current.perform(*action(tool=tool))
            assert result.attempt.status == "ok" and result.candidates
        assert client.cache is cache and client.root_client.timeout == timeout
        assert not http.is_closed
    assert budget.total_calls == budget.tool_calls == len(sent) == count
    for observed in sent:
        cap = {"run": 6., "reserve": limit - 3.}.get(mode, limit)
        if real_clock:
            assert 0. < observed["connect"] <= cap
            cap = observed["connect"]
        expected = httpx.Timeout(cap, read=.75, pool=1.) if shorter else httpx.Timeout(cap)
        assert observed == expected.as_dict()


def test_sdk_tool_scope_structured(isolated):
    """TEST-179 / SC-179 不采纳其他运行的内存缓存，也不向共享缓存写入候选消息。"""
    sent, cache = [], InMemoryCache()
    with _model(sent, cache=cache) as client:
        for _ in range(2):
            budget = Budget()
            assert _ask(_run([20.]), client, budget).path == "fast"
            assert budget.total_calls == 1
        assert len(sent) == 2 and client.cache is cache
        # 原客户端仍可自行使用缓存，首次相同输入必须重新派发。
        from knowledge.processor.query_process.agent.model import StructuredModel
        from knowledge.processor.query_process.agent.routing import Hint
        for _ in range(2):
            assert StructuredModel(client).ask("路由", {}, Hint).path == "fast"
        assert len(sent) == 3
