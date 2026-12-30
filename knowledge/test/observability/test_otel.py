"""TEST-124 / SC-124 显式安装隔离插件再运行，无可选跳过。"""
import socket

from opentelemetry import trace
from opentelemetry.sdk.trace.export import SpanExporter
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
import pytest

from knowledge.processor.query_process.agent.telemetry import Telemetry, trace as observe


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def deny(*args):
        pytest.fail("network attempted")
    for flag in ("LANGSMITH_TRACING", "LANGCHAIN_TRACING_V2", "LANGCHAIN_TRACING"):
        monkeypatch.setenv(flag, "false")
    monkeypatch.setenv("PYTHON_DOTENV_DISABLED", "1")
    monkeypatch.setenv("OTEL_RESOURCE_ATTRIBUTES", "test.prompt=PRIVATE_RESOURCE")
    monkeypatch.setattr(socket.socket, "connect", deny)
    monkeypatch.setattr(socket, "getaddrinfo", deny)


def test_otel_exception(caplog):
    """异常路径只有标记，禁止采集调用者资源、原始异常和请求字段。"""
    sink = InMemorySpanExporter()
    before = trace.get_tracer_provider()
    obs = Telemetry.otel(sink)
    with pytest.raises(RuntimeError, match="PRIVATE_MESSAGE"):
        with observe(obs):
            raise RuntimeError("PRIVATE_MESSAGE")
    assert obs.close() and not obs.stats["failures"]
    assert trace.get_tracer_provider() is before
    root, = sink.get_finished_spans()
    assert "PRIVATE" not in root.to_json() + caplog.text
    assert not root.events and root.attributes == {"ok": False}


def test_otel_export_failure(caplog):
    """SDK 处理器和 Provider 不得记录导出或关闭异常。"""
    class Broken(SpanExporter):
        def export(self, spans):
            raise RuntimeError("PRIVATE_EXPORT")

        def shutdown(self):
            raise RuntimeError("PRIVATE_STOP")

    obs = Telemetry.otel(Broken())
    with observe(obs):
        pass
    assert obs.close() and obs.stats["failures"] == 2 and not obs.stats["events"]
    assert "PRIVATE" not in caplog.text


def test_otel_parallel(monkeypatch):
    """TEST-124 / SC-124 真正的并行分支和补查产生独立父子关系。"""
    from knowledge.test.query.decision_samples import DecisionLab
    from knowledge.test.query.test_agent_telemetry import _ask

    DecisionLab().install(monkeypatch)
    sink = InMemorySpanExporter()
    before = trace.get_tracer_provider()
    obs = Telemetry.otel(sink)
    upstream = trace.NonRecordingSpan(trace.SpanContext(123, 456, is_remote=True))
    with trace.use_span(upstream):
        result = _ask("D4", obs, pair="PRIVATE_PAIR")
        assert trace.get_current_span() is upstream
    assert result.code == "no" and result.attempts == 5
    assert obs.close() and not obs.stats["failures"]
    spans = sink.get_finished_spans()
    assert len(spans) == obs.stats["events"] == 25
    assert trace.get_tracer_provider() is before
    root, = [s for s in spans if not s.parent]
    assert root.name == "run" and root.context.trace_id != 123
    assert root.attributes == dict(outcome="no", attempts=5, rounds=1, ok=True)
    tools = [s for s in spans if s.name == "tool"]
    assert len(tools) == 5 and len({s.parent.span_id for s in tools}) == 5
    nodes = {s.context.span_id: s for s in spans}
    for span in spans:
        assert span.context.trace_id == root.context.trace_id
        assert dict(span.resource.attributes) == {"service.name": "shopkeeper-agent"}
        assert not span.events and not span.links and span.status.description is None
        assert all(s not in span.to_json() for s in ("PRIVATE", "1080p", "HDMI", "D4", "问答"))
        if span.parent:
            parent = nodes[span.parent.span_id]
            assert parent.name == {"stage": "run", "task": "stage", "tool": "task"}[span.name]
            assert parent.start_time <= span.start_time <= span.end_time <= parent.end_time


def test_otel_no_sample():
    """TEST-124 / SC-124 采样关闭时不因独立 Provider 的 ALWAYS_ON 意外导出。"""
    sink = InMemorySpanExporter()
    obs = Telemetry.otel(sink, sample_rate=0)
    with observe(obs):
        pass
    assert obs.close() and not sink.get_finished_spans()
    assert obs.stats == dict(runs=1, sampled=0, events=0, dropped=0, failures=0)


def test_otel_slow():
    """TEST-124 / SC-124 故障导出器不会阻断业务线程，超时关闭可重试。"""
    from threading import Event
    from opentelemetry.sdk.trace.export import SpanExportResult

    started, release = Event(), Event()

    class Slow(SpanExporter):
        def export(self, spans):
            started.set()
            assert release.wait(5)
            return SpanExportResult.FAILURE

    obs = Telemetry.otel(Slow())
    try:
        with observe(obs):
            pass
        assert started.wait(2) and not obs.close(timeout=.01)
    finally:
        release.set()
        assert obs.close()
    assert obs.stats["failures"] == 1 and not obs.stats["events"]


@pytest.mark.parametrize(("key", "value"), [
    ("OTEL_SPAN_ATTRIBUTE_COUNT_LIMIT", "1"),
    ("OTEL_ATTRIBUTE_COUNT_LIMIT", "1"),
    ("OTEL_SPAN_ATTRIBUTE_VALUE_LENGTH_LIMIT", "1"),
    ("OTEL_ATTRIBUTE_VALUE_LENGTH_LIMIT", "1"),
    ("OTEL_EVENT_ATTRIBUTE_COUNT_LIMIT", "invalid"),
    ("OTEL_LINK_ATTRIBUTE_COUNT_LIMIT", "invalid"),
    ("OTEL_SPAN_EVENT_COUNT_LIMIT", "invalid"),
    ("OTEL_SPAN_LINK_COUNT_LIMIT", "invalid"),
    ("OTEL_TRACES_SAMPLER", "always_off"),
    ("OTEL_SERVICE_NAME", "PRIVATE_UNRELATED"),
])
def test_otel_local_limits(monkeypatch, key, value):
    """TEST-124 / SC-124 宿主的属性裁剪与采样配置不能破坏独立提供者的事件契约。"""
    import os
    from knowledge.processor.query_process.agent.telemetry import measure

    monkeypatch.setenv(key, value)
    sink = InMemorySpanExporter()
    before = trace.get_tracer_provider()
    obs = Telemetry.otel(sink)
    with observe(obs) as summary:
        summary.update(outcome="unknown", attempts=12, rounds=2)
        with measure("stage", stage="retrieve"):
            with measure("task", round=3):
                with measure("tool", tool="embedding", result="timeout", round=3):
                    pass
    assert obs.close()
    assert trace.get_tracer_provider() is before and os.environ[key] == value
    assert obs.stats["events"] == 4 and not obs.stats["failures"]
    spans = sink.get_finished_spans()
    assert {s.name: dict(s.attributes) for s in spans} == {
        "run": dict(outcome="unknown", attempts=12, rounds=2, ok=True),
        "stage": dict(stage="retrieve", ok=True),
        "task": dict(round=3, ok=True),
        "tool": dict(round=3, tool="embedding", result="timeout", ok=True),
    }
    assert all(not s.dropped_attributes and dict(s.resource.attributes) == {
        "service.name": "shopkeeper-agent"} for s in spans)


def test_otel_sdk_disabled(monkeypatch):
    """TEST-124 / SC-124 管理员关闭 SDK 时保留该选择，不能将未导出事件记为成功。"""
    import os

    monkeypatch.setenv("OTEL_SDK_DISABLED", "true")
    sink = InMemorySpanExporter()
    obs = Telemetry.otel(sink)
    with observe(obs):
        pass
    assert obs.close() and os.environ["OTEL_SDK_DISABLED"] == "true"
    assert not sink.get_finished_spans() and not obs.stats["events"]
    assert obs.stats["runs"] == 1 and obs.stats["failures"] == 1
