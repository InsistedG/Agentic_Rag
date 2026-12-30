"""同步结构化模型在各运行之间隔离副本、权限和各阶段 I/O 限额。"""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from threading import Barrier, get_ident

import httpx
import pytest
from langchain_openai import ChatOpenAI

from knowledge.processor.query_process.agent.context import Budget
from knowledge.processor.query_process.agent.graph import ScopedModel
from knowledge.processor.query_process.agent.model import StructuredModel
from knowledge.processor.query_process.agent.routing import Hint
from knowledge.test.query.test_agent_tools import run


@contextmanager
def _model(seen, *, meet=None, **options):
    def respond(request):
        seen.append((get_ident(), request.extensions["timeout"].copy()))
        if meet:
            meet.wait(timeout=4)
        message = {"role": "assistant", "content": '{"path":"fast","confidence":0.93}'}
        return httpx.Response(200, json={"id": "offline", "created": 1, "object": "chat.completion",
                                        "model": "fixture", "choices": [
                                            {"index": 0, "finish_reason": "stop", "message": message}]})

    with httpx.Client(transport=httpx.MockTransport(respond), trust_env=False) as http:
        yield ChatOpenAI(model="fixture", api_key="fixture-only", base_url="https://example.invalid/v1",
                         http_client=http, http_socket_options=(), **options)


def _run(now, seconds=8.):
    current = run(clock=lambda: now[0])
    current.request = current.request.model_copy(update={"deadline": now[0] + seconds})
    return current


def _ask(current, client, budget):
    return ScopedModel(current, StructuredModel(client, budget=budget)).ask("路由", {}, Hint)


@pytest.mark.parametrize("json_mode", [False, True])
@pytest.mark.parametrize("timeout", [None, 60., 2., httpx.Timeout(None, connect=1., read=7., pool=3.)])
def test_sdk_scope_timeout(isolated, timeout, json_mode):
    """TEST-174 / SC-174 用本轮时钟重算，普通与 JSON 通道均保留原来较短的 I/O 时限。"""
    now, seen, budget = [100.], [], Budget()
    current = _run(now)
    kwargs = {"response_format": {"type": "json_object"}} if json_mode else {}
    with _model(seen, timeout=timeout, model_kwargs=kwargs) as client:
        root, completions = client.root_client, client.client
        for offset in (0., 4., 7.):
            now[0] = 100. + offset
            assert _ask(current, client, budget) == Hint(path="fast", confidence=.93)
            remaining = 8. - offset
            bounds = timeout if isinstance(timeout, httpx.Timeout) else httpx.Timeout(timeout)
            assert seen[-1][1] == {k: min(v or remaining, remaining) for k, v in bounds.as_dict().items()}
        assert len(seen) == budget.total_calls == 3
        assert all(owner != get_ident() for owner, _ in seen)
        assert client.root_client is root and client.client is completions
        assert root.timeout == client.request_timeout == timeout and root.max_retries == 2


def test_sdk_scope_parallel(isolated):
    """TEST-174 / SC-174 并行复用同一客户端和结构化封装时，各轮的时限不互相污染。"""
    seen, budget = [], Budget()
    with _model(seen, meet=Barrier(2), timeout=30.) as client:
        shared = StructuredModel(client, budget=budget)
        def once(cap):
            return ScopedModel(_run([21.], cap), shared).ask("路由", {}, Hint).path
        with ThreadPoolExecutor(max_workers=2) as pool:
            assert list(pool.map(once, (3., 7.))) == ["fast", "fast"]
        assert shared.client is client and client.root_client.timeout == client.request_timeout == 30.
    assert len({owner for owner, _ in seen}) == budget.total_calls == 2
    assert sorted(t["read"] for _, t in seen) == [3., 7.]


@pytest.mark.parametrize("phase", ["queue", "reserve", "copy"])
@pytest.mark.parametrize("reason", ["expired", "cancelled", "invalid_scope"])
def test_sdk_scope_stop(isolated, monkeypatch, phase, reason):
    """TEST-174 / SC-174 排队、预留或复制刚结束时失效，调用数为零，保留确切停止信号。"""
    from knowledge.processor.query_process import base
    now, seen, budget = [100.], [], Budget()
    current = _run(now)
    with _model(seen) as client:
        owner, field = {"queue": (base._slots, "acquire"), "reserve": (budget, "reserve"),
                        "copy": (client.root_client, "with_options")}[phase]
        original = getattr(owner, field)
        def interrupt(*args, **kwargs):
            value = original(*args, **kwargs)
            if reason == "expired":
                now[0] = current.request.deadline
            elif reason == "cancelled":
                current.cancelled.set()
            else:
                current.authority._invalid_scope.set()
            return value
        monkeypatch.setattr(owner, field, interrupt)
        if reason == "expired":
            with pytest.raises(TimeoutError):
                _ask(current, client, budget)
        else:
            with pytest.raises(ValueError, match=reason):
                _ask(current, client, budget)
    assert not seen and budget.total_calls == int(phase != "queue")


@pytest.mark.parametrize("options", [
    {"streaming": True}, {"n": 2}, {"use_responses_api": True}, {"output_version": "responses/v1"},
    {"timeout": 0.}, {"timeout": -1.}, {"timeout": float("nan")}, {"timeout": float("inf")},
    {"timeout": httpx.Timeout(None, pool=0.)}, {"extra_body": {"stream": True}},
    {"extra_body": {"n": 2}}, {"model_kwargs": {"stream": True}},
])
def test_sdk_scope_options(isolated, options):
    """TEST-174 / SC-174 不安全或不支持的 SDK 参数在派发前拒绝。"""
    seen, budget = [], Budget()
    with _model(seen, **options) as client:
        with pytest.raises(ValueError, match="model_invalid"):
            _ask(_run([1.]), client, budget)
    assert seen == [] and budget.total_calls == 1


def test_sdk_scope_override(isolated):
    """TEST-174 / SC-174 不允许透传选项覆盖本轮超时，保留 SDK 根客户端的更短超时。"""
    seen, budget = [], Budget()
    with _model(seen, timeout=20.) as client:
        client.root_client = client.root_client.with_options(timeout=httpx.Timeout(20., read=1.))
        assert _ask(_run([1.]), client, budget).path == "fast"
        assert seen[0][1] == httpx.Timeout(8., read=1.).as_dict()
        client.model_kwargs["timeout"] = 40.
        with pytest.raises(ValueError, match="model_invalid"):
            _ask(_run([1.]), client, budget)
    assert len(seen) == 1 and budget.total_calls == 2
