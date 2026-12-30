"""SQLite 授权表与连接初始化使用真实任务，不触发外部客户端。"""
from contextlib import closing
import sqlite3

import pytest

from knowledge.processor.query_process.recovery import checkpoint, store


def _create(path):
    jobs = store.TaskStore(path, clock=lambda: 10, ttl=60, lease_seconds=10)
    owner = "a" * 64
    lease = jobs.acquire(owner, jobs.create(owner).run_id)
    jobs.stage(lease, '{"answer":"synthetic"}')
    with closing(sqlite3.connect(path)) as db:
        for name in ("checkpoints", "writes"):
            db.execute(f"CREATE TABLE {name}(thread_id TEXT, checkpoint_ns TEXT)")
    return lease


@pytest.mark.parametrize("damage", [
    "DROP TABLE run_clock_watermark",
    "DELETE FROM run_clock_watermark",
    "UPDATE run_clock_watermark SET observed='invalid'",
    "INSERT INTO run_clock_watermark VALUES (2,10)",
])
def test_checkpoint_expiry_broken(tmp_path, damage):
    """TEST-218 / SC-218 已有任务不能无时钟授权，连插件初始化都不得执行。"""
    path = tmp_path / "jobs.db"
    lease = _create(path)
    with closing(sqlite3.connect(path)) as db:
        with db:
            db.execute(damage)
        setup = []
        with pytest.raises(checkpoint.Unavailable):
            checkpoint._fence(db, lease, lambda: 11, lambda: setup.append(True))
        assert not setup
        assert not db.in_transaction


@pytest.mark.parametrize(("now", "exc"), [(20, store.Conflict), (70, store.Missing)])
def test_checkpoint_expiry_initial(tmp_path, now, exc):
    """TEST-218 / SC-218 初次拒绝时即持久化时间，不依赖原生插件执行读写。"""
    path = tmp_path / "jobs.db"
    lease = _create(path)
    with closing(sqlite3.connect(path)) as db:
        with pytest.raises(checkpoint.Unavailable):
            checkpoint._fence(db, lease, lambda: now)
        assert not db.in_transaction
    with pytest.raises(exc):
        store.TaskStore(path, clock=lambda: 19).finish(lease)


@pytest.mark.parametrize("table", ["writes", "checkpoints"])
def test_checkpoint_expiry_native_rollback(tmp_path, table):
    """TEST-218 / SC-218 直接使用底层触发器时，误捕获异常也不能提交半批。"""
    path = tmp_path / "jobs.db"
    lease = _create(path)
    now = 10
    with closing(sqlite3.connect(path)) as db:
        checkpoint._fence(db, lease, lambda: now)
        with db:
            sql = f"INSERT INTO {table} VALUES(?, '')"
            db.execute(sql, (lease.thread_id,))
            now = 20
            with pytest.raises(sqlite3.IntegrityError):
                db.execute(sql, (lease.thread_id,))
        assert db.execute(f"SELECT * FROM {table}").fetchall() == []
