"""TEST-128 / SC-128 独立负载回放，测量候选服务入口到完整回答的时间。"""
from threading import Barrier

import pytest

from knowledge.evaluation.agent_load import run_load
from knowledge.processor.query_process.agent.service import Outcome


def test_agent_load_measure():
    """TEST-128 / SC-128 四个分母不混用，失败和异常保留，首个进度不覆盖。"""
    now = 0

    def execute(i, progress):
        nonlocal now
        now += 1
        if i != 4:
            progress("路径与取证")
        now += 1
        if i == 4:
            raise TimeoutError("PRIVATE")
        progress("第二个阶段")
        if i == 3:
            raise RuntimeError("PRIVATE")
        now += i
        if i == 2:
            return Outcome("failed", "PRIVATE", "", attempts=1)
        return Outcome("direct", "PRIVATE", "")

    r = run_load(range(1, 5), execute, workers=1, clock=lambda: now)
    assert r["submitted"] == 4 and r["success"] == 1
    assert r["failures"] == {"failed": 1, "timeout": 1, "error": 1}
    assert r["progress"] == {"n": 3, "p50": 1000, "p95": 1000}
    assert r["body"] == {"n": 1, "p50": 3000, "p95": 3000}
    assert r["terminal"] == {"n": 4, "p50": 2000, "p95": 4000}
    assert r["failed_terminal"] == {"n": 3, "p50": 2000, "p95": 4000}
    assert r["throughput"] == pytest.approx(4 / 11, abs=.001)
    assert r["tools"] == 1 and r["unknown_tools"] == 2
    assert r["tokens"] is None and r["cost"] is None
    assert "PRIVATE" not in str(r)


def test_agent_load_barrier():
    """TEST-128 / SC-128 人为阻塞直到四个独立请求同时执行，检查丢样与分位。"""
    barrier = Barrier(4, timeout=5)

    def sample(case, progress):
        barrier.wait()
        return Outcome("failed", "", "failed", attempts=1)

    r = run_load(range(12), sample, workers=4)
    assert r["success"] == 0 and r["failures"] == {"failed": 12}
    assert r["peak"] == r["workers"] == 4
    assert r["progress"] == r["body"] == {"n": 0, "p50": None, "p95": None}
    assert r["terminal"]["n"] == r["submitted"] == r["tools"] == 12


@pytest.mark.parametrize("workers", [0, 2, 5, -1, True, 1.0, "4", None])
def test_agent_load_limits(workers):
    """TEST-128 / SC-128 只允许已批准的两档本地并发。"""
    with pytest.raises(ValueError):
        run_load([object()], lambda *_: pytest.fail("unexpected call"), workers=workers)


@pytest.mark.parametrize("bad", [None, Outcome("yes", "", ""), Outcome("PRIVATE", "PRIVATE", ""),
                                 Outcome("yes", "x", "", attempts=True),
                                 Outcome("facts", "x", "", attempts=13)])
def test_agent_load_invalid(bad):
    """TEST-128 / SC-128 非法回调结果记错，不输出原文或凭空计费。"""
    report = run_load([object()], lambda *_: bad, workers=1)
    assert report["success"] == 0 and report["failures"] == {"invalid": 1}
    assert report["unknown_tools"] == 1 and "PRIVATE" not in str(report)


def _matrix(monkeypatch, workers, tracing):
    from knowledge.processor.query_process.agent.service import DecisionService
    from knowledge.processor.query_process.agent.telemetry import Telemetry
    from knowledge.test.query.agent_samples import SamplePlanner
    from knowledge.test.query.decision_samples import DecisionLab, resolve_decision
    from knowledge.test.query.test_agent_tools import run
    from knowledge.test.query.test_decision_baseline import CASES

    events = []
    telemetry = Telemetry(events.append, capacity=4096) if tracing else None
    captured = {}
    attempts = []
    requests = list(enumerate(CASES * 2))

    def execute(entry, progress):
        i, case = entry
        kwargs = {"telemetry": telemetry} if telemetry else {}
        out = DecisionService(run(observer=attempts.append), SamplePlanner(), progress=progress, **kwargs).respond(
            resolve_decision(case["question"]))
        captured[i] = (out.code, out.attempts, out.eligible,
                       tuple(sorted((c.chunk_id, c.text) for c in out.citations)))
        return out

    with monkeypatch.context() as patch:
        lab = DecisionLab()
        lab.install(patch)
        try:
            report = run_load(requests, execute, workers=workers)
        finally:
            if telemetry:
                assert telemetry.close(timeout=2)
    if telemetry:
        report["telemetry"] = telemetry.stats
        assert telemetry.stats["dropped"] == telemetry.stats["failures"] == 0
        assert telemetry.stats["runs"] == len(requests)
        assert sum(e["name"] == "run" for e in events) == len(requests)
        assert sum(e["name"] == "tool" for e in events) == report["tools"]
    assert len(attempts) == report["tools"] == 72
    assert all(a["started"] for a in attempts)
    assert report["tools"] == lab.calls["embedding"] + lab.calls["hyde"]
    assert report["success"] == 22 and report["failures"] == {"failed": 2}
    assert report["failed_terminal"]["n"] == 2
    assert report["progress"]["n"] == report["terminal"]["n"] == 24
    assert report["body"]["n"] == 22 and report["peak"] == workers
    assert [captured[i][0] for i, _ in requests] == [c["expected"] for _, c in requests]
    return report, captured


def test_agent_load_matrix(isolated, monkeypatch):
    """TEST-128 / SC-128 相同题目两轮交替开关观测，比较逐题原片和调用。"""
    import json
    from knowledge.test.query.decision_samples import DecisionLab, resolve_decision
    from knowledge.processor.query_process.agent.service import DecisionService
    from knowledge.test.query.agent_samples import SamplePlanner
    from knowledge.test.query.test_agent_tools import run

    with monkeypatch.context() as patch:
        DecisionLab().install(patch)
        assert DecisionService(run(), SamplePlanner()).respond(resolve_decision("A1 有哪些接口")).eligible
    baseline = None
    for workers, tracing in [(1, False), (1, True), (4, True), (4, False)]:
        report, captured = _matrix(monkeypatch, workers, tracing)
        if baseline is None:
            baseline = captured
        assert captured == baseline
        print("AGENT_LOAD", json.dumps(report))


def test_agent_load_burst(isolated, monkeypatch):
    """TEST-128 / SC-128 四个请求各四路，前十二项持槽到最后一项申请。"""
    from concurrent.futures import ThreadPoolExecutor
    from threading import BoundedSemaphore, Event, Lock
    from knowledge.processor.query_process import base
    from knowledge.test.query.decision_samples import DecisionLab
    from knowledge.test.query.test_agent_tools import action, run

    ready = Event()
    lock = Lock()
    applications = held = peak = 0
    events = []

    class Slots(BoundedSemaphore):
        def acquire(self, *args, **kwargs):
            nonlocal applications, held, peak
            with lock:
                applications += 1
                if applications == 16:
                    ready.set()
            if not super().acquire(*args, **kwargs):
                return False
            with lock:
                held += 1
                peak = max(held, peak)
            return True

        def release(self):
            nonlocal held
            with lock:
                held -= 1
            super().release()

    slots = Slots(12)
    monkeypatch.setattr(base, "_slots", slots)
    lab = DecisionLab()
    lab.install(monkeypatch)
    search = lab.hybrid_search

    def blocked(**kwargs):
        assert ready.wait(4)
        return search(**kwargs)

    monkeypatch.setattr(lab, "hybrid_search", blocked)
    group = [run(observer=events.append) for _ in range(4)]
    start = Barrier(16, timeout=5)

    def retrieve(i):
        start.wait()
        return group[i // 4].perform(*action(f"step{i}")).attempt

    with ThreadPoolExecutor(16) as pool:
        results = list(pool.map(retrieve, range(16)))
    assert len(events) == applications == 16
    assert [(e["started"], e["reason"]) for e in events if not e["started"]] == []
    assert all(a.started and a.status == "ok" for a in results)
    assert peak <= 12 and held == 0 and lab.calls["embedding"] == 16


@pytest.mark.parametrize("model", [False, True])
@pytest.mark.parametrize("outcome", ["free", "full", "expired", "cancelled"])
def test_agent_load_wait(isolated, monkeypatch, model, outcome):
    """TEST-128 / SC-128 等待后取消或到期不进下游，持续满载不再申请。"""
    from knowledge.processor.query_process import base
    from knowledge.test.query.decision_samples import DecisionLab
    from knowledge.test.query.test_agent_tools import action, run

    # 让受控时钟与 SDK 的真实 monotonic 共用起点。
    from time import monotonic
    now = monotonic()
    lab = DecisionLab()
    lab.install(monkeypatch)
    r = run(clock=lambda: now)
    waits, calls, releases, submissions = [], [], [], []
    now = r.request.deadline - .03125
    submit = base._workers.submit

    class Scripted:
        def acquire(self, blocking=True, timeout=None):
            nonlocal now
            waits.append(timeout)
            if outcome == "expired":
                now = r.request.deadline
            if outcome == "cancelled":
                r.cancelled.set()
            return outcome != "full" and blocking

        def release(self):
            releases.append(1)

    monkeypatch.setattr(base, "_slots", Scripted())
    monkeypatch.setattr(base._workers, "submit", lambda fn: submissions.append(1) or submit(fn))

    def execute():
        if model:
            return r.call(lambda: calls.append(1) or "ok")
        return r.perform(*action()).attempt

    if outcome == "cancelled":
        with pytest.raises(ValueError, match="cancelled"):
            execute()
    elif outcome == "free":
        result = execute()
        assert (result if model else result.status) == "ok"
    elif model:
        with pytest.raises(TimeoutError if outcome == "expired" else base.DispatchFailure):
            execute()
    else:
        a = execute()
        assert not a.started and a.reason == ("expired" if outcome == "expired" else "capacity")
    assert waits == [.03125]
    assert len(releases) == int(outcome != "full")
    assert len(calls) + lab.calls["embedding"] == int(outcome == "free")
    if outcome in ("expired", "full"):
        assert not submissions
