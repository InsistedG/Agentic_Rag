"""SPEC-039 原生 SQLite 写入的授权及无插件回退。"""
from contextlib import closing
from dataclasses import dataclass
import sqlite3

import pytest

from knowledge.processor.query_process.recovery import checkpoint


@dataclass(frozen=True)
class Grant:
    run_id: str = "run-1"
    thread_id: str = "thread-1"
    scope: str = "SYNTHETIC_PRIVATE_SCOPE"
    epoch: int = 1


def setup_run(db, *, with_clock=True):
    db.executescript("""
        CREATE TABLE runs(run_id TEXT PRIMARY KEY,thread_id TEXT UNIQUE,scope TEXT,
                          epoch INTEGER,status TEXT,deadline INTEGER,expires INTEGER,
                          schema_version INTEGER);
        INSERT INTO runs VALUES('run-1','thread-1','SYNTHETIC_PRIVATE_SCOPE',1,'running',200,120,1);
    """)
    if with_clock:
        db.executescript("""
            CREATE TABLE run_clock_watermark(id INTEGER PRIMARY KEY, observed INTEGER NOT NULL);
            INSERT INTO run_clock_watermark VALUES(1,100);
        """)


@pytest.fixture
def connections(tmp_path):
    path = tmp_path / "runs.db"
    with closing(sqlite3.connect(path)) as writer, closing(sqlite3.connect(path)) as admin:
        setup_run(admin)
        for table in ("checkpoints", "writes"):
            admin.execute(f"""CREATE TABLE {table}(thread_id TEXT, checkpoint_ns TEXT,
                              payload TEXT, PRIMARY KEY(thread_id, checkpoint_ns))""")
        now = [100]
        checkpoint._fence(writer, Grant(), lambda: now[0])
        yield writer, admin, now


@pytest.mark.parametrize("table", ["checkpoints", "writes"])
@pytest.mark.parametrize("change", [
    "epoch=2", "scope='other'", "schema_version=2", "status='cancelled'",
    "status='completed'", "deadline=100", "expires=100", "run_id='other'",
    "thread_id='other'", "clock", "thread", "namespace",
])
def test_recovery_fence(connections, table, change):
    """TEST-115 / SC-115 预检之后换主、过期或取消均拦截，禁止异线程与子图。"""
    writer, admin, now = connections
    sql = f"INSERT OR REPLACE INTO {table} VALUES(?,?,?)"
    with writer:
        writer.execute(sql, ("thread-1", "", "ok"))
    thread, namespace = "thread-1", ""
    if change == "clock":
        now[0] = 120
    elif change == "thread":
        thread = "thread-2"
    elif change == "namespace":
        namespace = "child"
    else:
        with admin:
            admin.execute(f"UPDATE runs SET {change}")
    with pytest.raises(sqlite3.IntegrityError), writer:
        writer.execute(sql, (thread, namespace, "late"))
    assert admin.execute(f"SELECT payload FROM {table}").fetchall() == [("ok",)]


@pytest.mark.parametrize("resume", [False, True])
def test_recovery_graph_missing_plugin(tmp_path, monkeypatch, resume):
    """TEST-116 / SC-116 禁止缺插件时从头执行或默默成功。"""
    import sys
    monkeypatch.setitem(sys.modules, "langgraph.checkpoint.sqlite", None)
    path = tmp_path / "runs.db"
    with closing(sqlite3.connect(path)) as db:
        setup_run(db, with_clock=False)
    with pytest.raises(checkpoint.Unavailable, match="^checkpoint_unavailable$"):
        checkpoint.advance(path, Grant(), clock=lambda: 100, resume=resume)
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall() == [("runs",)]


@pytest.mark.parametrize("first", ["read", "checkpoints", "writes"])
def test_recovery_fence_local_clock(connections, first):
    """TEST-115 / SC-115 前次授权失败及触发器回滚，均不能抹去该连接观察到的到期时间。"""
    writer, admin, now = connections
    now[0] = 120
    if first == "read":
        with pytest.raises(checkpoint.Unavailable):
            checkpoint._check(writer)
    else:
        with pytest.raises(sqlite3.IntegrityError), writer:
            writer.execute(f"INSERT INTO {first} VALUES('thread-1','','late')")
    now[0] = 90
    with pytest.raises(checkpoint.Unavailable):
        checkpoint._check(writer)
    for table in ("checkpoints", "writes"):
        with pytest.raises(sqlite3.IntegrityError), writer:
            writer.execute(f"INSERT INTO {table} VALUES('thread-1','','late')")
        assert not admin.execute(f"SELECT * FROM {table}").fetchall()


@pytest.mark.parametrize("change", [
    "UPDATE run_clock_watermark SET observed=120",
    "UPDATE run_clock_watermark SET observed='invalid'",
    "UPDATE run_clock_watermark SET observed=-1",
    "UPDATE run_clock_watermark SET observed=99.5",
    "DELETE FROM run_clock_watermark",
    "UPDATE run_clock_watermark SET id=2",
    "INSERT INTO run_clock_watermark VALUES(2,109)",
])
@pytest.mark.parametrize("operation", ["read", "checkpoints", "writes"])
def test_recovery_fence_committed_clock(tmp_path, connections, change, operation):
    """TEST-115 / SC-115 另一连接已提交的失效水位或损坏记录必须阻止本连接访问。"""
    _, admin, now = connections
    with admin:
        admin.execute("UPDATE run_clock_watermark SET observed=110")
    with closing(sqlite3.connect(tmp_path / "runs.db")) as writer:
        checkpoint._fence(writer, Grant(), lambda: now[0])
        with admin:
            admin.execute(change)
        if operation == "read":
            with pytest.raises(checkpoint.Unavailable):
                checkpoint._check(writer)
        else:
            with pytest.raises(sqlite3.IntegrityError), writer:
                writer.execute(f"INSERT INTO {operation} VALUES('thread-1','','late')")
            assert not admin.execute(f"SELECT * FROM {operation}").fetchall()
