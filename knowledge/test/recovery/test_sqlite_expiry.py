"""真实 SQLite 插件与任务库共用同一文件，关闭连接不能让已观察到的到期失效。"""
from contextlib import closing
import sqlite3

from langgraph.checkpoint.base import empty_checkpoint
from langgraph.checkpoint.sqlite import SqliteSaver
import pytest

from knowledge.processor.query_process.recovery import checkpoint, store
from knowledge.test.recovery.test_sqlite import _rows


class Clock:
    now = 100

    def __call__(self):
        return self.now


def _prepare(path, clock, ttl):
    jobs = store.TaskStore(path, clock=clock, ttl=ttl, lease_seconds=10)
    scope = "a" * 64
    lease = jobs.acquire(scope, jobs.create(scope).run_id)
    jobs.stage(lease, '{"answer":"synthetic"}')
    # 模拟图在封存后中断，尚未将任务从 running 改为 paused。
    assert checkpoint.advance(path, lease, clock=clock, pause=True) is False
    return lease


def _reopen(path, clock, lease, before, ttl):
    clock.now = 90
    jobs = store.TaskStore(path, clock=clock, ttl=ttl, lease_seconds=10)
    with closing(sqlite3.connect(path)) as reader:
        assert _rows(reader) == before
        with pytest.raises(store.Missing if ttl < 10 else store.Conflict):
            jobs.finish(lease)
        with pytest.raises(checkpoint.Unavailable):
            checkpoint.advance(path, lease, clock=clock, resume=True)
        assert _rows(reader) == before
        if ttl < 10:
            with pytest.raises(store.Missing):
                jobs.acquire(lease.scope, lease.run_id, resume=True)
            return

        successor = jobs.acquire(lease.scope, lease.run_id, resume=True)
        assert successor.epoch == lease.epoch + 1 and successor.thread_id == lease.thread_id
        assert checkpoint.advance(path, successor, clock=clock, resume=True) is True
        done = jobs.finish(successor)
        assert done.status == "completed" and done.answer == "synthetic"
        after = _rows(reader)
        for table, rows in before.items():
            assert after[table][:-1] == rows


@pytest.mark.parametrize("ttl", [60, 5], ids=["lease_deadline", "task_expiry"])
@pytest.mark.parametrize("method", ["get_tuple", "list", "put", "put_writes"])
def test_sqlite_expiry_reopen(tmp_path, ttl, method):
    """TEST-218 / SC-218 读写拒绝后断开全部连接，回拨不能使旧租约交付或覆写。"""
    path, clock = tmp_path / "runs.db", Clock()
    lease = _prepare(path, clock, ttl)
    config = {"configurable": {"thread_id": lease.thread_id, "checkpoint_ns": ""}}
    with closing(sqlite3.connect(path)) as db:
        saver = checkpoint._saver(db, lease, clock, SqliteSaver)
        latest = saver.get_tuple(config)
        history = list(saver.list(config))
        assert len(history) == 3 and history[0] == latest
        before = _rows(db)
        clock.now = 100 + min(10, ttl)
        with pytest.raises(checkpoint.Unavailable):
            if method == "get_tuple":
                saver.get_tuple(config)
            elif method == "list":
                list(saver.list(config))
            elif method == "put":
                saver.put(latest.config, empty_checkpoint(), {}, {})
            else:
                saver.put_writes(latest.config, [("step", 2)], "late")
        assert not db.in_transaction and _rows(db) == before
    _reopen(path, clock, lease, before, ttl)


@pytest.mark.parametrize("ttl", [60, 5], ids=["lease_deadline", "task_expiry"])
@pytest.mark.parametrize("writes", [
    [("step", 2), ("version", 1)],
    [("__error__", "synthetic"), ("__resume__", 2)],
], ids=["insert_or_ignore", "insert_or_replace"])
@pytest.mark.parametrize("expires_after", [1, 2], ids=["first_row", "last_row"])
def test_sqlite_expiry_batch(tmp_path, ttl, writes, expires_after):
    """TEST-218 / SC-218 首行或末行写入后到期，提交前整批回滚且独立保存到期时间。"""
    path, clock = tmp_path / "runs.db", Clock()
    lease = _prepare(path, clock, ttl)
    inserted = []

    def expire(channel):
        inserted.append(channel)
        if len(inserted) == expires_after:
            clock.now = 100 + min(10, ttl)

    with closing(sqlite3.connect(path)) as db:
        saver = checkpoint._saver(db, lease, clock, SqliteSaver)
        latest = saver.get_tuple({"configurable": {"thread_id": lease.thread_id}})
        before = _rows(db)
        # 以插件实际插入行为界，不依赖内部检查时钟的次数。
        db.create_function("expire_batch", 1, expire)
        db.execute("""CREATE TEMP TRIGGER expire_batch AFTER INSERT ON main.writes
                      WHEN NEW.task_id='in_flight'
                      BEGIN SELECT expire_batch(NEW.channel); END""")
        with pytest.raises((sqlite3.IntegrityError, checkpoint.Unavailable)):
            saver.put_writes(latest.config, writes, "in_flight")
        assert inserted == [name for name, _ in writes[:expires_after]]
        assert not db.in_transaction and _rows(db) == before
    _reopen(path, clock, lease, before, ttl)
