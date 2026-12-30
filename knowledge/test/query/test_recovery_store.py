"""独立临时库，模拟可信服务端已校验的作用域。"""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, replace
import sqlite3

import pytest

from knowledge.processor.query_process.recovery import store

OWNER = "a" * 64
OTHER = "b" * 64


@pytest.fixture
def jobs(tmp_path):
    return store.TaskStore(tmp_path / "runs.db", clock=lambda: 10, ttl=60, lease_seconds=10)


def test_recovery_scope(jobs):
    """TEST-112 / SC-112 同主任务标识互异，任务与线程独立，不携带作用域。"""
    left, right = jobs.create(OWNER), jobs.create(OWNER)
    assert left != right and jobs.snapshot(OWNER, left.run_id) == left
    assert asdict(left) == dict(run_id=left.run_id, revision=0, status="queued", answer="")
    with sqlite3.connect(jobs.path) as db:
        threads = [r[0] for r in db.execute("SELECT thread_id FROM runs")]
    assert len({left.run_id, right.run_id, *threads}) == 4
    with pytest.raises(store.Missing):
        jobs.snapshot(OTHER, left.run_id)
    with pytest.raises(store.Missing):
        jobs.snapshot(OWNER, threads[0])
    assert store.TaskStore(jobs.path, clock=lambda: 11).snapshot(OWNER, left.run_id) == left


def test_recovery_scope_schema(jobs):
    """TEST-112 / SC-112 无效主体、未知版本及过期均拒绝读取。"""
    for key in ("", None, "session1", "A"*64):
        with pytest.raises(ValueError):
            jobs.create(key)
    one = jobs.create(OWNER)
    jobs.clock = lambda: 70
    with pytest.raises(store.Missing):
        jobs.snapshot(OWNER, one.run_id)
    two = jobs.create(OWNER)
    with sqlite3.connect(jobs.path) as db:
        db.execute("UPDATE runs SET schema_version=2")
    with pytest.raises(store.Missing):
        jobs.snapshot(OWNER, two.run_id)


def test_recovery_lease_concurrency(jobs):
    """TEST-113 / SC-113 六个独立连接争夺同一个运行。"""
    rid = jobs.create(OWNER).run_id

    def claim(i):
        try:
            return jobs.acquire(OWNER, rid)
        except store.Conflict:
            return None

    with ThreadPoolExecutor(6) as workers:
        leases = list(workers.map(claim, range(6)))
    assert leases.count(None) == 5
    assert jobs.snapshot(OWNER, rid) == store.Snapshot(rid, "running", 1)
    with pytest.raises(store.Missing):
        jobs.acquire(OTHER, rid, resume=True)


def test_recovery_lease_takeover(jobs):
    """TEST-113 / SC-113 只有显式接续才能接管，旧任和借来的租约不能改进度。"""
    rid = jobs.create(OWNER).run_id
    old = jobs.acquire(OWNER, rid)
    jobs.clock = lambda: 19
    with pytest.raises(store.Conflict):
        jobs.acquire(OWNER, rid, resume=True)
    jobs.clock = lambda: 20
    with pytest.raises(store.Conflict):
        jobs.acquire(OWNER, rid)
    with pytest.raises(store.Conflict):
        jobs.pause(old)
    new = jobs.acquire(OWNER, rid, resume=True)
    assert new == replace(old, epoch=2)
    for bad in (old, replace(new, thread_id="t_"+"1"*32), replace(new, epoch=3)):
        with pytest.raises(store.Conflict):
            jobs.pause(bad)
    with pytest.raises(store.Missing):
        jobs.pause(replace(new, scope=OTHER))
    assert jobs.pause(new) == store.Snapshot(rid, "paused", 3)
    with pytest.raises(store.Conflict):
        jobs.acquire(OWNER, rid)
    assert jobs.acquire(OWNER, rid, resume=True).epoch == 3


def test_recovery_lease_queued(jobs):
    """TEST-113 / SC-113 重试不能把未执行的请求当成可恢复任务。"""
    with pytest.raises(store.Conflict):
        jobs.acquire(OWNER, jobs.create(OWNER).run_id, resume=True)


@pytest.mark.parametrize("winner", ["cancelled", "completed", "race", "failed"])
def test_recovery_terminal(jobs, winner):
    """TEST-114 / SC-114 唯一终态，迟到结束与重复取消不能产生第二次生效。"""
    rid = jobs.create(OWNER).run_id
    lease = jobs.acquire(OWNER, rid)
    jobs.stage(lease, '{"answer":"ok"}')
    assert jobs.snapshot(OWNER, rid).answer == ""
    with pytest.raises(store.Missing):
        jobs.cancel(OTHER, rid)
    if winner == "race":
        with ThreadPoolExecutor(2) as workers:
            left = workers.submit(jobs.cancel, OWNER, rid)
            right = workers.submit(jobs.finish, lease)
            result = left.result()
            try:
                assert right.result() == result
            except store.Conflict:
                assert result.status == "cancelled"
    elif winner == "cancelled":
        result = jobs.cancel(OWNER, rid)
    else:
        result = jobs.finish(lease, failed=winner == "failed")
    if winner != "race":
        assert result.status == winner
    assert result.revision == 2
    assert result.answer == ("ok" if result.status == "completed" else "")
    assert jobs.cancel(OWNER, rid) == jobs.snapshot(OWNER, rid) == result
    for operation in (jobs.finish, jobs.pause):
        with pytest.raises(store.Conflict):
            operation(lease)
    with pytest.raises(store.Conflict):
        jobs.acquire(OWNER, rid, resume=True)


def test_recovery_terminal_purge(jobs):
    """TEST-114 / SC-114 物理过期回收限定线程，清理中断不得只删一张表。"""
    a = jobs.create(OWNER)
    jobs.clock = lambda: 11
    b = jobs.create(OTHER)
    with sqlite3.connect(jobs.path) as db:
        for name in ("checkpoints", "writes"):
            db.execute(f"CREATE TABLE {name} AS SELECT thread_id FROM runs")
        db.execute("CREATE TRIGGER fail BEFORE DELETE ON writes BEGIN SELECT RAISE(ABORT,'test'); END")
    jobs.clock = lambda: 70
    with pytest.raises(sqlite3.Error):
        jobs.purge()
    with sqlite3.connect(jobs.path) as db:
        assert db.execute("SELECT count(*) FROM checkpoints").fetchone()[0] == 2
        db.execute("DROP TRIGGER fail")
    assert jobs.purge() == 1
    assert jobs.purge() == 0
    with pytest.raises(store.Missing):
        jobs.snapshot(OWNER, a.run_id)
    assert jobs.snapshot(OTHER, b.run_id) == b
    with sqlite3.connect(jobs.path) as db:
        for name in ("checkpoints", "writes"):
            assert db.execute(f"SELECT thread_id FROM {name}").fetchall() == db.execute(
                "SELECT thread_id FROM runs").fetchall()


def test_recovery_terminal_no_payload(jobs):
    """TEST-114 / SC-114 不允许无核验结果的完成或用新结果替换原结果。"""
    rid = jobs.create(OWNER).run_id
    lease = jobs.acquire(OWNER, rid)
    with pytest.raises(store.Conflict):
        jobs.finish(lease)
    jobs.stage(lease, '{"answer":"ok"}')
    with pytest.raises(store.Conflict):
        jobs.stage(lease, '{"answer":"changed"}')
    jobs.pause(lease)
    assert jobs.cancel(OWNER, rid).status == "cancelled"


@pytest.mark.parametrize("field", ["expires", "deadline", "revision", "epoch"])
def test_recovery_scope_corrupt(jobs, field):
    """TEST-112 / SC-112 SQLite 动态类型损坏不可当作有效时间或版本。"""
    rid = jobs.create(OWNER).run_id
    with sqlite3.connect(jobs.path) as db:
        db.execute(f"UPDATE runs SET {field}='unknown'")
    with pytest.raises(store.Missing):
        jobs.snapshot(OWNER, rid)


def test_recovery_lease_type(jobs):
    """TEST-113 / SC-113 布尔值不可冒充首次租约。"""
    lease = jobs.acquire(OWNER, jobs.create(OWNER).run_id)
    with pytest.raises(store.Conflict):
        jobs.pause(replace(lease, epoch=True))


def test_recovery_lease_rollback(jobs):
    """TEST-113 / SC-113 已拒绝的到期租约不能因时钟回退或换连接复活。"""
    rid = jobs.create(OWNER).run_id
    lease = jobs.acquire(OWNER, rid)
    jobs.stage(lease, '{"answer":"synthetic"}')
    jobs.clock = lambda: 20
    with pytest.raises(store.Conflict):
        jobs.finish(lease)
    fresh = store.TaskStore(jobs.path, clock=lambda: 19)
    with pytest.raises(store.Conflict):
        fresh.finish(lease)
    assert fresh.acquire(OWNER, rid, resume=True).epoch == 2


@pytest.mark.parametrize("damage", [
    "DELETE FROM run_clock_watermark",
    "INSERT INTO run_clock_watermark VALUES(2,99)",
    "UPDATE run_clock_watermark SET observed=-1",
    "UPDATE run_clock_watermark SET observed='unknown'",
    "DROP TABLE run_clock_watermark",
])
def test_recovery_scope_watermark(jobs, damage):
    """TEST-112 / SC-112 已有运行库时钟损坏后，重开不得初始化为零。"""
    rid = jobs.create(OWNER).run_id
    with sqlite3.connect(jobs.path) as db:
        db.execute(damage)
    with pytest.raises(store.Missing):
        store.TaskStore(jobs.path, clock=lambda: 10).snapshot(OWNER, rid)
