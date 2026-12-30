"""TEST-264 / SC-264 同步 SDK 的原始回报，预留次数和实际可核对的 Token 分开。"""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from threading import Barrier, Event

import httpx
from langchain_openai import ChatOpenAI
import pytest

from knowledge.processor.query_process.agent.context import Budget
from knowledge.processor.query_process.agent.model import StructuredModel
from knowledge.processor.query_process.agent.routing import Hint
from knowledge.test.query.test_sdk_scope import _ask, _run


_VALID = dict(prompt_tokens=11, completion_tokens=7, total_tokens=18)
_LIMIT = 2**63 - 1
_ABSENT = object()


def _packet(usage, fault=""):
    content = '{"path":"fast","confidence":0.93}'
    if fault == "json":
        content = "{"
    elif fault == "schema":
        content = "{}"
    message = dict(role="assistant", content=content)
    if fault == "refusal":
        message["refusal"] = "SYNTH"
    choice = dict(index=0, finish_reason="length" if fault == "length" else "stop", message=message)
    packet = dict(id="SYNTH", created=1, object="chat.completion", model="fixture",
                  choices=[] if fault == "empty" else [choice])
    if usage is not _ABSENT:
        packet["usage"] = usage
    if fault == "timeout":
        raise httpx.ReadTimeout("offline")
    return httpx.Response(503 if fault == "http" else 200, json=packet)


@contextmanager
def _client(handler):
    with httpx.Client(transport=httpx.MockTransport(handler), trust_env=False) as http:
        yield ChatOpenAI(model="fixture", api_key="fixture-only", base_url="https://example.invalid/v1",
                         http_client=http, http_socket_options=())


def _send(budget, usage, fault="", *, scoped=True):
    sent = []

    def respond(request):
        sent.append(request.method)
        return _packet(usage, fault)

    with _client(respond) as client:
        if fault:
            with pytest.raises(ValueError, match="model_invalid"):
                _ask(_run([1.]), client, budget)
        elif scoped:
            assert _ask(_run([1.]), client, budget).path == "fast"
        else:
            assert StructuredModel(client, budget=budget).ask("路由", {}, Hint).path == "fast"
    assert sent == ["POST"]


def _check(budget, reserved, reported, usage=None):
    assert budget.total_calls == reserved
    expected = dict(reserved=reserved, reported=reported, cost=None)
    expected.update(usage if usage is not None else dict.fromkeys(_VALID))
    snapshot = budget.chat_usage()
    assert type(snapshot) is dict and snapshot == expected
    assert all(v is None or type(v) is int for v in snapshot.values())
    return snapshot


@pytest.mark.parametrize("usage", [
    _VALID, dict(_VALID, prompt_tokens_details={"cached_tokens": 2}, service="SYNTH"),
    dict(prompt_tokens=_LIMIT - 1, completion_tokens=1, total_tokens=_LIMIT),
])
def test_chat_usage_complete(isolated, usage):
    budget = Budget()
    _send(budget, usage)
    _check(budget, 1, 1, {key: usage[key] for key in _VALID})


@pytest.mark.parametrize("usage", [
    _ABSENT, None, {}, dict(_VALID, total_tokens=17),
    dict(prompt_tokens=0, completion_tokens=7, total_tokens=7),
    dict(prompt_tokens=11, completion_tokens=0, total_tokens=11),
    dict(prompt_tokens=-1, completion_tokens=7, total_tokens=6),
    dict(prompt_tokens=11, completion_tokens=-1, total_tokens=10),
    dict(prompt_tokens=True, completion_tokens=7, total_tokens=8),
    dict(prompt_tokens=11, completion_tokens=True, total_tokens=12),
    dict(prompt_tokens=_LIMIT, completion_tokens=1, total_tokens=_LIMIT + 1),
    dict(prompt_tokens=1, completion_tokens=_LIMIT, total_tokens=_LIMIT + 1),
])
def test_chat_usage_unverified(isolated, usage):
    budget = Budget()
    _send(budget, usage)
    _check(budget, 1, 0)


@pytest.mark.parametrize("key", list(_VALID))
@pytest.mark.parametrize("change", ["missing", "null", "text", "float"])
def test_chat_usage_before_sdk_coercion(isolated, key, change):
    usage = _VALID.copy()
    value = usage.pop(key)
    if change != "missing":
        usage[key] = {"null": None, "text": str(value), "float": float(value)}[change]
    budget = Budget()
    _send(budget, usage)
    _check(budget, 1, 0)


@pytest.mark.parametrize("fault", ["timeout", "http", "empty", "length", "refusal", "json", "schema"])
def test_chat_usage_response_boundary(isolated, fault):
    budget = Budget()
    _send(budget, _VALID, fault)
    if fault in {"json", "schema"}:
        _check(budget, 1, 1, _VALID)
    else:
        _check(budget, 1, 0)


def test_chat_usage_no_controlled_response(isolated):
    budget = Budget(limit=2)
    _check(budget, 0, 0)
    _send(budget, _VALID, scoped=False)
    _check(budget, 1, 0)
    with _client(lambda request: pytest.fail("不应发送")) as client:
        invalid = client.model_copy(update={"max_tokens": 0})
        with pytest.raises(ValueError, match="model_invalid"):
            _ask(_run([1.]), invalid, budget)
        with pytest.raises(ValueError, match="model_budget_exhausted"):
            _ask(_run([1.]), client, budget)
    _check(budget, 2, 0)


def test_chat_usage_snapshot(isolated):
    budget = Budget()
    _send(budget, _VALID)
    first = _check(budget, 1, 1, _VALID)
    first["reported"] = 99
    _check(budget, 1, 1, _VALID)
    _send(budget, _ABSENT)
    _send(budget, _VALID)
    _check(budget, 3, 2)
    assert first["reserved"] == 1 and first["total_tokens"] == 18
    assert budget.calls == 3 and budget.tool_calls == 0


def test_chat_usage_parallel(isolated):
    budget, meet = Budget(), Barrier(2)
    responses = iter([_VALID, dict(prompt_tokens=13, completion_tokens=5, total_tokens=18)])

    def respond(request):
        packet = _packet(next(responses))
        meet.wait(timeout=4.)
        return packet

    with _client(respond) as client, ThreadPoolExecutor(max_workers=2) as pool:
        tasks = [pool.submit(_ask, _run([1.]), client, budget) for _ in range(2)]
        assert [task.result().path for task in tasks] == ["fast", "fast"]
    _check(budget, 2, 2, dict(prompt_tokens=24, completion_tokens=12, total_tokens=36))


def test_chat_usage_in_flight(isolated):
    budget, entered, release = Budget(), Event(), Event()
    _send(budget, _VALID)

    def respond(request):
        entered.set()
        assert release.wait(timeout=4.)
        return _packet(_VALID)

    with _client(respond) as client, ThreadPoolExecutor(max_workers=1) as pool:
        task = pool.submit(_ask, _run([1.]), client, budget)
        try:
            assert entered.wait(timeout=4.)
            _check(budget, 2, 1)
        finally:
            release.set()
        assert task.result().path == "fast"
    _check(budget, 2, 2, {key: value * 2 for key, value in _VALID.items()})


def test_chat_usage_observation_failure(isolated, monkeypatch):
    """TEST-264 / SC-264 用量统计自身发生异常时不能改写业务成功或触发重试。"""
    budget = Budget()

    def broken(_usage):
        raise RuntimeError("SYNTH_USAGE_UNAVAILABLE")

    monkeypatch.setattr(budget, "_record_chat_usage", broken)
    _send(budget, _VALID)
    _check(budget, 1, 0)
