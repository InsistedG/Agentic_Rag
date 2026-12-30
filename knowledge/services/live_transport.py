"""独立手册的单次推理边界。同步 SDK 在这里等到正文完成或实际 I/O 被取消。"""
import asyncio
from collections import deque
from contextlib import ExitStack
from copy import deepcopy
from datetime import datetime, timezone
import math
from threading import Lock
from time import perf_counter
from weakref import finalize

from anyio.from_thread import start_blocking_portal
import httpx

from knowledge.processor.query_process.agent.model import (
    _reject_constant, _unique, _validate_completion, dispatch_check,
)

ENDPOINT = httpx.URL("https://api.deepseek.com/chat/completions")
MAX_BYTES = 256 * 1024
TIMEOUT = 14.0
USAGE = ("prompt_tokens", "completion_tokens", "total_tokens",
         "prompt_cache_hit_tokens", "prompt_cache_miss_tokens")


def receipt(usage):
    if type(usage) is dict:
        values = [usage.get(k) for k in USAGE]
        if all(type(n) is int and 0 <= n < 2**63 for n in values):
            prompt, reply, total, hit, miss = values
            if prompt and reply and prompt + reply == total and hit + miss == prompt:
                return dict(zip(USAGE, values))
    return None


class _Fault(Exception):
    """只允许本模块的固定类别。"""


def _status(code):
    if 300 <= code < 400:
        return "redirect"
    if 400 <= code < 500:
        return {401: "auth", 402: "quota", 403: "auth", 429: "rate_limit"}.get(code, "bad_request")
    return "upstream" if 500 <= code < 600 else "invalid_http"


def _inspect(response, event):
    if not response.content.strip():
        raise _Fault("empty_body")
    try:
        packet = response.json(object_pairs_hook=_unique, parse_constant=_reject_constant)
    except (ValueError, RecursionError, OverflowError):
        raise _Fault("invalid_json") from None
    if not isinstance(packet, dict):
        raise _Fault("invalid_packet")
    usage = packet.get("usage")
    event["usage"] = receipt(usage)
    try:
        choice, = packet["choices"]
        if choice.get("finish_reason") == "length":
            raise _Fault("truncated")
        _validate_completion(response)
        if not choice["message"]["content"].strip():
            raise _Fault("empty_completion")
    except (ValueError, KeyError, AttributeError, TypeError, RecursionError):
        raise _Fault("invalid_packet") from None
    return "ok" if event["usage"] else "no_usage" if usage is None else "invalid_usage"


def _classify(error, event):
    if isinstance(error, _Fault):
        return error.args[0]
    for kind, label in ((httpx.ConnectTimeout, "connect_timeout"), (httpx.WriteTimeout, "write_timeout"),
                        (httpx.PoolTimeout, "pool_timeout"), (httpx.ConnectError, "connect_error"),
                        (httpx.ProtocolError, "protocol"), (httpx.ReadError, "read_error")):
        if isinstance(error, kind):
            return label
    if isinstance(error, (TimeoutError, httpx.TimeoutException)):
        return "body_timeout" if event["head_ms"] is not None else "header_timeout"
    return "transport"


class InferenceTransport(httpx.BaseTransport):
    """单实例复用一个异步连接池。总截止同时覆盖连接、响应头与所有正文块。"""

    def __init__(self):
        self._lock = Lock()
        self._events = deque(maxlen=256)
        self.admit = self.record = None
        self._clock = perf_counter
        self._epoch = self._failures = 0
        self._until = None
        self._probing = False
        self._stack = ExitStack()
        self._cleanup = finalize(self, self._stack.close)
        self._transport = httpx.AsyncHTTPTransport(retries=0, trust_env=False)
        self._portal = None

    def _pool(self):
        with self._lock:
            if not self._cleanup.alive:
                raise httpx.TransportError("closed")
            if self._portal is None:
                portal = self._stack.enter_context(start_blocking_portal())
                self._stack.callback(portal.call, self._transport.aclose)
                self._portal = portal
            return self._portal

    def close(self):
        self._cleanup()

    def _enter(self):
        with self._lock:
            if self._until is not None:
                if self._clock() < self._until or self._probing:
                    raise _Fault("circuit_open")
                self._probing = True
            return self._epoch

    def _leave(self, epoch, event):
        # 旧请求完成时仍要入账，但不得改变新一轮的熔断状态。
        with self._lock:
            self._events.append(event)
            if epoch != self._epoch:
                return
            probe, self._probing = self._probing, False
            reason = event["outcome"]
            if not event["sent"] or reason in ("cancelled", "bad_request"):
                return
            if reason in ("ok", "no_usage", "invalid_usage"):
                self._failures = 0
                self._until = None
                return
            self._failures += 1
            if probe or self._failures >= 2 or reason in ("auth", "quota", "rate_limit"):
                self._epoch += 1
                self._until = self._clock() + 30.

    @property
    def events(self):
        with self._lock:
            return deepcopy(tuple(self._events))

    def handle_request(self, request):
        start = perf_counter()
        event = dict(start=datetime.now(timezone.utc).isoformat(), sent=False, status=None,
                     head_ms=None, usage=None, outcome="transport")
        epoch = None
        try:
            epoch = self._enter()
            response = self._dispatch(request, event, start)
            event["outcome"] = _inspect(response, event)
            return response
        except Exception as error:
            event["outcome"] = _classify(error, event)
        finally:
            event["ms"] = round((perf_counter() - start) * 1000, 3)
            self._leave(epoch, event)
            if self.record is not None:
                self.record(deepcopy(event))
        kind = httpx.TimeoutException if event["outcome"].endswith("_timeout") else httpx.TransportError
        raise kind(event["outcome"])

    def _dispatch(self, request, event, start):
        if (request.method != "POST" or request.url != ENDPOINT
                or request.headers.get("host") != ENDPOINT.host):
            raise _Fault("request_blocked")
        limits = request.extensions.get("timeout", {})
        values = [t for t in limits.values() if t is not None]
        if any(type(t) not in (float, int) or not math.isfinite(t) or t <= 0 for t in values):
            raise _Fault("local_timeout")
        until = start + min([TIMEOUT, *values])
        check = dispatch_check.get()
        request.headers["accept-encoding"] = "identity"
        return self._pool().call(self._send, request, until, check, event, start)

    async def _send(self, request, until, check, event, start):
        # 不用工作线程超时后丢弃 Future。退出前等待读取任务取消并关流。
        def active():
            if perf_counter() >= until:
                if not event["sent"]:
                    raise _Fault("local_timeout")
                raise httpx.TimeoutException("deadline")
            if check is not None:
                try:
                    check()
                except Exception:
                    raise _Fault("cancelled") from None

        active()
        reading = asyncio.create_task(self._read(request, active, event, start))
        try:
            while not reading.done():
                active()
                await asyncio.wait((reading,), timeout=min(.05, max(0., until - perf_counter())))
            response = reading.result()
            active()
            return response
        finally:
            if not reading.done():
                reading.cancel()
                await asyncio.gather(reading, return_exceptions=True)

    async def _read(self, request, active, event, start):
        active()
        if self.admit is not None:
            try:
                allowed = self.admit() is True
            except Exception:
                allowed = False
            if not allowed:
                raise _Fault("budget_blocked")
        event["sent"] = True
        raw = await self._transport.handle_async_request(request)
        try:
            event.update(head_ms=round((perf_counter()-start)*1000, 3), status=raw.status_code)
            active()
            if raw.status_code != 200:
                raise _Fault(_status(raw.status_code))
            size = raw.headers.get("content-length")
            if raw.headers.get("content-encoding", "identity").lower() != "identity":
                raise _Fault("encoding")
            if size is not None and (not size.isdecimal() or len(size) > 9 or int(size) > MAX_BYTES):
                raise _Fault("oversize")
            data = bytearray()
            async for chunk in raw.stream:
                active()
                if len(data) + len(chunk) > MAX_BYTES:
                    raise _Fault("oversize")
                data.extend(chunk)
            if size is not None and int(size) != len(data):
                raise _Fault("incomplete")
            return httpx.Response(200, headers={"content-type": "application/json"}, content=bytes(data))
        finally:
            await raw.aclose()
