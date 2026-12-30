"""直接核对隔离 Provider，包含数据、回执和独立连接。"""
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from knowledge.api.query_access import session_for, Session
from knowledge.processor.query_process.memory.contracts import Access, Consent, Source, Target
from knowledge.processor.query_process.memory.manager import MemoryManager
from knowledge.processor.query_process.memory.provider import LocalProvider, Receipt, Snapshot


@pytest.fixture
def lab(controls, monkeypatch, tmp_path):
    from knowledge.processor.query_process.agent.service import DecisionService
    from knowledge.test.query.agent_samples import SamplePlanner
    from knowledge.test.query.decision_samples import DecisionLab, resolve_decision
    from knowledge.test.query.test_agent_tools import run

    DecisionLab().install(monkeypatch)
    def ask(item):
        return DecisionService(run(), SamplePlanner()).respond(resolve_decision(item + " 有哪些接口？"))
    rights = {"a": Consent(actor="a", user="trusted", revision=1)}
    def access(actor):
        return Access(session_for(actor, None), consent=rights.get)

    path = tmp_path / "test-memory.sqlite"
    state = SimpleNamespace(a=access("a"), other=access("a"), b=access("b"), controls=controls,
                            rights=rights, path=path, time=1000, results={k: ask(k) for k in ("A1", "B2", "B1")})
    connections = []
    def connect():
        store = LocalProvider(path)
        connections.append(store)
        return MemoryManager(store, clock=lambda: state.time, ttl=60, pending_ttl=10)
    state.connect = connect
    state.m = connect()
    yield state
    for db in connections:
        db.close()


def message(key):
    return Source(user="u" + key, assistant="a" + key)


def write(lab, expected=0, item="A1", key="1", *, manager=None, access=None, **kwargs):
    return (manager or lab.m).write(access or lab.a, expected, message(key),
                                    Target(kind="single", item=item), lab.results[item],
                                    explicit=True, **kwargs)


def test_memory_store_reopen(lab):
    """TEST-103 / SC-103 来源与作用域只按授权读取，重开数据库仍在。"""
    assert lab.m.read(lab.a) == Snapshot()
    assert write(lab) == Receipt("written", 1)
    before = lab.m.read(lab.a)
    assert before == Snapshot(1, Target(kind="single", item="A1"), message("1"), 1060)
    assert lab.m.read(lab.b) == lab.m.read(lab.other) == Snapshot()
    lab.m.provider.close()
    fresh = lab.connect()
    assert fresh.read(lab.a) == before
    assert write(lab, manager=fresh) == Receipt("duplicate", 1)
    assert write(lab, item="B2", manager=fresh) == Receipt("conflict", 1)
    assert fresh.read(lab.a) == before
    data = lab.path.read_bytes()
    assert b"USB" not in data and lab.a.session.sid.encode() not in data


def test_memory_store_user(lab):
    """TEST-103 / SC-103 同主明确授权可跨会话，匿名和其他主体不能访问。"""
    assert write(lab, layer="user").status == "written"
    assert lab.m.read(lab.a) == lab.m.read(lab.other) == Snapshot()
    assert lab.m.read(lab.other, layer="user").target.item == "A1"
    assert write(lab, item="B2", access=lab.other).status == "written"
    assert lab.m.read(lab.other).target.item == "B2"
    with pytest.raises(PermissionError):
        lab.m.read(lab.b, layer="user")
    with pytest.raises(PermissionError):
        write(lab, access=lab.b, layer="user")


def test_memory_store_reject_before_io(lab, monkeypatch):
    """TEST-103 / SC-103 主体和来源在任何持久操作前检查。"""
    def deny(*args):
        pytest.fail("rejected request touched store")

    monkeypatch.setattr(lab.m.provider, "write", deny)
    fake = Access(Session("b", lab.a.session.sid, 1))
    with pytest.raises(HTTPException):
        write(lab, access=fake)
    for v in (-1, False, 1.5, "0"):
        with pytest.raises(ValueError):
            write(lab, expected=v)
    t = Target(kind="single", item="A1")
    result = lab.results["A1"]
    assert lab.m.write(lab.a, 0, message("a"), t, result, explicit=False) == Receipt("rejected", 0)
    assert lab.m.write(lab.a, 0, message("a"), t, lab.results["B1"], explicit=True).status == "rejected"
    for bad in [t.model_copy(update={"item": "bad value"}), None]:
        with pytest.raises(ValueError):
            lab.m.write(lab.a, 0, message("a"), bad, result, explicit=True)


@pytest.mark.parametrize("option", [{"ttl": 0}, {"ttl": True}, {"ttl": 86401},
                                    {"pending_ttl": -1}, {"pending_ttl": 301}])
def test_memory_store_ttl_limits(option):
    """TEST-103 / SC-103 会话上限一天，未完成追问不超过五分钟。"""
    with pytest.raises(ValueError):
        MemoryManager(None, **option)

def test_memory_correction_replay(lab):
    """TEST-104 / SC-104 已成功事件可识别，过时的新事件不得重建旧事实。"""
    assert write(lab).status == "written"
    assert write(lab, 1, "B2", "2") == Receipt("written", 2)
    assert write(lab) == Receipt("duplicate", 1)
    assert write(lab, 1, "B1", "3") == Receipt("conflict", 2)
    assert write(lab, 3, "B1", "3") == Receipt("conflict", 2)
    assert lab.m.read(lab.a).target.item == "B2"
    assert lab.m.read(lab.a).source == message("2")


def test_memory_correction_parallel(lab):
    """TEST-104 / SC-104 同主不同会话及不同连接同时更新用户层。"""
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    assert write(lab, layer="user").status == "written"
    gate = Barrier(2)
    fresh = lab.connect()

    def save(args):
        manager, access, name = args
        gate.wait(3)
        return write(lab, 1, name, name, manager=manager, access=access, layer="user")

    with ThreadPoolExecutor(2) as threads:
        results = list(threads.map(save, [(fresh, lab.other, "B1"), (lab.m, lab.a, "B2")]))
    assert sorted(r.status for r in results) == ["conflict", "written"]
    assert {r.version for r in results} == {2}
    final = lab.m.read(lab.a, layer="user")
    assert final.target.item == ("B1" if results[0].status == "written" else "B2")


def test_memory_correction_lost_ack(lab, monkeypatch):
    """TEST-104 / SC-104 提交后丢响应，另连接重试不续期也不重复写。"""
    method = lab.m.provider.write
    def lost(*args):
        method(*args)
        raise TimeoutError
    monkeypatch.setattr(lab.m.provider, "write", lost)
    with pytest.raises(TimeoutError):
        write(lab)
    lab.time += 5
    fresh = lab.connect()
    assert write(lab, manager=fresh) == Receipt("duplicate", 1)
    assert fresh.read(lab.a).expires == 1060


def test_memory_correction_atomic(lab):
    """TEST-104 / SC-104 收据写失败不能留下半更新。"""
    import sqlite3
    assert write(lab).status == "written"
    db = lab.m.provider._db
    db.execute("CREATE TEMP TRIGGER fault BEFORE INSERT ON memory_receipts "
               "BEGIN SELECT RAISE(ABORT, 'synthetic'); END")
    with pytest.raises(sqlite3.IntegrityError):
        write(lab, 1, "B2", "2")
    assert lab.connect().read(lab.a).target.item == "A1"
    assert write(lab, 1, "B2", "2", manager=lab.connect()).status == "written"

def test_memory_forget_fence(lab):
    """TEST-105 / SC-105 删除先撤销旧版本，即使空域也须阻断迟到写。"""
    assert write(lab).status == "written"
    assert write(lab, access=lab.other).status == "written"
    assert lab.m.forget(lab.a, 1, "forget") == Receipt("forgotten", 2)
    assert lab.m.read(lab.a) == Snapshot(2)
    assert write(lab, 1, "B1", "late") == Receipt("conflict", 2)
    assert write(lab) == Receipt("duplicate", 1)
    assert lab.m.read(lab.a) == Snapshot(2)
    assert lab.m.read(lab.other).target.item == "A1"
    assert lab.m.forget(lab.a, 2, "forget").status == "conflict"
    assert lab.m.forget(lab.a, 1, "different").status == "conflict"
    assert lab.m.forget(lab.b, 0, "forget").version == 1
    assert write(lab, access=lab.b).status == "conflict"


@pytest.mark.parametrize("new_value", [False, True])
def test_memory_forget_pending(lab, new_value):
    """TEST-105 / SC-105 物理删除异常后逻辑不可读，跨连接重试不会影响新版本。"""
    assert write(lab).status == "written"
    db = lab.m.provider._db
    db.execute("CREATE TEMP TRIGGER fault BEFORE DELETE ON memory_values "
               "BEGIN SELECT RAISE(ABORT, 'synthetic'); END")
    assert lab.m.forget(lab.a, 1, "f1") == Receipt("pending", 2)
    fresh = lab.connect()
    assert fresh.read(lab.a) == Snapshot(2)
    assert db.execute("SELECT COUNT(*) FROM memory_values").fetchone() == (1,)
    if new_value:
        assert write(lab, 2, "B1", "new", manager=fresh).version == 3
    for _ in range(2):
        assert fresh.forget(lab.a, 1, "f1") == Receipt("forgotten", 2)
    assert db.execute("SELECT COUNT(*) FROM memory_values WHERE version<=1").fetchone() == (0,)
    if new_value:
        assert fresh.read(lab.a).target.item == "B1"
    else:
        assert fresh.read(lab.a) == Snapshot(2)


def test_memory_forget_keys(lab):
    """TEST-105 / SC-105 无效或越权请求不可触发删除。"""
    assert write(lab).status == "written"
    for bad in ["", "a" * 129, "a b", False, None]:
        with pytest.raises(ValueError):
            lab.m.forget(lab.a, 1, bad)
    with pytest.raises(PermissionError):
        lab.m.forget(lab.b, 1, "f", layer="user")
    assert lab.m.read(lab.a).target.item == "A1"

@pytest.mark.parametrize("layer", ["session", "user"])
def test_memory_expiry_exact(lab, layer):
    """TEST-106 / SC-106 即使时钟回拨也不得读取已经观察为失效的记录。"""
    assert write(lab, layer=layer).version == 1
    lab.time = 1059.99
    assert lab.m.read(lab.a, layer=layer).target.item == "A1"
    lab.time = 1060
    assert lab.m.read(lab.a, layer=layer) == Snapshot(2)
    lab.time = 1000
    assert lab.connect().read(lab.a, layer=layer) == Snapshot(2)
    assert write(lab, layer=layer).status == "duplicate"
    assert lab.m.read(lab.a, layer=layer) == Snapshot(2)


def test_memory_expiry_write_race(lab):
    """TEST-106 / SC-106 读出时有效、写回时过期，禁止迟到的派生事实。"""
    assert write(lab).version == 1
    lab.time = 1061
    assert write(lab, 1, "B1", "late") == Receipt("conflict", 2)
    assert lab.m.read(lab.a) == Snapshot(2)


def test_memory_expiry_pending(lab):
    """TEST-106 / SC-106 追问过期早于确认结果，用户域禁止写入追问。"""
    from knowledge.processor.query_process.agent.service import Outcome
    pending = Target(kind="pending", host="H1", left="S1", right="S2", mode="1080p 75Hz")
    q = Outcome("clarify", "请确认扩展坞", "clarify")
    assert lab.m.write(lab.a, 0, message("p"), pending, q, explicit=True, layer="user").status == "rejected"
    assert lab.m.write(lab.a, 0, message("p"), pending, q, explicit=True).status == "written"
    assert lab.m.read(lab.a).expires == 1010
    lab.time = 1010
    assert lab.m.read(lab.a) == Snapshot(2)


def test_memory_expiry_consent_and_generation(lab):
    """TEST-106 / SC-106 撤销授权后请求立即拒绝，再授权使用新的版本。"""
    assert write(lab, layer="user").status == "written"
    assert write(lab).status == "written"
    lab.rights.clear()
    with pytest.raises(PermissionError):
        lab.m.read(lab.a, layer="user")
    with pytest.raises(PermissionError):
        write(lab, 1, "B2", "late", layer="user")
    lab.rights["a"] = Consent(actor="a", user="trusted", revision=2)
    assert lab.m.read(lab.a, layer="user") == Snapshot()
    session = lab.a.session
    lab.controls.docs[session.sid]["generation"] = 2
    with pytest.raises(HTTPException):
        lab.m.read(lab.a)
    with pytest.raises(HTTPException):
        write(lab, 1, "B1", "late")
    fresh = Access(session_for("a", session.sid))
    assert lab.m.read(fresh) == Snapshot()


@pytest.mark.parametrize("operation", ["read", "write"])
def test_memory_expiry_cleanup_failure(lab, operation):
    """TEST-106 / SC-106 已过期目标即使未删干净，回拨后重开仍不可读。"""
    import sqlite3

    assert write(lab).status == "written"
    db = lab.m.provider._db
    db.execute("CREATE TEMP TRIGGER fault BEFORE DELETE ON memory_values "
               "BEGIN SELECT RAISE(ROLLBACK, 'synthetic'); END")
    lab.time = 1060
    try:
        if operation == "read":
            assert lab.m.read(lab.a) == Snapshot(2)
        else:
            assert write(lab, 1, "B1", "late") == Receipt("conflict", 2)
    except sqlite3.Error:
        pass  # 允许上报清理失败，逻辑撤销必须已完成。
    lab.time = 1059
    assert lab.connect().read(lab.a) == Snapshot(2)
    assert db.execute("SELECT COUNT(*) FROM memory_values").fetchone() == (0,)


@pytest.mark.parametrize("fault", ["forget", "closed"])
def test_memory_forget_suspension_reopen(lab, monkeypatch, fault):
    """TEST-105 / SC-105 存储失联时，同进程的其他连接和重开实例不得发布旧值。"""
    from knowledge.test.query.memory_samples import respond
    from knowledge.test.query.test_agent_tools import run

    assert write(lab).status == "written"
    other = lab.connect()

    def unavailable(*args):
        raise TimeoutError

    if fault == "closed":
        lab.m.provider.close()
    else:
        monkeypatch.setattr(lab.m.provider, "forget", unavailable)
    out = respond(lab.m, lab.a, message("forget"), "忘记设备", run())
    assert out.outcome.code == "failed"
    assert write(lab, 1, "B1", "late", manager=other).status == "conflict"
    assert lab.connect().read(lab.a).target is None
    assert other.read(lab.a).version > 1


def test_memory_forget_suspension_receipt(lab, monkeypatch):
    """TEST-105 / SC-105 重放更早的清理回执不能解除新故障的停用状态。"""
    from knowledge.test.query.memory_samples import respond
    from knowledge.test.query.test_agent_tools import run

    assert lab.m.forget(lab.a, 0, "old") == Receipt("forgotten", 1)
    assert write(lab, 1).status == "written"

    def unavailable(*args):
        raise TimeoutError

    with monkeypatch.context() as patch:
        patch.setattr(lab.m.provider, "forget", unavailable)
        assert respond(lab.m, lab.a, message("forget"), "忘记设备", run()).outcome.code == "failed"
    assert lab.m.forget(lab.a, 0, "old") == Receipt("forgotten", 1)
    assert lab.m.read(lab.a).target is None


def test_memory_store_dialog_replay(lab):
    """TEST-103 / SC-103 跨连接重放旧来源不应覆盖目标，另一会话不共享收据。"""
    from knowledge.test.query.memory_samples import respond
    from knowledge.test.query.test_agent_tools import run

    assert write(lab).status == "written"
    source = message("followup")
    assert respond(lab.m, lab.a, source, "它有哪些接口", run()).outcome.code == "facts"
    assert write(lab, 1, "B2", "new").status == "written"
    lab.m.provider.close()
    fresh = lab.connect()
    before = fresh.read(lab.a)
    result = respond(fresh, lab.a, source, "忘记设备", run())
    assert result.memory == "conflict" and fresh.read(lab.a) == before
    assert respond(fresh, lab.b, source, "B1 接口", run()).memory == "written"
    assert "它有哪些接口".encode() not in lab.path.read_bytes()


def test_memory_store_offline_replay(lab):
    """TEST-103 / SC-103 断连时独立问题仍可降级，消息键不能在恢复后改绑。"""
    from knowledge.test.query.memory_samples import respond
    from knowledge.test.query.test_agent_tools import run

    assert write(lab).status == "written"
    source = message("offline")
    lab.m.provider.close()
    result = respond(lab.m, lab.a, source, "B1 的接口", run())
    assert result.outcome.code == "facts" and result.memory == "unavailable"
    fresh = lab.connect()
    assert respond(fresh, lab.a, message("new"), "B2 接口", run()).memory == "written"
    replay = respond(lab.connect(), lab.a, source, "忘记设备", run())
    assert replay.memory == "conflict" and fresh.read(lab.a).target.item == "B2"


def test_memory_correction_parallel_replay(lab):
    """TEST-104 / SC-104 同主异会话、同库并发重试，只有一次可执行。"""
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    from knowledge.test.query.memory_samples import respond
    from knowledge.test.query.test_agent_tools import run

    assert write(lab, layer="user").status == "written"
    gate = Barrier(2)
    second = lab.connect()

    def execute(pair):
        manager, access = pair
        gate.wait(3)
        return respond(manager, access, message("parallel"), "它有哪些接口", run(), layer="user")

    with ThreadPoolExecutor(2) as threads:
        replies = list(threads.map(execute, [(lab.m, lab.a), (second, lab.other)]))
    assert sorted(r.memory for r in replies) == ["conflict", "unchanged"]
    assert lab.m.read(lab.a, layer="user").version == 1
