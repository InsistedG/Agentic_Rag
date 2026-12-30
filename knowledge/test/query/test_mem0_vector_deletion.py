"""SPEC-124 · 只使用 pytest 新建的 SQLite 和内存替身，不导入 Mem0。"""
from contextlib import closing
from pathlib import Path
import sqlite3
from types import SimpleNamespace as NS

import pytest

from knowledge.test.query import mem0_history_probe as probe


def database(work):
    path = work / "vectors" / "collection" / "synthetic" / "storage.sqlite"
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def client_for(path, conn):
    store = NS(storage=conn, location=path)
    local = NS(location=str(path.parents[2]), collections={"synthetic": NS(storage=store)})
    return NS(collection_name="synthetic", vector_store=NS(client=NS(_client=local)))


def setting(conn):
    return conn.execute("PRAGMA secure_delete").fetchone()[0]


@pytest.mark.parametrize("mode,initial", [(False, 0), (False, 1), (False, 2), (True, 0), (True, 1), (True, 2)])
def test_only_own_connection(tmp_path, mode, initial):
    """TEST-399 / SC-399 记录初值、生效值和关闭前值。默认组禁止写设置。"""
    path = database(tmp_path)
    with closing(sqlite3.connect(path)) as conn, closing(sqlite3.connect(path)) as control:
        conn.execute("PRAGMA secure_delete=" + ["OFF", "ON", "FAST"][initial])
        control.execute("PRAGMA secure_delete=OFF")
        traces = []
        conn.set_trace_callback(traces.append)
        with probe.vector_mode(client_for(path, conn), tmp_path, mode) as record:
            assert setting(conn) == (1 if mode else initial)
            assert setting(control) == 0
        actual = 1 if mode else initial
        assert record == {"before": initial, "active": actual, "closing": actual}
        assert sum("=" in sql for sql in traces) == int(mode)


@pytest.mark.parametrize("fault", ["foreign", "hardlink", "extra", "transaction", "collection", "name",
                                   "directory", "claimed", "memory", "fake", "mode", "relative", "reparse"])
def test_reject_before_change(tmp_path, fault, monkeypatch):
    """TEST-399 / SC-399 附库、链接、错库、活跃事务和宽松类型均不允许更改。"""
    work = tmp_path / "run"
    path = database(work)
    target = {"foreign": tmp_path / "other.sqlite", "memory": ":memory:"}.get(fault, path)
    with closing(sqlite3.connect(target)) as conn:
        conn.execute("PRAGMA secure_delete=OFF")
        client = client_for(path, conn)
        local = client.vector_store.client._client
        store = local.collections["synthetic"].storage
        if fault == "hardlink":
            (tmp_path / "link").hardlink_to(path)
        elif fault == "extra":
            conn.execute("ATTACH DATABASE ':memory:' AS extra")
        elif fault == "transaction":
            conn.execute("BEGIN")
        elif fault == "collection":
            local.collections["extra"] = local.collections["synthetic"]
        elif fault == "name":
            client.collection_name = "extra"
        elif fault == "directory":
            local.location = str(tmp_path)
        elif fault == "claimed":
            store.location = tmp_path / "other.sqlite"
        elif fault == "fake":
            store.storage = NS(execute=conn.execute, in_transaction=False)
        elif fault == "relative":
            work = Path("run")
        elif fault == "reparse":
            original = Path.lstat

            def attributes(item):
                if item == path.parent:
                    return NS(st_mode=original(item).st_mode, st_file_attributes=1024)
                return original(item)

            monkeypatch.setattr(Path, "lstat", attributes)
        with pytest.raises(ValueError):
            with probe.vector_mode(client, work, 1 if fault == "mode" else True):
                pytest.fail("unsafe entry")
        assert setting(conn) == 0


@pytest.mark.parametrize("fault", ["drift", "replaced", "attached"])
def test_recheck_before_close(tmp_path, fault):
    """TEST-399 / SC-399 设置、集合连接和主库在关闭前仍需与打开时一致。"""
    path = database(tmp_path)
    with closing(sqlite3.connect(path)) as conn, closing(sqlite3.connect(path)) as another:
        client = client_for(path, conn)
        with pytest.raises(ValueError):
            with probe.vector_mode(client, tmp_path, True):
                if fault == "drift":
                    conn.execute("PRAGMA secure_delete=OFF")
                elif fault == "replaced":
                    another.execute("PRAGMA secure_delete=ON")
                    client.vector_store.client._client.collections["synthetic"].storage.storage = another
                else:
                    conn.execute("ATTACH DATABASE ':memory:' AS extra")


def trial(work, enabled, fault=None):
    from contextlib import contextmanager
    from knowledge.test.query.test_mem0_history_probe import Store

    markers = ("REVISION_OLD_123", "REVISION_NEW_456")
    path = database(work)
    sdk = Store("memory")
    add, update, delete = sdk.add, sdk.update, sdk.delete

    @contextmanager
    def open_db():
        with sdk.open(), closing(sqlite3.connect(path)) as conn:
            conn.execute("CREATE TABLE IF NOT EXISTS sample (value TEXT)")
            conn.execute("PRAGMA secure_delete=OFF")
            sdk.__dict__.update(vars(client_for(path, conn)))

            def insert(text, **kwargs):
                if text == markers[0] and fault != "add":
                    with conn:
                        conn.execute("INSERT INTO sample VALUES (?)", (text,))
                return add(text, **kwargs)

            def revise(key, *, text):
                if fault != "update":
                    with conn:
                        conn.execute("UPDATE sample SET value=?", (text,))
                update(key, text=text)

            def remove(key):
                with conn:
                    conn.execute("DELETE FROM sample")
                delete(key)

            sdk.add, sdk.update, sdk.delete = insert, revise, remove
            yield sdk

    return probe.vector_trial(open_db, work, markers, enabled)


@pytest.mark.parametrize("enabled", [True, False])
def test_verified_vector_lifecycle(tmp_path, enabled):
    """TEST-400 / SC-400 核对新增、更正、删除、重开四次文件探测和两次连接记录。"""
    row = trial(tmp_path, enabled)
    assert row["settings"] == [dict(before=0, active=int(enabled), closing=int(enabled))] * 2
    assert row["stages"] == {
        "added": [True, False], "updated": [False, True],
        "deleted": [False, not enabled], "reopened": [False, not enabled],
    }
    assert row["summary"]["vector_hits"] == int(not enabled)
    assert row["summary"]["reopened_absent"] and row["summary"]["controls"] == 2


@pytest.mark.parametrize("fault", ["add", "update"])
def test_no_false_negative(tmp_path, fault):
    """TEST-400 / SC-400 若当前文件从未检出相应标记，不得对删除下结论。"""
    with pytest.raises(ValueError):
        trial(tmp_path, True, fault)


def test_legacy_measure_signature():
    """TEST-400 / SC-400 旧版两个位置参数保留原输出。"""
    from knowledge.test.query.test_mem0_history_probe import Store

    row = probe.measure(Store("memory").open, ("OLD", "NEW"))
    assert set(row) == {"current_absent", "reopened_absent", "controls", "history_before_close",
                        "history_after_reopen", "markers_before_close", "markers_after_reopen"}


@pytest.mark.parametrize("fault", ["valid", "missing", "blocked", "metadata", "duplicate", "lost",
                                   "active", "closing", "type", "baseline", "default", "add", "update",
                                   "history", "flag", "stages", "controls", "extra", "count", "missing_file"])
def test_comparison_contract(tmp_path, fault):
    """TEST-401 / SC-401 无论是否有残留，试验有效均不得代替业务准入。"""
    data = {key: trial(tmp_path / key, key == "secure") for key in ("default", "secure")}
    secure = data["secure"]
    row = secure["summary"]
    if fault == "missing":
        data.pop("default")
    elif fault == "metadata":
        secure["metadata"] = "not public"
    elif fault == "duplicate":
        secure["settings"].append(secure["settings"][0])
    elif fault == "lost":
        secure["settings"].pop()
    elif fault in {"active", "closing"}:
        secure["settings"][1][fault] = 0
    elif fault == "type":
        secure["settings"][0]["before"] = False
    elif fault == "baseline":
        data["default"]["settings"][0].update(active=1, closing=1)
    elif fault == "default":
        secure["settings"][1]["before"] = 1
    elif fault == "add":
        secure["stages"]["added"] = [False, False]
    elif fault == "update":
        secure["stages"]["updated"] = [True, False]
    elif fault == "flag":
        secure["stages"]["deleted"] = [0, 0]
    elif fault == "stages":
        secure["stages"].pop("reopened")
    elif fault == "missing_file":
        row["checked_files"] = 0
    elif fault == "history":
        row["markers_before_close"] = 1
    elif fault == "controls":
        row["controls"] = 1
    elif fault == "extra":
        row["raw"] = "not public"
    elif fault == "count":
        row.update(vector_hits=True, revision_in_vectors=True)
    if fault != "valid":
        with pytest.raises(ValueError):
            probe.vector_report(data, ["external"] if fault == "blocked" else [])
        return
    result = probe.vector_report(data, [])
    assert result == dict(measured=True, external_events=0, physical_erasure_verified=False,
                          real_writes=False, rows=data)
    assert "REVISION_" not in str(result)
    row.update(vector_hits=1, revision_in_vectors=True)
    assert probe.vector_report(data, [])["physical_erasure_verified"] is False


@pytest.mark.parametrize("option,flag", [("--compare-vector-delete", True), ("--synthetic", False)])
def test_explicit_selection(tmp_path, monkeypatch, capsys, option, flag):
    """TEST-401 / SC-401 仅新命令执行对照，旧入口不动设置，审计失败不得输出诊断内容。"""
    calls = []

    def runner(root, packages, blocked, *, compare=False):
        assert root != packages and root.is_dir() and packages == tmp_path.resolve()
        calls.append(compare)
        blocked.append("external")
        return dict(raw="not public")

    monkeypatch.setattr(probe, "_run", runner)
    flags = NS(isolated=1, no_site=1, dont_write_bytecode=1)
    monkeypatch.setattr(probe, "sys", NS(flags=flags))
    assert probe.main([option, str(tmp_path)]) == 1
    assert calls == [flag]
    output = capsys.readouterr().out
    assert "not public" not in output and '"measured": false' in output
    flags.no_site = 0
    assert probe.main([option, str(tmp_path)]) == 2
    assert calls == [flag]
