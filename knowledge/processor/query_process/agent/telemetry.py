"""候选观测。业务现场只生成固定字段，所有导出都留在受限后台队列。"""
from contextlib import contextmanager
from contextvars import ContextVar
from queue import Empty, Full, Queue
from secrets import randbits, token_hex
from threading import Lock, Thread
from time import time_ns


_ALLOWED = {
    "run": {"outcome": ("direct", "clarify", "yes", "no", "unknown", "conflict", "facts", "failed"),
            "attempts": range(13), "rounds": range(3)},
    "stage": {"stage": ("route", "plan_tasks", "schedule", "retrieve", "collect", "context", "review")},
    "task": {"round": range(1, 4)},
    "tool": {"round": range(1, 4), "tool": ("embedding", "hyde", "kg"),
             "result": ("ok", "empty", "skipped", "timeout", "error")},
}


def _fields(name, supplied):
    clean = {}
    for key, allowed in _ALLOWED.get(name, {}).items():
        value = supplied.get(key)
        if type(value) is type(allowed[0]) and value in allowed:
            clean[key] = value
    return clean


class Telemetry:
    """一组运行共用一个实例。调用方在全部运行结束后限时 close。"""

    def __init__(self, sink, *, sample_rate=1.0, capacity=1024):
        if (type(sample_rate) not in (int, float) or not 0 <= sample_rate <= 1
                or type(capacity) is not int or not 1 <= capacity <= 65536 or not callable(sink)):
            raise ValueError("invalid_telemetry")
        self._sink = sink
        self._shutdown = None
        self._sample_rate = sample_rate
        self._lock = Lock()
        self._closed = False
        self._queue = Queue(maxsize=capacity)
        self._counts = dict(runs=0, sampled=0, events=0, dropped=0, failures=0)
        self._worker = Thread(target=self._drain, name="agent-telemetry", daemon=True)
        self._worker.start()

    @classmethod
    def otel(cls, exporter, *, sample_rate=1.0, capacity=1024):
        """调用方显式提供本地导出器。插件缺失时禁用本实例采样。"""
        try:
            emit, shutdown = _otel(exporter)
        except Exception:
            observer = cls(lambda _: None, sample_rate=0, capacity=capacity)
            observer._add("failures")
            return observer
        observer = cls(emit, sample_rate=sample_rate, capacity=capacity)
        observer._shutdown = shutdown
        return observer

    @property
    def stats(self):
        with self._lock:
            return self._counts.copy()

    def _add(self, key):
        with self._lock:
            self._counts[key] += 1

    def _sample(self):
        self._add("runs")
        if self._closed or randbits(53) >= self._sample_rate * 2 ** 53:
            return False
        self._add("sampled")
        return True

    def _submit(self, event):
        with self._lock:
            if not self._closed:
                try:
                    self._queue.put_nowait(event)
                    return
                except Full:
                    pass
            self._counts["dropped"] += 1

    def _drain(self):
        while True:
            try:
                event = self._queue.get(timeout=.05)
            except Empty:
                if self._closed and self._queue.empty():
                    break
                continue
            try:
                self._sink(event)
            except Exception:
                self._add("failures")
            else:
                self._add("events")
        if self._shutdown:
            try:
                self._shutdown()
            except Exception:
                self._add("failures")

    def close(self, timeout=2.0):
        with self._lock:
            self._closed = True
        self._worker.join(timeout)
        return not self._worker.is_alive()


_active = ContextVar("agent_observation", default=None)


@contextmanager
def trace(observer):
    """每次 respond 重新采样，既不接收外界 trace_id，也不泄漏到下一次请求。"""
    root = None
    if type(observer) is Telemetry:
        try:
            if observer._sample():
                root = (observer, token_hex(16), None)
        except Exception:
            observer._add("failures")
    token = _active.set(root)
    try:
        with measure("run") as fields:
            yield fields
    finally:
        _active.reset(token)


@contextmanager
def measure(name, **fields):
    parent = _active.get()
    if parent is None or type(name) is not str or name not in _ALLOWED:
        yield fields
        return
    observer, trace_id, parent_id = parent
    try:
        span_id = token_hex(8)
        started = time_ns()
    except Exception:
        observer._add("failures")
        yield fields
        return
    token = _active.set((observer, trace_id, span_id))
    ok = False
    try:
        yield fields
        ok = True
    finally:
        _active.reset(token)
        try:
            observer._submit(dict(name=name, trace_id=trace_id, parent_id=parent_id, span_id=span_id,
                                  started=started, ended=max(time_ns(), started), ok=ok,
                                  **_fields(name, fields)))
        except Exception:
            observer._add("failures")


def _otel(exporter):
    """仅在独立消费者中重建已脱敏的跨度。业务异常和 SDK 隐式上下文均不进入插件。"""
    from opentelemetry import trace as api
    from opentelemetry.context import Context
    from opentelemetry.metrics import NoOpMeterProvider
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import SpanLimits, SpanProcessor, TracerProvider
    from opentelemetry.sdk.trace.export import SpanExportResult
    from opentelemetry.sdk.trace.id_generator import IdGenerator
    from opentelemetry.sdk.trace.sampling import ALWAYS_ON

    class IDs(IdGenerator):
        # 父跨度可能晚于子跨度导出。使用采集时分配的随机标识，无需跨运行的映射表。
        def generate_span_id(self):
            return int(self.event["span_id"], 16)

        def generate_trace_id(self):
            return int(self.event["trace_id"], 16)

    class Forward(SpanProcessor):
        def on_end(self, span):
            # 必须在 SDK 默认日志接触异常前截断。
            try:
                self.sent = exporter.export((span,)) is SpanExportResult.SUCCESS
            except Exception:
                self.sent = False

    ids, forward = IDs(), Forward()
    # 独立提供者仅接收白名单属性和一个 ok 标记。显式声明所有上限，
    # 避免宿主环境把合法枚举截成另一值，或静默丢弃其余字段。
    count = max(map(len, _ALLOWED.values())) + 1
    limits = SpanLimits(max_attributes=count, max_span_attributes=count,
                        max_attribute_length=32, max_span_attribute_length=32,
                        max_events=0, max_event_attributes=0, max_links=0, max_link_attributes=0)
    provider = TracerProvider(resource=Resource({"service.name": "shopkeeper-agent"}),
                              id_generator=ids, sampler=ALWAYS_ON, shutdown_on_exit=False,
                              meter_provider=NoOpMeterProvider(), span_limits=limits)
    provider.add_span_processor(forward)
    tracer = provider.get_tracer("shopkeeper.agent")

    def emit(event):
        ids.event = event
        parent = Context()
        if event["parent_id"]:
            context = api.SpanContext(ids.generate_trace_id(), int(event["parent_id"], 16),
                                      is_remote=False, trace_flags=api.TraceFlags(1))
            parent = api.set_span_in_context(api.NonRecordingSpan(context), parent)
        attrs = _fields(event["name"], event)
        attrs["ok"] = event["ok"]
        forward.sent = False
        span = tracer.start_span(event["name"], context=parent, attributes=attrs,
                                 start_time=event["started"], record_exception=False,
                                 set_status_on_exception=False)
        span.end(end_time=event["ended"])
        if not forward.sent:
            raise RuntimeError("export_failed")

    def shutdown():
        provider.shutdown()
        exporter.shutdown()

    return emit, shutdown
