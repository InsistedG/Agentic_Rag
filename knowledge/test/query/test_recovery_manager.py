"""合成目录经真实核验后进入交付。只有可选检查点插件在此模块替换。"""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import sqlite3
from types import SimpleNamespace

import pytest

from knowledge.api.query_access import session_for
from knowledge.processor.query_process.agent.service import DecisionService
from knowledge.processor.query_process.memory.contracts import Access, Target
from knowledge.processor.query_process.memory.manager import MemoryManager
from knowledge.processor.query_process.memory.provider import LocalProvider
from knowledge.processor.query_process.recovery import checkpoint
from knowledge.processor.query_process.recovery.manager import RecoveryManager
from knowledge.processor.query_process.recovery.store import TaskStore, Missing
from knowledge.test.query.agent_samples import SamplePlanner
from knowledge.test.query.decision_samples import DecisionLab, resolve_decision
from knowledge.test.query.test_agent_tools import run


@pytest.fixture
def lab(controls, tmp_path, monkeypatch):
    DecisionLab().install(monkeypatch)
    x = SimpleNamespace(now=10, calls=0, advances=[], controls=controls)
    x.target = Target(kind="single", item="A1")
    x.access = Access(session_for("a", None))
    x.store = TaskStore(tmp_path / "jobs.db", clock=lambda: x.now, lease_seconds=10, ttl=60)
    x.memory = MemoryManager(LocalProvider(tmp_path / "targets.db"), clock=lambda: x.now)
    x.manager = RecoveryManager(x.store, x.memory)

    def advance(path, lease, *, clock, resume=False, pause=False):
        x.advances.append((resume, pause))
        return not pause

    def query():
        x.calls += 1
        return DecisionService(run(), SamplePlanner()).respond(resolve_decision("A1 的接口"))

    x.query = query
    x.start = lambda **kw: x.manager.start(x.access, x.target, query, **kw)
    monkeypatch.setattr(checkpoint, "advance", advance)
    yield x
    x.memory.provider.close()


@pytest.mark.parametrize("pause", [True, False])
def test_recovery_delivery_success(lab, pause):
    """TEST-117 / SC-117 核验结果只在完成时可见，暂停和恢复均可重读。"""
    result = lab.start(pause=pause)
    assert lab.calls == 1
    if pause:
        assert result.status == "paused" and not result.answer
        assert lab.memory.read(lab.access).target is None
        assert lab.manager.snapshot(lab.access, result.run_id) == result
        result = lab.manager.resume(lab.access, result.run_id)
    assert result.status == "completed" and "A1" in result.answer and "原片" in result.answer
    assert lab.manager.resume(lab.access, result.run_id) == result
    assert lab.manager.cancel(lab.access, result.run_id) == result
    assert lab.advances == ([(False, True), (True, False)] if pause else [(False, False)])
    assert lab.calls == 1


@pytest.mark.parametrize("fault", ["planner", "empty", "draft", "wrong_item", "missing", "plugin"])
def test_recovery_delivery_refuses(lab, monkeypatch, fault):
    """TEST-117 / SC-117 错归属、空答、未核验或异常都不得暂存为成功。"""
    def unavailable(*a, **kw):
        raise checkpoint.Unavailable("private_error")
    if fault == "plugin":
        monkeypatch.setattr(checkpoint, "advance", unavailable)

    def query():
        if fault == "planner":
            raise TimeoutError("private_error")
        out = lab.query()
        return replace(out, **{"empty": {"text": ""}, "draft": {"eligible": False},
                               "missing": {"citations": ()}}.get(fault, {}))

    target = Target(kind="single", item="B2") if fault == "wrong_item" else lab.target
    result = lab.manager.start(lab.access, target, query)
    assert result.status == "failed" and not result.answer
    assert not lab.memory.read(lab.access).target
    with sqlite3.connect(lab.store.path) as db:
        assert db.execute("SELECT payload, effect FROM runs").fetchone() == (None, None)


@pytest.mark.parametrize("action", ["cancel", "revoked", "foreign", "payload"])
def test_recovery_delivery_paused(lab, action):
    """TEST-117 / SC-117 已暂停时取消、会话失效、跨主体或临时数据损坏。"""
    current = lab.start(pause=True)
    assert current.status == "paused"
    rid = current.run_id
    if action == "cancel":
        result = lab.manager.cancel(lab.access, rid)
        assert result.status == "cancelled" and lab.manager.resume(lab.access, rid) == result
    elif action == "revoked":
        from fastapi import HTTPException
        lab.controls.docs[lab.access.session.sid]["generation"] += 1
        with pytest.raises(HTTPException):
            lab.manager.resume(lab.access, rid)
    elif action == "foreign":
        stranger = Access(session_for("b", None))
        for method in (lab.manager.snapshot, lab.manager.resume, lab.manager.cancel):
            with pytest.raises(Missing):
                method(stranger, rid)
    else:
        with sqlite3.connect(lab.store.path) as db:
            db.execute("UPDATE runs SET payload=replace(payload,'A1','B2')")
        result = lab.manager.resume(lab.access, rid)
        assert result.status == "failed" and not result.answer
    assert lab.calls == 1 and len(lab.advances) == 1


def effect(lab, job):
    with sqlite3.connect(lab.store.path) as db:
        return db.execute("SELECT effect FROM runs WHERE run_id=?", (job.run_id,)).fetchone()[0]


def test_recovery_effect_committed_before_attempt(lab, monkeypatch):
    """TEST-118 / SC-118 先提交终态与待办，提交收据丢失后使用相同来源重试。"""
    write = lab.memory.write
    seen = []

    def lost(*args, **kwargs):
        rid = args[2].user.split(".")[0]
        job = lab.manager.snapshot(lab.access, rid)
        seen.append((job.status, effect(lab, job), args[1], args[2]))
        write(*args, **kwargs)
        raise TimeoutError

    with monkeypatch.context() as p:
        p.setattr(lab.memory, "write", lost)
        job = lab.start()
    assert job.status == "completed" and effect(lab, job) == "pending"
    before = lab.memory.read(lab.access)
    assert before.target == lab.target and before.version == 1
    assert seen == [("completed", "pending", 0, before.source)]
    assert lab.manager.compensate(lab.access, job.run_id) == "applied"
    assert lab.manager.compensate(lab.access, job.run_id) == "applied"
    assert lab.memory.read(lab.access) == before
    assert effect(lab, job) == "applied" and lab.calls == 1


@pytest.mark.parametrize("kind", ["parallel", "forget", "foreign", "expired"])
def test_recovery_effect_replay(lab, monkeypatch, kind):
    """TEST-118 / SC-118 先前没写成功的补偿不能越过撤回或改属。"""
    def offline(*args, **kwargs):
        raise sqlite3.OperationalError

    with monkeypatch.context() as p:
        p.setattr(lab.memory, "write", offline)
        job = lab.start()
    assert job.status == "completed" and effect(lab, job) == "pending"
    assert lab.memory.read(lab.access).target is None
    retry = lab.manager.compensate
    if kind == "parallel":
        with ThreadPoolExecutor(4) as executor:
            replies = list(executor.map(lambda _: retry(lab.access, job.run_id), range(4)))
        assert replies == ["applied"] * 4
        assert lab.memory.read(lab.access).version == 1
    else:
        if kind == "forget":
            lab.memory.forget(lab.access, 0, "forget")
            assert retry(lab.access, job.run_id) == "rejected"
        elif kind == "foreign":
            with pytest.raises(Missing):
                retry(Access(session_for("other", None)), job.run_id)
        else:
            lab.now += 60
            with pytest.raises(Missing):
                retry(lab.access, job.run_id)
        assert lab.memory.read(lab.access).target is None


def test_recovery_effect_version(lab):
    """TEST-118 / SC-118 暂停后原确认版本失效，不发布也无补偿。"""
    job = lab.start(pause=True)
    lab.memory.forget(lab.access, 0, "forget")
    done = lab.manager.resume(lab.access, job.run_id)
    assert done.status == "failed" and not done.answer and effect(lab, job) is None
    assert lab.manager.compensate(lab.access, job.run_id) is None
    assert lab.memory.read(lab.access).target is None


def test_recovery_restart_service(lab):
    """TEST-119 / SC-119 重建管理器后仍能接续，已完成的任务不再执行副作用。"""
    job = lab.start(pause=True)
    lab.manager = RecoveryManager(TaskStore(lab.store.path, clock=lambda: 11), lab.memory)
    result = lab.manager.resume(lab.access, job.run_id)
    assert result.status == "completed" and effect(lab, job) == "applied"
    assert lab.manager.resume(lab.access, job.run_id) == result
    assert lab.calls == 1 and lab.memory.read(lab.access).version == 1
    assert lab.advances == [(False, True), (True, False)]


def test_recovery_restart_interrupted(lab):
    """TEST-119 / SC-119 取证中断未产生完整核验结果，接管不重新执行。"""
    rid = lab.store.create(lab.access.session.scope).run_id
    lab.store.acquire(lab.access.session.scope, rid)
    lab.now += 10
    result = lab.manager.resume(lab.access, rid)
    assert result.status == "failed" and not result.answer
    assert not lab.advances and lab.calls == 0
    assert lab.manager.compensate(lab.access, rid) is None


def test_recovery_restart_pending(lab, monkeypatch):
    """TEST-119 / SC-119 收据丢失后重开两个库，重复订阅和补偿分离。"""
    def missing(*a, **kw):
        raise sqlite3.OperationalError
    with monkeypatch.context() as patch:
        patch.setattr(lab.store, "acknowledge", missing)
        job = lab.start()
    assert job.status == "completed" and effect(lab, job) == "pending"
    previous = lab.memory.read(lab.access)
    lab.memory.provider.close()
    lab.memory = MemoryManager(LocalProvider(lab.store.path.parent / "targets.db"), clock=lambda: 11)
    lab.manager = RecoveryManager(TaskStore(lab.store.path, clock=lambda: 11), lab.memory)
    assert lab.manager.snapshot(lab.access, job.run_id) == job
    assert effect(lab, job) == "pending"
    assert lab.manager.compensate(lab.access, job.run_id) == "applied"
    assert lab.memory.read(lab.access) == previous and previous.version == 1 and lab.calls == 1


@pytest.mark.parametrize("operation", ["resume", "snapshot", "compensate"])
def test_recovery_delivery_rollback(lab, operation, monkeypatch):
    """TEST-117 / SC-117 拒绝过期后重开，不能通过回拨使用任何旧任务能力。"""
    def offline(*a, **kw):
        raise sqlite3.OperationalError

    with monkeypatch.context() as patch:
        patch.setattr(lab.memory, "write", offline)
        job = lab.start(pause=operation == "resume")
    lab.now = 70
    with pytest.raises(Missing):
        lab.manager.snapshot(lab.access, job.run_id)
    lab.now = 69
    lab.manager.store = TaskStore(lab.store.path, clock=lambda: lab.now)
    with pytest.raises(Missing):
        getattr(lab.manager, operation)(lab.access, job.run_id)


def test_recovery_effect_at_expiry(lab, monkeypatch):
    """TEST-118 / SC-118 待办读取后正好到期，不允许写入。"""
    def offline(*a, **kw):
        raise sqlite3.OperationalError

    with monkeypatch.context() as patch:
        patch.setattr(lab.memory, "write", offline)
        job = lab.start()
    lab.now = 69
    method = lab.store.effect

    def expire(*a, **kw):
        result = method(*a, **kw)
        lab.now = 70
        return result

    monkeypatch.setattr(lab.store, "effect", expire)
    with pytest.raises(Missing):
        lab.manager.compensate(lab.access, job.run_id)
    assert lab.memory.read(lab.access).target is None


@pytest.mark.parametrize("mutation", ["screens", "host", "verdict", "run", "head", "D1", "D2"])
def test_b1_eligibility_delivery(lab, mutation):
    """TEST-144 / SC-144 绑定错误无暂存和写入，正确的可行与否决均能恢复且只写一次。"""
    from knowledge.test.query.decision_samples import chain

    dock = "D1" if mutation == "D1" else "D2"
    target = Target(kind="setup", host="H1", item=dock, left="S1", right="S2", mode="1080p 75Hz")
    outcome = DecisionService(run(), SamplePlanner()).respond(chain(dock))
    assert outcome.code == ("no" if dock == "D1" else "yes")
    if mutation == "screens":
        target = target.model_copy(update={"left": "S2", "right": "S1"})
    elif mutation == "host":
        target = target.model_copy(update={"host": dock, "item": "H1"})
    elif mutation == "verdict":
        outcome = replace(outcome, code="no")
    elif mutation == "head":
        outcome = replace(outcome, text="不可行。\n\n" + outcome.text)
    elif mutation == "run":
        other = DecisionService(run(), SamplePlanner()).respond(chain(dock))
        first, *others = outcome.citations
        foreign = next(c for c in other.citations if c.text == first.text)
        outcome = replace(outcome, citations=(foreign, *others))

    job = lab.manager.start(lab.access, target, lambda: outcome, pause=True)
    assert lab.memory.read(lab.access).target is None
    if mutation in ("D1", "D2"):
        assert job.status == "paused" and not job.answer
        result = lab.manager.resume(lab.access, job.run_id)
        assert result.status == "completed" and result.answer == outcome.text
        assert lab.manager.resume(lab.access, job.run_id) == result
        memory = lab.memory.read(lab.access)
        assert memory.target == target and memory.version == 1 and effect(lab, job) == "applied"
    else:
        assert job.status == "failed" and not job.answer and not lab.advances
        with sqlite3.connect(lab.store.path) as db:
            assert db.execute("SELECT payload, effect FROM runs").fetchone() == (None, None)
