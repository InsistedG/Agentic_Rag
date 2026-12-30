"""只在一次性合成目录对照 Mem0 的历史或本机向量库删除设置。"""
from contextlib import contextmanager, redirect_stderr, redirect_stdout
from importlib import metadata
import io
import json
import logging
import os
from pathlib import Path
import secrets
import sys
import tempfile
from types import SimpleNamespace
from unittest.mock import patch


_REQUIRED = {"mem0ai": "2.2.1", "qdrant-client": "1.20.1", "pydantic": "2.13.3", "numpy": "1.26.4"}
_BLOCK = {"socket.connect", "socket.getaddrinfo", "socket.sendto", "socket.sendmsg", "socket.bind",
          "subprocess.Popen", "os.system", "os.startfile", "os.spawn", "os.posix_spawn", "os.exec"}


def permitted(flags, versions):
    return (flags.isolated == flags.dont_write_bytecode == flags.no_site == 1
            and all(versions.get(k) == v for k, v in _REQUIRED.items()))


def offline(blocked):
    def audit(event, args):
        if (event in _BLOCK or (event == "open" and isinstance(args[0], (str, bytes))
                                and Path(os.fsdecode(args[0])).name.lower().startswith(".env"))):
            blocked.append(event)
            raise RuntimeError("offline")

    return audit


def _require(condition):
    if not condition:
        raise ValueError("incomplete_measurement")


def _check(client, filters, key, text):
    rows = client.get_all(filters=filters.copy())["results"]
    record = client.get(key)
    if text is None:
        _require(rows == [] and record is None)
        return
    _require(type(rows) is list and len(rows) == 1)
    for row in (record, rows[0]):
        _require(row["id"] == key and row["memory"] == text
                 and all(row[k] == value for k, value in filters.items()))


def _history(client, key, markers):
    rows = client.history(key)
    _require(type(rows) is list and all(row["memory_id"] == key for row in rows))
    found = {value for row in rows for value in (row["old_memory"], row["new_memory"]) if value in markers}
    return len(rows), len(found)


def _vector_connection(client, work):
    """仅核对固定版本 QdrantLocal 的一次性集合，布局变化直接中止。"""
    import sqlite3
    import stat

    _require(work.is_absolute() and work.resolve(strict=True) == work)
    local = client.vector_store.client._client
    _require(client.collection_name == "synthetic" and set(local.collections) == {"synthetic"})
    _require(Path(local.location) == work / "vectors")
    store = local.collections["synthetic"].storage
    conn = store.storage
    _require(type(conn) is sqlite3.Connection and not conn.in_transaction)
    path = work / "vectors" / "collection" / "synthetic" / "storage.sqlite"
    _require(Path(store.location) == path)
    databases = conn.execute("PRAGMA database_list").fetchall()
    _require(len(databases) == 1 and databases[0][:2] == (0, "main") and Path(databases[0][2]) == path)
    for item in (work, path.parents[2], path.parents[1], path.parent, path):
        info = item.lstat()
        _require(not getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)
        if item == path:
            _require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_size <= 64 * 1024**2)
        else:
            _require(stat.S_ISDIR(info.st_mode))
    return conn, path


@contextmanager
def vector_mode(client, work, enabled):
    _require(type(enabled) is bool)
    conn, _ = _vector_connection(client, work)

    def setting():
        value, = conn.execute("PRAGMA secure_delete").fetchone()
        _require(type(value) is int and value in (0, 1, 2))
        return value

    record = {"before": setting()}
    if enabled:
        conn.execute("PRAGMA secure_delete=ON").fetchall()
    record["active"] = setting()
    _require(record["active"] == (1 if enabled else record["before"]))
    yield record
    _require(_vector_connection(client, work)[0] is conn)
    record["closing"] = setting()
    _require(record["closing"] == record["active"])


def measure(open_db, markers, *, observe=None):
    old, new = markers
    scope = dict(user_id="test-a", run_id="test-one")
    controls = [(dict(scope, user_id="test-b"), "SYNTH_OTHER_ACTOR"),
                (dict(scope, run_id="test-two"), "SYNTH_OTHER_SESSION")]

    def add(client, filters, text):
        row, = client.add(text, infer=False, **filters)["results"]
        _require(type(row["id"]) is str and bool(row["id"]))
        return row["id"]

    def verify(client, target, value, other):
        _check(client, scope, target, value)
        for (filters, text), key in zip(controls, other, strict=True):
            _check(client, filters, key, text)

    with open_db() as client:
        target = add(client, scope, old)
        other = [add(client, filters, text) for filters, text in controls]
        _require(len({target, *other}) == 3)
        verify(client, target, old, other)
        if observe is not None:
            observe(client, "added")
        client.update(target, text=new)
        verify(client, target, new, other)
        if observe is not None:
            observe(client, "updated")
        client.delete(target)
        verify(client, target, None, other)
        if observe is not None:
            observe(client, "deleted")
        count, hits = _history(client, target, markers)

    with open_db() as reopened:
        verify(reopened, target, None, other)
        if observe is not None:
            observe(reopened, "reopened")
        left, visible = _history(reopened, target, markers)
    return dict(current_absent=True, reopened_absent=True, controls=2, history_before_close=count,
                history_after_reopen=left, markers_before_close=hits, markers_after_reopen=visible)


def scan(root, markers):
    """只读新目录内的小型普通文件，不跟随链接，不输出文件名和匹配内容。"""
    import stat

    hits = {name: set() for name in ("history", "vector", "other")}
    stack = [root]
    size = checked = entries = 0
    while stack:
        path = stack.pop()
        info = path.lstat()
        entries += 1
        if (entries > 256 or stat.S_ISLNK(info.st_mode)
                or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
            raise ValueError("unsafe_scan")
        if stat.S_ISDIR(info.st_mode):
            stack.extend(path.iterdir())
            continue
        size += info.st_size
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or size > 64 * 1024**2:
            raise ValueError("unsafe_scan")
        first = path.relative_to(root).parts[0]
        group = "vector" if first == "vectors" else "history" if first.startswith("history.db") else "other"
        data = path.read_bytes()
        hits[group].update(value for value in markers if value.encode("ascii") in data)
        checked += 1
    return dict(history_hits=len(hits["history"]), vector_hits=len(hits["vector"]),
                other_hits=len(hits["other"]), checked_files=checked,
                original_in_vectors=markers[0] in hits["vector"],
                revision_in_vectors=markers[1] in hits["vector"])


def vector_trial(open_db, work, markers, enabled):
    settings, stages = [], {}

    @contextmanager
    def configured():
        with open_db() as client, vector_mode(client, work, enabled) as record:
            settings.append(record)
            yield client

    def observe(client, stage):
        _, path = _vector_connection(client, work)
        data = path.read_bytes()
        stages[stage] = [value.encode("ascii") in data for value in markers]
        if stage == "added":
            _require(stages[stage] == [True, False])
        if stage == "updated":
            _require(stages[stage][1])

    summary = measure(configured, markers, observe=observe)
    summary.update(scan(work, markers))
    return dict(settings=settings, stages=stages, summary=summary)


def _check_rows(rows):
    flags = {"current_absent", "reopened_absent"}
    counts = {"history_before_close", "history_after_reopen", "markers_before_close",
              "markers_after_reopen", "history_hits", "vector_hits", "other_hits", "checked_files", "controls"}
    vector_flags = {"original_in_vectors", "revision_in_vectors"}
    for row in rows:
        _require(set(row) == flags | counts | vector_flags and all(row[k] is True for k in flags))
        _require(all(type(row[k]) is bool for k in vector_flags))
        _require(sum(row[k] for k in vector_flags) == row["vector_hits"])
        _require(all(type(row[k]) is int and row[k] >= 0 for k in counts))
        _require(row["controls"] == 2 and row["checked_files"] > 0)
        _require(all(row[k] <= 2 for k in ("markers_before_close", "markers_after_reopen",
                                           "history_hits", "vector_hits", "other_hits")))
        _require(not (row["history_after_reopen"] == 0 and row["markers_after_reopen"]))


def report(data, blocked):
    _require(not blocked and set(data) == {"file", "memory"})
    _check_rows(data.values())
    # 文件组必须能观察到原有问题，否则缺少阳性对照。
    _require(data["file"]["history_before_close"] > 0 and data["file"]["markers_before_close"] == 2)
    return dict(measured=True, external_events=0, real_writes=False, physical_erasure_verified=False, rows=data)


def vector_report(data, blocked):
    _require(not blocked and set(data) == {"default", "secure"})
    defaults = set()
    for mode, row in data.items():
        _require(set(row) == {"summary", "stages", "settings"})
        summary = row["summary"]
        _check_rows([summary])
        _require(summary["history_before_close"] == 3 and summary["markers_before_close"] == 2)
        _require(summary["history_after_reopen"] == summary["markers_after_reopen"] == 0)
        stages = row["stages"]
        _require(set(stages) == {"added", "updated", "deleted", "reopened"})
        for pair in stages.values():
            _require(type(pair) is list and len(pair) == 2 and all(type(hit) is bool for hit in pair))
        _require(stages["added"] == [True, False] and stages["updated"][1])
        _require(type(row["settings"]) is list and len(row["settings"]) == 2)
        for entry in row["settings"]:
            _require(set(entry) == {"before", "active", "closing"})
            _require(all(type(v) is int and v in (0, 1, 2) for v in entry.values()))
            defaults.add(entry["before"])
            expected = 1 if mode == "secure" else entry["before"]
            _require(entry["active"] == entry["closing"] == expected)
    _require(len(defaults) == 1)
    return dict(measured=True, external_events=0, real_writes=False, physical_erasure_verified=False, rows=data)


def _run(root, packages, blocked, *, compare=False):
    # 此入口只在独立进程运行，不在业务进程更改环境、导入路径或审计钩子。
    system = os.environ.get("SystemRoot", "")
    os.environ.clear()
    os.environ.update(SystemRoot=system, USERPROFILE=str(root), HOME=str(root), TEMP=str(root),
                      TMP=str(root), MEM0_TELEMETRY="false", MEM0_DIR=str(root),
                      HF_HUB_OFFLINE="1", PYTHON_DOTENV_DISABLED="1")
    logging.disable(logging.CRITICAL)
    os.chdir(root)
    sys.addaudithook(offline(blocked))
    versions = {d.metadata["Name"].lower().replace("_", "-"): d.version
                for d in metadata.distributions(path=[str(packages)])}
    _require(permitted(sys.flags, versions))
    sys.path.append(str(packages))
    # urllib3 导入时会尝试绑定 IPv6 回环以探测能力，本实验完全不需要网络。
    with patch("socket.has_ipv6", False):
        from mem0 import Memory
        from mem0.memory.main import EmbedderFactory, LlmFactory
        from mem0.memory import telemetry

    _require(not telemetry.MEM0_TELEMETRY)
    results = {}
    backends = ("default", "secure") if compare else ("file", "memory")
    for backend in backends:
        work = root / backend
        work.mkdir()
        history = str(work / "history.db") if backend == "file" else ":memory:"
        markers = ("SYNTH_OLD_" + secrets.token_hex(16), "SYNTH_NEW_" + secrets.token_hex(16))

        @contextmanager
        def open_db():
            cfg = {"history_db_path": history, "vector_store": {"provider": "qdrant", "config": {
                "path": str(work / "vectors"), "embedding_model_dims": 4, "collection_name": "synthetic"}}}
            vec = SimpleNamespace(embed=lambda *a, **kw: [1., 0., 0., 0.])
            with patch.object(EmbedderFactory, "create", return_value=vec), \
                 patch.object(LlmFactory, "create", return_value=object()):
                client = Memory.from_config(cfg)
                try:
                    _require(client.db.db_path == history)
                    yield client
                finally:
                    client.close()
                    client.vector_store.client.close()

        if compare:
            results[backend] = vector_trial(open_db, work, markers, backend == "secure")
        else:
            row = measure(open_db, markers)
            row.update(scan(work, markers))
            results[backend] = row
    return vector_report(results, blocked) if compare else report(results, blocked)


def main(argv):
    if (len(argv) != 2 or argv[0] not in ("--synthetic", "--compare-vector-delete")
            or not sys.flags.isolated
            or not sys.flags.no_site or not sys.flags.dont_write_bytecode):
        return 2
    packages = Path(argv[1])
    if not packages.is_absolute() or not packages.is_dir():
        return 2
    blocked = []
    old = Path.cwd()
    try:
        with tempfile.TemporaryDirectory(prefix="mem0-history-") as name:
            try:
                with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                    result = _run(Path(name), packages.resolve(strict=True), blocked,
                                  compare=argv[0] == "--compare-vector-delete")
            finally:
                os.chdir(old)
        _require(not blocked)
    except Exception:
        print(json.dumps(dict(measured=False, external_events=len(blocked), real_writes=False,
                              physical_erasure_verified=False)))
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
