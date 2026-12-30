"""故障注入仅作用于本用例的临时运行库。"""
from contextlib import closing
import sqlite3

import pytest

from knowledge.processor.query_process.recovery.store import Conflict, Missing, TaskStore


SCOPE = "a" * 64


@pytest.mark.parametrize("action", ["ABORT", "ROLLBACK", "FAIL"])
@pytest.mark.parametrize("table", ["writes", "runs"])
def test_store_expiry_purge(tmp_path, action, table):
    """TEST-217 / SC-217 到期批次不留部分删除，失败后回拨也不能重新展示旧答案。"""
    path = tmp_path / "jobs.db"
    now = 10
    jobs = TaskStore(path, clock=lambda: now, ttl=60)
    expired = jobs.create(SCOPE)
    lease = jobs.acquire(SCOPE, expired.run_id)
    jobs.stage(lease, '{"answer":"synthetic"}')
    assert jobs.finish(lease).status == "completed"
    now = 11
    current = jobs.create(SCOPE)
    with closing(sqlite3.connect(path)) as admin:
        for name in ("checkpoints", "writes"):
            admin.execute(f"CREATE TABLE {name} AS SELECT thread_id FROM runs")
        admin.execute(f"""CREATE TRIGGER stop_cleanup BEFORE DELETE ON {table}
                          BEGIN SELECT RAISE({action},'synthetic'); END""")
        now = 70
        with pytest.raises(sqlite3.IntegrityError, match="synthetic"):
            jobs.purge()
        for name in ("runs", "checkpoints", "writes"):
            assert admin.execute(f"SELECT COUNT(*) FROM {name}").fetchone() == (2,)
        admin.execute("DROP TRIGGER stop_cleanup")

    reopened = TaskStore(path, clock=lambda: 69)
    with pytest.raises(Missing):
        reopened.snapshot(SCOPE, expired.run_id)
    assert reopened.snapshot(SCOPE, current.run_id) == current
    assert reopened.purge() == 1
    assert reopened.purge() == 0


@pytest.mark.parametrize("action", ["ABORT", "ROLLBACK"])
def test_store_expiry_failed_takeover(tmp_path, action):
    """TEST-217 / SC-217 接管写入失败时旧主依旧失效，允许真正的新主接管。"""
    path = tmp_path / "jobs.db"
    now = 10
    jobs = TaskStore(path, clock=lambda: now, lease_seconds=10)
    lease = jobs.acquire(SCOPE, jobs.create(SCOPE).run_id)
    jobs.stage(lease, '{"answer":"synthetic"}')
    with closing(sqlite3.connect(path)) as admin:
        admin.execute(f"""CREATE TRIGGER stop_takeover BEFORE UPDATE OF epoch ON runs
                          BEGIN SELECT RAISE({action},'synthetic'); END""")
        now = 20
        with pytest.raises(sqlite3.IntegrityError, match="synthetic"):
            jobs.acquire(SCOPE, lease.run_id, resume=True)
        admin.execute("DROP TRIGGER stop_takeover")
    reopened = TaskStore(path, clock=lambda: 19)
    with pytest.raises(Conflict):
        reopened.finish(lease)
    successor = reopened.acquire(SCOPE, lease.run_id, resume=True)
    assert successor.epoch == lease.epoch + 1
    assert reopened.finish(successor).answer == "synthetic"


@pytest.mark.parametrize("time", [False, True, -0.5, -1, float("inf"), float("nan"), "12", 2**63])
def test_store_expiry_reject_clock(tmp_path, time):
    """TEST-217 / SC-217 非法时钟不能被转换为一次有效访问，也不污染持久时间。"""
    jobs = TaskStore(tmp_path / "jobs.db", clock=lambda: 10)
    job = jobs.create(SCOPE)
    jobs.clock = lambda: time
    with pytest.raises(Missing):
        jobs.snapshot(SCOPE, job.run_id)
    jobs.clock = lambda: 11
    assert jobs.snapshot(SCOPE, job.run_id) == job
