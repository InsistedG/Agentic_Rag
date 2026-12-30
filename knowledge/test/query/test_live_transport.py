"""SPEC-153 · 真实同步 SDK 边界，虚拟传输不访问网络。"""
import asyncio
from contextlib import contextmanager
import json
from threading import Event
from time import monotonic, sleep

import httpx
import pytest

from knowledge.api.live_manual import deepseek
from knowledge.processor.query_process.agent.context import Budget
from knowledge.processor.query_process.agent.model import bounded_chat

URL = "https://api.deepseek.com/chat/completions"
BILL = dict(prompt_tokens=20, prompt_cache_hit_tokens=5, prompt_cache_miss_tokens=15,
            completion_tokens=6, total_tokens=26)


def packet(text='{"ready":true}', *, usage=BILL, finish="stop"):
    return json.dumps(dict(id="simulated", created=1, model="deepseek-flash", object="chat.completion",
                           choices=[dict(index=0, message=dict(content=text, role="assistant"),
                                         finish_reason=finish)], usage=usage)).encode()


class Pulse(httpx.SyncByteStream, httpx.AsyncByteStream):
    def __init__(self, delay=.015, count=20, tail=None):
        self.delay, self.count = delay, count
        self.tail = packet() if tail is None else tail
        self.closed = Event()

    def __iter__(self):
        for _ in range(self.count):
            sleep(self.delay)
            yield b" "
        yield self.tail

    async def __aiter__(self):
        for _ in range(self.count):
            await asyncio.sleep(self.delay)
            yield b" "
        yield self.tail

    def close(self):
        self.closed.set()

    async def aclose(self):
        self.close()


@contextmanager
def client(monkeypatch, handler):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-only")
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", lambda _, req: handler(req))

    async def async_send(_, req):
        return handler(req)

    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", async_send)
    model = deepseek()
    try:
        yield model, model.root_client._client
    finally:
        model.root_client.close()


def test_absolute_heartbeat(monkeypatch, isolated):
    """TEST-516 / SC-516 · 连续收到心跳也应在总限时结束，归还工作槽。"""
    pulse, sent = Pulse(), []

    def send(req):
        sent.append(req.url)
        return httpx.Response(200, stream=pulse)

    with client(monkeypatch, send) as (_, http):
        start = monotonic()
        with pytest.raises(httpx.TimeoutException):
            http.post(URL, json={}, timeout=.095)
        assert monotonic() - start < .26
        assert pulse.closed.is_set() and len(sent) == 1


@pytest.mark.parametrize("path", ["https://other.invalid/chat/completions",
                                  "https://api.deepseek.com/chat/completions?extra=1",
                                  "https://api.deepseek.com/v1/other", "http://api.deepseek.com/chat/completions"])
def test_fixed_route(monkeypatch, isolated, path):
    """TEST-516 / SC-516 · 请求离开固定推理地址前拒绝，不能派发。"""
    sent = []
    with client(monkeypatch, lambda req: sent.append(1) or httpx.Response(200, content=packet())) as (_, http):
        with pytest.raises(httpx.HTTPError):
            http.post(path, json={})
        assert sent == []


@pytest.mark.parametrize("headers,tail", [
    ({"content-length": "10000000"}, b""),
    ({}, b"x"*262145),
    ({"content-encoding": "gzip"}, b""),
], ids=["advertised", "chunked", "encoded"])
def test_bounded_size(monkeypatch, isolated, headers, tail):
    """TEST-516 / SC-516 · 不接受超长、谎报长度和不受控的压缩正文。"""
    pulse = Pulse(count=0, tail=tail)
    with client(monkeypatch, lambda req: httpx.Response(200, headers=headers, stream=pulse)) as (_, http):
        with pytest.raises(httpx.HTTPError):
            http.post(URL, json={})
        assert pulse.closed.is_set()


def test_sdk_and_shared_budget(monkeypatch, isolated):
    """TEST-516 / SC-516 · 验证 SDK 原有单发和用量协议。"""
    seen = []
    with client(monkeypatch, lambda req: seen.append(req) or httpx.Response(200, content=packet())) as (model, _):
        budget = Budget()
        guarded = bounded_chat(model, 2, lambda: None, output_tokens=32, budget=budget)
        assert guarded.invoke("simulated").content == '{"ready":true}'
        assert len(seen) == 1 and seen[0].method == "POST"
        assert budget.chat_usage()["reported"] == 1


def test_sdk_cancel_during_read(monkeypatch, isolated):
    """TEST-516 / SC-516 · 收到响应头后取消，不等长正文读完。"""
    pulse = Pulse()
    sending = Event()

    def send(req):
        sending.set()
        return httpx.Response(200, stream=pulse)

    def check():
        if sending.is_set():
            raise ValueError("cancelled")

    with client(monkeypatch, send) as (model, _):
        guarded = bounded_chat(model, 2, check, output_tokens=32)
        start = monotonic()
        with pytest.raises(Exception):
            guarded.invoke("simulated")
        assert monotonic() - start < .26 and pulse.closed.is_set()


def issue(http):
    events = getattr(http._transport, "events", ())
    return events[-1] if events else {}


def attempt(http, **options):
    try:
        return http.post(URL, json={}, **options)
    except httpx.HTTPError as error:
        assert "SECRET" not in str(error)
        return None


@pytest.mark.parametrize("status,reason", [
    (301, "redirect"), (400, "bad_request"), (401, "auth"), (402, "quota"),
    (403, "auth"), (422, "bad_request"), (429, "rate_limit"), (500, "upstream"),
    (503, "upstream"), (204, "invalid_http"),
])
def test_status(monkeypatch, isolated, status, reason):
    """TEST-517 / SC-517 · 低基数故障，任何非成功响应都不向 SDK 透传正文。"""
    with client(monkeypatch, lambda req: httpx.Response(
            status, headers={"location": "https://other.invalid/SECRET"}, text="SECRET")) as (_, http):
        reply = attempt(http)
        item = issue(http)
        assert item.get("outcome") == reason
        assert reply is None and item["status"] == status and item["sent"] and item["usage"] is None
        assert 0 <= item["head_ms"] <= item["ms"] and "SECRET" not in json.dumps(item)


@pytest.mark.parametrize("error,reason", [
    (httpx.ConnectTimeout, "connect_timeout"), (httpx.ReadTimeout, "header_timeout"),
    (httpx.WriteTimeout, "write_timeout"), (httpx.PoolTimeout, "pool_timeout"),
    (httpx.ConnectError, "connect_error"), (httpx.RemoteProtocolError, "protocol"),
    (httpx.ReadError, "read_error"), (RuntimeError, "transport"),
])
def test_errors(monkeypatch, isolated, error, reason):
    """TEST-517 / SC-517 · 阶段和异常内容隔离。"""
    def fail(_):
        raise error("SECRET")

    with client(monkeypatch, fail) as (_, http):
        assert attempt(http) is None
        item = issue(http)
        assert item.get("outcome") == reason and "SECRET" not in str(item)
        assert item["sent"] and item["head_ms"] is None and item["status"] is None


@pytest.mark.parametrize("data,reason,paid,accepted", [
    (b" \n ", "empty_body", False, False),
    (b'{"broken":"SECRET"', "invalid_json", False, False),
    (b'{"usage":{}, "usage":{}}', "invalid_json", False, False),
    (b'{}', "invalid_packet", False, False),
    (packet(" "), "empty_completion", True, False),
    (packet(finish="length"), "truncated", True, False),
    (packet(finish="content_filter"), "invalid_packet", True, False),
    (packet(usage=None), "no_usage", False, True),
    (packet(usage={**BILL, "prompt_cache_hit_tokens": True}), "invalid_usage", False, True),
    (packet(usage={**BILL, "total_tokens": 29}), "invalid_usage", False, True),
    (packet(usage={**BILL, "prompt_cache_miss_tokens": 3}), "invalid_usage", False, True),
    (packet(usage={**BILL, "detail":"SECRET"}), "ok", True, True),
    (packet(), "ok", True, True),
], ids=["blank","json","duplicate","object","empty","length","filter","no_cost",
        "bool","total","cache","nested","ok"])
def test_envelope(monkeypatch, isolated, data, reason, paid, accepted):
    """TEST-517 / SC-517 · 保留有效账单，即使模型输出截断。"""
    with client(monkeypatch, lambda req: httpx.Response(200, content=data)) as (_, http):
        response = attempt(http)
        item = issue(http)
        assert item.get("outcome") == reason and item["usage"] == (BILL if paid else None)
        assert "SECRET" not in str(item)
        assert (response is not None) == accepted


def test_body_accounting(monkeypatch, isolated):
    """TEST-517 / SC-517 · 两次派发和一次本地拒绝独立计量，安全快照不可修改原记录。"""
    responses = iter([httpx.Response(200, content=packet()), httpx.Response(200, stream=Pulse())])
    with client(monkeypatch, lambda req: next(responses)) as (_, http):
        attempt(http)
        attempt(http, timeout=.08)
        with pytest.raises(httpx.HTTPError):
            http.get(URL)
        events = getattr(http._transport, "events", ())
        assert [r["outcome"] for r in events] == ["ok","body_timeout","request_blocked"]
        assert [r["sent"] for r in events] == [True,True,False]
        assert events[1]["status"] == 200 and events[1]["head_ms"] < events[1]["ms"]
        events[0]["usage"]["prompt_tokens"] = 0
        assert http._transport.events[0]["usage"] == BILL


@pytest.mark.parametrize("statuses", [[401],[402],[403],[429],[500,502],[502,503]])
def test_breaker_and_recovery(monkeypatch, isolated, statuses):
    """TEST-518 / SC-518 · 冷却期拒绝不计为派发。失败探测重新冷却。"""
    clock, sent = [0.], []
    queue = iter([*statuses, 503, 200, 200])

    def reply(req):
        sent.append(1)
        return httpx.Response(next(queue), content=packet())

    with client(monkeypatch, reply) as (_, http):
        http._transport._clock = lambda: clock[0]
        for _ in statuses:
            assert attempt(http) is None
        clock[0] = 29.99
        assert attempt(http) is None
        assert len(sent) == len(statuses) and issue(http)["outcome"] == "circuit_open"
        assert not issue(http)["sent"]
        clock[0] = 30.
        assert attempt(http) is None and issue(http)["outcome"] == "upstream"
        clock[0] = 59.
        assert attempt(http) is None and issue(http)["outcome"] == "circuit_open"
        clock[0] = 60.
        assert attempt(http).is_success and attempt(http).is_success
        assert len(sent) == len(statuses) + 3


class Waiting(Pulse):
    def __init__(self):
        super().__init__()
        self.start, self.release = Event(), Event()

    async def __aiter__(self):
        self.start.set()
        while not self.release.is_set():
            await asyncio.sleep(.01)
        yield self.tail


@pytest.mark.parametrize("stale", [True,False])
def test_half_open_and_late_success(monkeypatch, isolated, stale):
    """TEST-518 / SC-518 · 并发只进一次半开，旧回包不能解锁新熔断。"""
    from concurrent.futures import ThreadPoolExecutor

    clock, sent = [0.], []
    wait = Waiting()

    def send(req):
        sent.append(1)
        if len(sent) == (2 if stale else 1):
            return httpx.Response(429)
        return httpx.Response(200, stream=wait if len(sent) <= 2 else Pulse(count=0))

    with client(monkeypatch, send) as (_, http), ThreadPoolExecutor(2) as pool:
        http._transport._clock = lambda: clock[0]
        if not stale:
            assert attempt(http) is None
            clock[0] = 31.
        pending = pool.submit(attempt, http)
        try:
            assert wait.start.wait(2)
            if stale:
                assert attempt(http) is None
            else:
                assert attempt(http) is None and not issue(http)["sent"]
        finally:
            wait.release.set()
        assert pending.result(2).is_success
        if stale:
            assert attempt(http) is None
            assert issue(http)["outcome"] == "circuit_open"
        else:
            assert attempt(http).is_success


def test_no_trip(monkeypatch, isolated):
    """TEST-518 / SC-518 · 本地取消、业务内容或客户端错误不能判为服务中断。"""
    queue = iter([400, 400, 200, 200, 200])
    with client(monkeypatch, lambda req: httpx.Response(next(queue), content=packet("not JSON"))) as (_, http):
        for _ in range(2):
            assert attempt(http) is None
        for _ in range(3):
            assert attempt(http).is_success
        assert issue(http)["outcome"] == "ok"


def test_lifespan_shutdown(monkeypatch, isolated):
    """TEST-518 / SC-518 · 独立服务退出时收回共享传输，重复关闭安全。"""
    from fastapi.testclient import TestClient
    from types import SimpleNamespace
    from knowledge.api.live_manual import create_app, ORIGIN

    with client(monkeypatch, lambda req: httpx.Response(200, content=packet())) as (model, http):
        service = SimpleNamespace(client=model, catalog=())
        with TestClient(create_app(service), base_url=ORIGIN) as app:
            assert attempt(http).is_success
            assert app.get("/api/health").status_code == 200
        assert http.is_closed


def test_clock_resolution(monkeypatch, isolated):
    """TEST-517 / SC-517 · Windows 毫秒刻度会把真实的快速响应记录为 0。"""
    from time import perf_counter
    def respond(req):
        until = perf_counter()+.001
        while perf_counter()<until:
            pass
        return httpx.Response(200,content=packet())

    with client(monkeypatch,respond) as (_,http):
        for _ in range(5):
            assert attempt(http)
        assert min(r["head_ms"] for r in http._transport.events) >= .9
