"""真实插件单独运行。禁止以缺插件跳过这组实验。"""
from contextlib import closing
from dataclasses import replace
import sqlite3

from langgraph.checkpoint.sqlite import SqliteSaver
import pytest

from knowledge.processor.query_process.recovery import checkpoint
from knowledge.test.query.test_recovery_checkpoint import Grant, setup_run


@pytest.fixture
def run(tmp_path):
    path = tmp_path / "runs.db"
    with closing(sqlite3.connect(path)) as admin:
        setup_run(admin)
        yield path, admin


def _rows(db):
    return {table: db.execute(f"SELECT * FROM {table} ORDER BY rowid").fetchall()
            for table in ("checkpoints", "writes")}


def advance(path, lease=Grant(), **options):
    return checkpoint.advance(path, lease, clock=lambda: 100, **options)


def test_recovery_graph_pause(run):
    """TEST-116 / SC-116 两次重开。完成后只认终点，不再写任何一条。"""
    path, db = run
    assert advance(path, pause=True) is False
    before = _rows(db)
    assert len(before["checkpoints"]) == 3
    with db:
        db.execute("UPDATE runs SET epoch=2")
    with pytest.raises(checkpoint.Unavailable):
        advance(path, resume=True)
    successor = replace(Grant(), epoch=2)
    assert advance(path, successor, resume=True) is True
    done = _rows(db)
    assert len(done["checkpoints"]) == 4
    assert done["checkpoints"][:3] == before["checkpoints"]
    assert advance(path, successor, resume=True) is True
    assert _rows(db) == done
    assert "SYNTHETIC_PRIVATE_SCOPE" not in repr(done)


def test_recovery_graph_direct(run):
    """TEST-116 / SC-116 完成后禁止把已存在的线程当新任务覆盖。"""
    path, db = run
    assert advance(path) is True
    done = _rows(db)
    with pytest.raises(checkpoint.Unavailable):
        advance(path)
    assert _rows(db) == done


def test_recovery_graph_empty(run):
    """TEST-116 / SC-116 未保存过检查点的运行不能盲目重启。"""
    path, db = run
    with pytest.raises(checkpoint.Unavailable):
        advance(path, resume=True)
    assert not any(_rows(db).values())


@pytest.mark.parametrize("column, value", [
    ("run_id", "other"), ("thread_id", "other"), ("scope", "other"), ("epoch", 2),
])
def test_recovery_graph_access(run, column, value, monkeypatch):
    """TEST-115 / SC-115 拒绝读取前不得接触原生反序列化。"""
    path, db = run
    assert advance(path, pause=True) is False
    old = _rows(db)
    monkeypatch.setattr(SqliteSaver, "get_tuple", lambda *a: pytest.fail("read_before_authorization"))
    with pytest.raises(checkpoint.Unavailable):
        advance(path, replace(Grant(), **{column: value}), resume=True)
    assert _rows(db) == old


@pytest.mark.parametrize("damage", [
    "missing", "broken", "schema", "step", "scope", "old_version", "bad_type",
    "metadata", "pending", "first_snapshot", "latest_snapshot", "first_write",
])
def test_recovery_graph_integrity(run, damage):
    """TEST-116 / SC-116 不完整、版本陈旧、伪造进度均禁止从旧节点补跑。"""
    path, db = run
    assert advance(path, pause=True) is False
    if damage == "latest_snapshot":
        assert advance(path, resume=True) is True
    latest = "WHERE rowid=(SELECT max(rowid) FROM checkpoints)"
    with db:
        if damage == "missing":
            db.execute("DELETE FROM checkpoints")
        elif damage == "broken":
            db.execute("UPDATE checkpoints SET checkpoint=X'FF' " + latest)
        elif damage == "scope":
            db.execute("UPDATE runs SET scope='changed'")
        elif damage == "metadata":
            db.execute("UPDATE checkpoints SET metadata='{}' " + latest)
        elif damage == "pending":
            db.execute("INSERT INTO writes SELECT thread_id,'',checkpoint_id,'x',8,'step','json',"
                       "'2' FROM checkpoints " + latest)
        elif damage in ("first_snapshot", "latest_snapshot"):
            db.execute("DELETE FROM checkpoints " + (latest if damage == "latest_snapshot"
                       else "WHERE rowid=(SELECT min(rowid) FROM checkpoints)"))
        elif damage == "first_write":
            db.execute("DELETE FROM writes WHERE rowid=(SELECT min(rowid) FROM writes)")
        else:
            serde = SqliteSaver(db).serde
            encoded = db.execute("SELECT type,checkpoint FROM checkpoints " + latest).fetchone()
            snapshot = serde.loads_typed(encoded)
            if damage == "old_version":
                snapshot["v"] = 1
            else:
                field = "step" if damage == "step" else "version"
                snapshot["channel_values"][field] = True if damage == "bad_type" else 7
            db.execute("UPDATE checkpoints SET type=?,checkpoint=? " + latest,
                       serde.dumps_typed(snapshot))
    damaged = _rows(db)
    grant = replace(Grant(), scope="changed") if damage == "scope" else Grant()
    with pytest.raises(checkpoint.Unavailable, match="^checkpoint_unavailable$"):
        advance(path, grant, resume=True)
    assert _rows(db) == damaged


def test_recovery_graph_error(run, monkeypatch):
    """TEST-116 / SC-116 底层异常正文不得写入 __error__ 或发送给宿主。"""
    path, db = run

    def fail(*args):
        raise RuntimeError("SYNTHETIC_PRIVATE_ERROR")

    monkeypatch.setattr(checkpoint._Advance, "__call__", fail)
    with pytest.raises(checkpoint.Unavailable, match="^checkpoint_unavailable$"):
        advance(path)
    assert "SYNTHETIC_PRIVATE_ERROR" not in repr(_rows(db))


@pytest.mark.parametrize("options", [{"resume": "false"}, {"pause": 1}, {"resume": True, "pause": True}])
def test_recovery_graph_flags(run, options):
    """TEST-116 / SC-116 无法确定操作语义时不得执行。"""
    path, db = run
    assert advance(path, pause=True) is False
    before = _rows(db)
    with pytest.raises(checkpoint.Unavailable):
        advance(path, **options)
    assert _rows(db) == before


@pytest.mark.parametrize("damage", [
    "write_channel", "write_value", "detached", "child", "epoch_bool", "epoch_str",
    "malformed_deadline", "malformed_expires",
])
def test_recovery_graph_inconsistent(run, damage):
    """TEST-116 / SC-116 检查残留写入与 SQLite 的宽松数值比较。"""
    path, db = run
    assert advance(path, pause=True) is False
    grant = Grant()
    with db:
        if damage == "write_channel":
            db.execute("UPDATE writes SET channel='other' WHERE channel='version'")
        elif damage == "write_value":
            db.execute("UPDATE writes SET value=X'02' WHERE channel='version'")
        elif damage in ("detached", "child"):
            ns = "" if damage == "detached" else "other"
            db.execute("INSERT INTO writes VALUES('thread-1',?,'orphan','x',0,'step','msgpack',X'01')",
                       (ns,))
        elif damage.startswith("epoch"):
            grant = replace(grant, epoch=True if damage == "epoch_bool" else "1")
        else:
            column = damage.removeprefix("malformed_")
            db.execute(f"UPDATE runs SET {column}='unknown'")
    before = _rows(db)
    with pytest.raises(checkpoint.Unavailable):
        advance(path, grant, resume=True)
    assert _rows(db) == before


@pytest.mark.parametrize("method", ["put", "put_writes", "get_tuple"])
@pytest.mark.parametrize("change", ["epoch=2", "status='cancelled'", "expires=100"])
def test_recovery_fence_plugin(run, method, change):
    """TEST-115 / SC-115 独立连接在插件初始化后撤销授权，真实读写全部拒绝。"""
    from langgraph.checkpoint.base import empty_checkpoint

    path, db = run
    with closing(sqlite3.connect(path)) as writer:
        saver = checkpoint._saver(writer, Grant(), lambda: 100, SqliteSaver)
        cfg = {"configurable": {"thread_id": "thread-1", "checkpoint_ns": ""}}
        cfg = saver.put(cfg, empty_checkpoint(), {}, {})
        saver.put_writes(cfg, [("step", 1)], "t")
        assert saver.get_tuple(cfg)
        old = _rows(db)
        with db:
            db.execute(f"UPDATE runs SET {change}")
        with pytest.raises(checkpoint.Unavailable):
            if method == "put":
                saver.put(cfg, empty_checkpoint(), {}, {})
            elif method == "put_writes":
                saver.put_writes(cfg, [("step", 2)], "new")
            else:
                saver.get_tuple(cfg)
        assert _rows(db) == old


@pytest.mark.parametrize("target", ["other", "child", "all", "old"])
def test_recovery_fence_read(run, target):
    """TEST-115 / SC-115 已获授权的本地 saver 也仅能读取所属线程最新进度。"""
    path, db = run
    assert advance(path, pause=True) is False
    with closing(sqlite3.connect(path)) as writer:
        saver = checkpoint._saver(writer, Grant(), lambda: 100, SqliteSaver)
        options = {"thread_id": "thread-1"}
        if target == "other":
            options["thread_id"] = "thread-2"
        elif target == "child":
            options["checkpoint_ns"] = "child"
        elif target == "old":
            options["checkpoint_id"] = _rows(db)["checkpoints"][0][2]
        with pytest.raises(checkpoint.Unavailable):
            if target == "all":
                list(saver.list(None))
            else:
                saver.get_tuple({"configurable": options})


def test_recovery_graph_context(run):
    """TEST-116 / SC-116 不继承父链中会被插件写进 metadata 的配置。"""
    from langchain_core.runnables.config import set_config_context

    path, db = run
    with set_config_context({"metadata": {"request": "SYNTHETIC_PRIVATE_PROMPT"}}):
        assert advance(path) is True
    assert "SYNTHETIC_PRIVATE" not in repr(_rows(db))
