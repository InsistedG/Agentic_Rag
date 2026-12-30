"""SC-119 真实进程退出，隔离 SQLite 和合成核验结果。"""
from contextlib import closing
from pathlib import Path
import os
import sqlite3
import subprocess
import sys
from uuid import uuid4

import pytest


SCOPE = "a" * 64
PAYLOAD = '{"answer":"synthetic"}'


def _worker(plugin, run_id, mode, now):
    def deny(event, args):
        if event in {"socket.connect", "socket.bind", "socket.getaddrinfo"}:
            raise AssertionError("offline")

    sys.addaudithook(deny)
    sys.path[:0] = [plugin, str(Path(__file__).resolve().parents[3])]
    from knowledge.utils import task_utils

    if mode == "legacy":
        task_utils.finish_query(run_id, "synthetic", "", "facts")
        assert task_utils.query_progress(run_id)["answer"] == "synthetic"
        os._exit(76)

    from knowledge.processor.query_process.recovery import checkpoint, store

    def record(label):
        with Path("steps.txt").open("a", encoding="ascii") as stream:
            print(label, file=stream)

    # 只记录已执行的节点名，保留原图、检查点和任务存储的实际调用。
    original = checkpoint._Advance.process

    def observed(self, state):
        record(self.name)
        return original(self, state)

    checkpoint._Advance.process = observed
    jobs = _store(Path.cwd(), int(now))
    if mode in ("staged", "interrupted", "paused"):
        lease = jobs.acquire(SCOPE, run_id)
        record("verify")
        jobs.stage(lease, PAYLOAD)
        if mode == "staged":
            os._exit(77)
        assert checkpoint.advance(jobs.path, lease, clock=jobs.clock, pause=True) is False
        if mode == "paused":
            assert jobs.pause(lease).status == "paused"
        os._exit(78)

    if mode == "cancelled":
        with pytest.raises(store.Conflict):
            jobs.acquire(SCOPE, run_id, resume=True)
        os._exit(79)
    lease = jobs.acquire(SCOPE, run_id, resume=True)
    if mode == "missing":
        with pytest.raises(checkpoint.Unavailable):
            checkpoint.advance(jobs.path, lease, clock=jobs.clock, resume=True)
        assert jobs.finish(lease, failed=True).status == "failed"
        os._exit(80)
    assert checkpoint.advance(jobs.path, lease, clock=jobs.clock, resume=True) is True
    if mode == "delivered":
        os._exit(81)
    assert mode == "committed" and jobs.finish(lease).answer == "synthetic"
    os._exit(82)


def _store(directory, now):
    from knowledge.processor.query_process.recovery.store import TaskStore

    return TaskStore(directory / "runs.db", clock=lambda: now, ttl=60, lease_seconds=10)


def _launch(tmp_path, run_id, mode, now, expected):
    from langgraph.checkpoint import sqlite as plugin

    # -I 不继承 PYTHONPATH，显式传入本次测试选中的插件目录。
    overlay = Path(plugin.__file__).resolve().parents[3]
    env = {k: os.environ[k] for k in ("SYSTEMROOT", "WINDIR", "PATH", "COMSPEC") if k in os.environ}
    env.update({k: str(tmp_path) for k in ("TEMP", "TMP", "HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA")})
    env.update(PYTHON_DOTENV_DISABLED="1", LANGSMITH_TRACING="false", LANGCHAIN_TRACING="false",
               LANGCHAIN_TRACING_V2="false", HF_HUB_OFFLINE="1", DO_NOT_TRACK="1")
    child = subprocess.run(
        [sys.executable, "-I", "-B", Path(__file__).resolve(), overlay, run_id, mode, str(now)],
        cwd=tmp_path, env=env, capture_output=True, timeout=60, check=False)
    assert child.returncode == expected, (mode, child.returncode, child.stderr[-1500:])


def test_recovery_restart_legacy(tmp_path):
    """TEST-119 / SC-119 原进程内任务即使已结束，进程退出后也取不到。"""
    from knowledge.utils import task_utils

    run_id = "r_" + uuid4().hex
    _launch(tmp_path, run_id, "legacy", 10, 76)
    assert task_utils.query_progress(run_id)["answer"] == ""


def _history(path):
    with closing(sqlite3.connect(path)) as db:
        rows = tuple(db.execute(f"SELECT * FROM {table} ORDER BY rowid").fetchall()
                     for table in ("checkpoints", "writes"))
        assert "synthetic" not in repr(rows) and SCOPE not in repr(rows)
        return rows


def _steps(directory):
    return (directory / "steps.txt").read_text(encoding="ascii").splitlines()


def test_recovery_restart_takeover(tmp_path):
    """TEST-119 / SC-119 三次异常退出，分别在暂停前、提交前和提交后丢失确认。"""
    from knowledge.processor.query_process.recovery import store

    rid = _store(tmp_path, 10).create(SCOPE).run_id
    _launch(tmp_path, rid, "interrupted", 10, 78)
    probe = _store(tmp_path, 19)
    assert probe.snapshot(SCOPE, rid) == store.Snapshot(rid, "running", 1)
    with pytest.raises(store.Conflict):
        probe.acquire(SCOPE, rid, resume=True)
    assert _steps(tmp_path) == ["verify", "seal"]
    paused = _history(probe.path)
    assert tuple(map(len, paused)) == (3, 6)

    # 租约恰好到期，只允许从最后一个已完整落库的标记接管。
    with pytest.raises(store.Conflict):
        _store(tmp_path, 20).acquire(SCOPE, rid)
    _launch(tmp_path, rid, "delivered", 20, 81)
    probe = _store(tmp_path, 29)
    assert probe.snapshot(SCOPE, rid) == store.Snapshot(rid, "running", 2)
    assert _steps(tmp_path) == ["verify", "seal", "deliver"]
    done = _history(probe.path)
    assert tuple(map(len, done)) == (4, 7)
    assert all(after[:len(before)] == before for before, after in zip(paused, done))

    _launch(tmp_path, rid, "committed", 30, 82)
    probe = _store(tmp_path, 31)
    expected = store.Snapshot(rid, "completed", 4, "synthetic")
    assert probe.snapshot(SCOPE, rid) == expected
    with closing(sqlite3.connect(probe.path)) as db:
        thread, epoch = db.execute("SELECT thread_id, epoch FROM runs").fetchone()
    assert epoch == 3
    with pytest.raises(store.Conflict):
        probe.finish(store.Lease(rid, thread, SCOPE, epoch))
    with pytest.raises(store.Conflict):
        probe.acquire(SCOPE, rid, resume=True)
    assert probe.cancel(SCOPE, rid) == probe.snapshot(SCOPE, rid) == expected
    assert _history(probe.path) == done and _steps(tmp_path) == ["verify", "seal", "deliver"]
    size = sum(p.stat().st_size for p in tmp_path.glob("runs.db*"))
    print(f"SC-119 rows=1 checkpoints=4 writes=7 bytes={size} ttl=60 lease=10")
    assert _store(tmp_path, 69).snapshot(SCOPE, rid) == expected
    expired = _store(tmp_path, 70)
    with pytest.raises(store.Missing):
        expired.snapshot(SCOPE, rid)
    assert expired.purge() == 1 and _history(expired.path) == ([], [])


def test_recovery_restart_missing(tmp_path):
    """TEST-119 / SC-119 仅有暂存结果而无图进度，重启后不得启动核验或发布。"""
    rid = _store(tmp_path, 10).create(SCOPE).run_id
    _launch(tmp_path, rid, "staged", 10, 77)
    _launch(tmp_path, rid, "missing", 20, 80)
    state = _store(tmp_path, 21).snapshot(SCOPE, rid)
    assert state.status == "failed" and not state.answer
    assert _steps(tmp_path) == ["verify"]


def test_recovery_restart_cancelled(tmp_path):
    """TEST-119 / SC-119 已确认暂停后取消，下一进程不得接续或改动图。"""
    jobs = _store(tmp_path, 10)
    rid = jobs.create(SCOPE).run_id
    _launch(tmp_path, rid, "paused", 10, 78)
    assert jobs.snapshot(SCOPE, rid).status == "paused"
    before = _history(jobs.path)
    cancelled = jobs.cancel(SCOPE, rid)
    _launch(tmp_path, rid, "cancelled", 20, 79)
    assert cancelled.status == "cancelled" and not cancelled.answer
    assert _store(tmp_path, 20).snapshot(SCOPE, rid) == cancelled
    assert _history(jobs.path) == before and _steps(tmp_path) == ["verify", "seal"]


if __name__ == "__main__":
    _worker(*sys.argv[1:])
