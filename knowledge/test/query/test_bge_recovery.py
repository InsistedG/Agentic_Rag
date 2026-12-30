"""TEST-564 / SC-564 · 故障只影响当前代，不隐式重试，不重留明文。"""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event
import time

import pytest

from knowledge.tools import bge_runtime as rt
from knowledge.tools.bge_process import Unavailable


class Worker:
    def __init__(self, *, startup="ok", call="ok", gate=None):
        self.startup, self.operation = startup, call
        self.gate = gate
        self.started = Event()
        self.entered = Event()
        self.closed = Event()
        self.calls = []

    def start(self):
        self.started.set()
        if self.startup == "wait":
            self.gate.wait(2)
        if self.startup == "fail":
            raise OSError("sensitive detail")
        if self.closed.is_set():
            raise Unavailable()

    def call(self, action, data, timeout=None):
        self.calls.append((action, data, timeout))
        self.entered.set()
        if self.operation == "cancel":
            self.closed.wait(2)
            return [9]
        if self.operation == "fail":
            if self.gate:
                self.gate.wait(2)
            raise Unavailable("private marker")
        if not data:
            raise ValueError("invalid")
        if timeout == 0:
            raise TimeoutError
        return [2.]

    def close(self):
        self.closed.set()
        if isinstance(self.gate, Event):
            self.gate.set()


def make(*workers):
    queued = iter(workers)
    def factory():
        worker = next(queued)
        index = workers.index(worker)
        if index:
            assert workers[index - 1].closed.is_set()
        return worker
    return rt.Runtime(factory)


PAIR = [["asked", "manual"]]


def fail(runtime):
    with pytest.raises(Unavailable) as e:
        runtime.call("rank", PAIR)
    assert "private" not in str(e.value)


def test_lifecycle_and_initial_failure_no_relaunch():
    first, second = Worker(startup="fail"), Worker()
    runtime = make(first, second)
    fail(runtime)
    with pytest.raises(Unavailable) as e:
        runtime.start()
    assert "sensitive" not in str(e.value)
    assert not runtime.wait_ready(.1)
    assert runtime.snapshot() == dict(state="stopped", generation=1, rebuilds=0, failures=1)
    assert first.closed.is_set() and not second.started.is_set() and not first.calls
    with pytest.raises(Unavailable):
        runtime.start()
    runtime.close()
    runtime.close()
    assert runtime.snapshot()["state"] == "closed"


def test_healthy_requests_keep_remaining_timeout():
    first = Worker()
    runtime = make(first)
    runtime.start()
    with pytest.raises(Unavailable):
        runtime.start()
    assert runtime.call("rank", PAIR, 1.25) == [2.]
    assert first.calls == [("rank", PAIR, 1.25)]
    assert runtime.snapshot() == dict(state="ready", generation=1, rebuilds=0, failures=0)
    runtime.close()
    fail(runtime)
    assert len(first.calls) == 1


@pytest.mark.parametrize("bad", [[], None, 0])
def test_bad_or_expired_input_does_not_take_recovery(bad):
    first = Worker()
    runtime = make(first)
    runtime.start()
    with pytest.raises((ValueError, TimeoutError)):
        runtime.call("embed", ["x"] if bad == 0 else bad, timeout=0 if bad == 0 else 1)
    assert runtime.snapshot() == dict(state="ready", generation=1, rebuilds=0, failures=0)
    assert runtime.call("rank", PAIR) == [2.]
    runtime.close()


def test_block_requests_until_ready_no_replay():
    gate = Event()
    first, second = Worker(call="fail"), Worker(startup="wait", gate=gate)
    runtime = make(first, second)
    runtime.start()
    fail(runtime)
    assert second.started.wait(.5)
    assert not runtime.wait_ready(.01)
    assert runtime.snapshot() == dict(state="recovering", generation=2, rebuilds=1, failures=1)
    for _ in range(4):
        fail(runtime)
    assert first.closed.is_set() and len(first.calls) == 1 and not second.calls
    gate.set()
    assert runtime.wait_ready(1) and not second.calls
    assert runtime.call("embed", ["next"]) == [2.]
    assert second.calls == [("embed", ["next"], None)]
    runtime.close()
    assert second.closed.is_set()


@pytest.mark.parametrize("mode", ["first_reboot", "both_reboots", "three_calls", "last_reboot"])
def test_lifetime_rebuild_limit(mode):
    first = Worker(call="fail")
    second = Worker(startup="fail" if mode in ("first_reboot", "both_reboots") else "ok", call="fail")
    third = Worker(startup="fail" if mode in ("both_reboots", "last_reboot") else "ok", call="fail")
    fourth = Worker()
    runtime = make(first, second, third, fourth)
    runtime.start()
    fail(runtime)
    if second.startup == "ok":
        assert runtime.wait_ready(1)
        fail(runtime)
    if third.startup == "ok":
        assert runtime.wait_ready(1)
        fail(runtime)
    assert not runtime.wait_ready(1)
    for _ in range(3):
        fail(runtime)
    assert runtime.snapshot() == dict(state="stopped", generation=3, rebuilds=2, failures=3)
    assert not fourth.started.is_set()
    for worker in (first, second, third):
        assert worker.closed.is_set() and len(worker.calls) == int(worker.startup == "ok")
    runtime.close()


def test_concurrent_failures_share_one_recovery():
    """TEST-564 / SC-564 · 同一代的并发失败只消耗一次恢复。"""
    first = Worker(call="fail", gate=Barrier(8))
    second = Worker()
    runtime = make(first, second)
    runtime.start()
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(lambda _: fail(runtime), range(8)))
    assert runtime.wait_ready(1)
    assert runtime.snapshot() == dict(state="ready", generation=2, rebuilds=1, failures=1)
    assert len(first.calls) == 8 and not second.calls
    runtime.close()


def test_shutdown_during_warmup_releases_owned_worker():
    second = Worker(startup="wait", gate=Event())
    third = Worker()
    runtime = make(Worker(call="fail"), second, third)
    runtime.start()
    fail(runtime)
    assert second.started.wait(.5)
    start = time.monotonic()
    runtime.close()
    assert time.monotonic() - start < 1
    assert runtime.snapshot()["state"] == "closed" and not runtime.wait_ready(.1)
    assert second.closed.is_set() and not third.started.is_set()
    fail(runtime)


def test_close_invalidates_late_success():
    first = Worker(call="cancel")
    runtime = make(first)
    runtime.start()
    with ThreadPoolExecutor(1) as pool:
        f = pool.submit(runtime.call, "rank", PAIR)
        assert first.entered.wait(.4)
        runtime.close()
        with pytest.raises(Unavailable):
            f.result(.5)
    assert runtime.snapshot() == dict(state="closed", generation=1, rebuilds=0, failures=0)


def test_old_success_never_returned_after_generation_change():
    first = Worker(call="cancel")
    second = Worker()
    runtime = make(first, second)
    runtime.start()
    with ThreadPoolExecutor(1) as pool:
        old = pool.submit(runtime.call, "rank", PAIR)
        assert first.entered.wait(.4)
        first.operation = "fail"
        fail(runtime)
        assert runtime.wait_ready(.5)
        with pytest.raises(Unavailable):
            old.result(.5)
    assert runtime.call("rank", PAIR) == [2.]
    runtime.close()
