"""固定快照只能回答历史问题。观察当前设备时要防止同代的更正、遗忘及失效。"""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from types import SimpleNamespace

import pytest

from knowledge.api.query_access import Session, session_for
from knowledge.processor.query_process.memory.contracts import Access, Source, Target
from knowledge.processor.query_process.memory.manager import MemoryManager
from knowledge.processor.query_process.memory.provider import LocalProvider
from knowledge.processor.query_process.memory.shadow import LegacyShadow, Mem0Shadow
from knowledge.test.query.test_memory_shadow import MARK, NOW, legacy_row, mem0_row


def observer(legacy, scope, snap, during, clock):
    def read(*args, **kwargs):
        if legacy:
            data = legacy_row(scope, snap, NOW - 2) if snap.target else {}
        else:
            data = {"results": [mem0_row(scope, snap, NOW - 2)] if snap.target else []}
        during()
        return data

    return (LegacyShadow(read, clock=clock) if legacy else
            Mem0Shadow(SimpleNamespace(get_all=read), clock=clock))


@pytest.fixture(params=[True, False], ids=["legacy", "mem0"])
def experiment(request, controls):
    access = Access(session_for("synthetic-a", None))
    with access.guard() as scope:
        lab = SimpleNamespace(legacy=request.param, scope=scope, access=access, now=NOW, calls=0)
    lab.manager = MemoryManager(LocalProvider(), clock=lambda: lab.now)

    def save(version=0, item="A1"):
        source = Source(user=f"msg-u{version}", assistant=f"msg-a{version}")
        result = lab.manager.provider.write(scope, version, source, Target(kind="single", item=item), NOW - 2, 62)
        assert result.status == "written"

    def observe(during, *, fixed=False, empty=False):
        if not empty:
            save()
        snap = lab.manager.read(access)

        def checked():
            lab.calls += 1
            during()

        provider = observer(lab.legacy, scope, snap, checked, lambda: lab.now)
        if fixed:
            return provider.observe(access, snap)
        return current(provider, access, lab.manager)

    lab.save, lab.observe = save, observe
    yield lab
    lab.manager.provider.close()


def current(provider, access, manager):
    return provider.observe_current(access, manager)


@pytest.mark.parametrize("case", ["forget", "replace", "same", "empty_add", "stable", "empty"])
@pytest.mark.parametrize("fixed", [False, True])
def test_current_shadow_change(experiment, case, fixed, caplog):
    """TEST-393 / SC-393 读取前后都以同一会话为准，同值重写和新增同样属于版本变化。"""
    lab = experiment
    empty = case in ("empty", "empty_add")

    def change():
        if case == "forget":
            assert lab.manager.forget(lab.access, 1, "event").status == "forgotten"
        elif case not in ("stable", "empty"):
            lab.save(0 if empty else 1, "A1" if case == "same" else "B2")

    result = lab.observe(change, fixed=fixed, empty=empty)
    expected = "empty" if empty else "match"
    if not fixed and case not in ("stable", "empty"):
        expected = "rejected"
    assert asdict(result) == {"status": expected}
    assert lab.calls == 1 and MARK not in caplog.text


@pytest.mark.parametrize("case,expected", [
    ("concurrent", "rejected"), ("expire", "rejected"), ("rollback", "rejected"),
    ("generation", "denied"), ("error", "unavailable"),
])
def test_current_shadow_barriers(experiment, controls, case, expected, caplog):
    """TEST-394 / SC-394 在外部读取回调内完成另一个线程的撤销，必须可完成且不得误报匹配。"""
    lab = experiment
    completed = []

    def change():
        if case == "concurrent":
            job = pool.submit(lab.manager.forget, lab.access, 1, "concurrent")
            completed.append(job.result(timeout=3).status)
        elif case == "expire":
            lab.now += 60
        elif case == "rollback":
            lab.now -= 1
        elif case == "generation":
            controls.docs[lab.access.session.sid]["generation"] += 1
        else:
            raise TimeoutError(MARK)

    with ThreadPoolExecutor(max_workers=1) as pool:
        result = lab.observe(change)
    assert asdict(result) == {"status": expected}
    assert lab.calls == 1 and MARK not in caplog.text
    if case == "concurrent":
        assert completed == ["forgotten"]
    if case == "expire":
        lab.now = NOW
        assert lab.manager.read(lab.access).target is None


@pytest.mark.parametrize("stage", ["before", "after", "invalid", "forged"])
def test_current_shadow_fault(experiment, monkeypatch, stage, caplog):
    """TEST-394 / SC-394 无权限和本地失败均不能落入匹配，不转发读取错误。"""
    lab = experiment
    lab.save()
    snap = lab.manager.read(lab.access)
    access = lab.access
    calls, reads = [], []
    provider = observer(lab.legacy, lab.scope, snap, lambda: calls.append(1), lambda: lab.now)
    read = lab.manager.read

    def fault(*args, **kwargs):
        reads.append(1)
        if (stage == "before" and len(reads) == 1) or (stage == "after" and len(reads) == 2):
            raise ConnectionError(MARK)
        return read(*args, **kwargs)

    if stage == "invalid":
        access = None
    if stage == "forged":
        access = Access(Session("other", access.session.sid, access.session.generation))
    monkeypatch.setattr(lab.manager, "read", fault)
    result = current(provider, access, lab.manager)
    assert asdict(result) == {"status": "denied" if stage in ("invalid", "forged") else "unavailable"}
    assert calls == ([1] if stage == "after" else [])
    assert MARK not in caplog.text


@pytest.mark.parametrize("case", ["none", "boolean", "partial", "empty_expiry", "wrong_source", "bad_target"])
def test_current_shadow_incomplete_snapshot(experiment, monkeypatch, case):
    """TEST-394 / SC-394 空集也必须来自可辨认的本地快照，异常形状不发查询。"""
    from knowledge.processor.query_process.memory.provider import Snapshot

    lab = experiment
    calls = []
    snap = Snapshot()
    sample = {
        "none": None, "boolean": Snapshot(True), "partial": Snapshot(1, Target(kind="single", item="A1")),
        "empty_expiry": Snapshot(1, expires=NOW + 60),
        "wrong_source": Snapshot(1, Target(kind="single", item="A1"), "private", NOW + 60),
        "bad_target": Snapshot(1, "private", Source(user="u", assistant="a"), NOW + 60),
    }[case]
    monkeypatch.setattr(lab.manager, "read", lambda access: sample)
    proxy = observer(lab.legacy, lab.scope, snap, lambda: calls.append(1), lambda: lab.now)
    assert proxy.observe_current(lab.access, lab.manager).status == "rejected"
    assert not calls


@pytest.mark.parametrize("case", ["unchanged", "boolean", "source", "target", "expires"])
def test_current_shadow_second_read(experiment, monkeypatch, case):
    """TEST-393 / SC-393 版本以外的来源、目标或期限变化也不得被采信。"""
    from dataclasses import replace

    lab = experiment
    lab.save()
    snap = lab.manager.read(lab.access)
    change = {"unchanged": {}, "boolean": dict(version=True),
              "source": dict(source=Source(user="u", assistant="a")),
              "target": dict(target=Target(kind="single", item="B2")), "expires": dict(expires=NOW + 59)}
    reads = iter([snap, replace(snap, **change[case])])
    monkeypatch.setattr(lab.manager, "read", lambda access: next(reads))
    proxy = observer(lab.legacy, lab.scope, snap, lambda: None, lambda: lab.now)
    assert proxy.observe_current(lab.access, lab.manager).status == ("match" if case == "unchanged" else "rejected")
