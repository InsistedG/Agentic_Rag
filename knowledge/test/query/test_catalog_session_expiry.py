"""SPEC-128 · 进程内合成会话的两种时钟及回收。"""
from types import SimpleNamespace

import pytest

from knowledge.api import query_access as access
from knowledge.test.query.test_catalog_session_http import browser, build, chain, focus, lab, send


@pytest.fixture
def env(lab, monkeypatch):
    app = build(lab)
    state = SimpleNamespace(lab=lab, tick=100., sessions=app.state.workbench_sessions,
                            db=app.state.session_service._memory.provider)
    monkeypatch.setattr(access, "monotonic", lambda: state.tick)
    with browser(app) as client:
        state.client = client
        yield state


def begin(env, query=None, stream=False):
    r = send(env.client, query or chain("D2").question, stream=stream)
    assert r.status_code == 200
    return r.json()


def ttl(env, sid):
    row = focus(env.client, sid)
    assert row.status_code == 200
    return int(row.headers["X-Device-TTL-Ms"])


@pytest.mark.parametrize("elapsed,wall,expected", [
    (0., 0, 1800000), (1.25, 0, 1798750), (1799.75, 0, 250),
    (120, 3500, 100000), (1799, 3599, 1000), (90, -10, 1710000),
])
def test_clamp_lifetime(env, elapsed, wall, expected):
    """TEST-413 / SC-413 先到期的授权或目标决定界面期限，不允许读操作复活。"""
    sid = begin(env)["session_id"]
    assert ttl(env, sid) == 1800000
    env.tick += elapsed
    env.lab.now += wall
    assert ttl(env, sid) == expected
    env.tick = 1900.
    assert focus(env.client, sid).status_code == 404


def test_pending_limit_and_renew(env):
    """TEST-413 / SC-413 待补五分钟。合法提交续期，焦点读取不延长。"""
    sid = begin(env, chain("D2").question.replace(" 75Hz", ""))["session_id"]
    assert ttl(env, sid) == 300000
    env.lab.now += 299
    env.tick += 1799.5
    assert ttl(env, sid) == 500
    rev = focus(env.client, sid).headers["X-Device-Version"]
    assert send(env.client, "75Hz", sid, version=rev).json()["outcome"] == "yes"
    assert ttl(env, sid) == 1800000
    env.tick += 1799.
    assert ttl(env, sid) == 1000
    env.tick += 1.
    assert focus(env.client, sid).status_code == 404


def rows(env, scope=None):
    result = []
    for table in ("memory_values", "memory_receipts", "memory_heads"):
        sql = f"SELECT COUNT(*) FROM {table}"
        args = ()
        if scope:
            sql += " WHERE scope=?"
            args = (scope,)
        result.append(env.db._db.execute(sql, args).fetchone()[0])
    return tuple(result)


@pytest.mark.parametrize("mode", ["next", "focus", "new", "renewed", "current"])
def test_expire_only_previous_scope(env, mode):
    """TEST-414 / SC-414 同一身份另一个会话仍可沿用，旧任务不能交付。"""
    from knowledge.utils import sse_util, task_utils

    first = begin(env, stream=True)
    task, sid = first["task_id"], first["session_id"]
    old = task_utils.query_session(task)
    assert rows(env, old.scope) == (1, 3, 1)
    env.tick += 10
    other = begin(env, chain("D1").question)["session_id"]
    env.tick += 1790
    if mode == "focus":
        assert focus(env.client, sid).status_code == 404
    elif mode == "new":
        assert begin(env, "你好")["session_id"] not in (sid, other)
    elif mode == "renewed":
        assert send(env.client, "再查一下", other, version=2).json()["outcome"] == "no"
    elif mode == "current":
        assert not old.is_current()
        assert focus(env.client, other).status_code == 200
    else:
        assert send(env.client, "再查一下", sid, version=2).status_code == 404
    try:
        assert rows(env, old.scope) == (0, 0, 0)
        assert env.client.get("/stream/" + task).status_code == 404
        assert focus(env.client, other).json()["target"]["item"] == "D1"
        assert not old.is_current() and rows(env)[0] == 1
        assert not env.lab.controls.docs
    finally:
        sse_util.remove_sse_queue(task, sse_util.get_sse_queue(task))


def test_purge_failure_scoped_and_bounded(env, monkeypatch):
    """TEST-415 / SC-415 回收失败仍需隐藏旧值，占用容量，等待下一次处理。"""
    env.sessions.CAPACITY = 2
    first = begin(env)["session_id"]
    env.tick += 2
    active = begin(env, chain("D1").question)["session_id"]
    env.tick += 1798
    purge = env.db.purge
    seen = []

    def fail(key):
        seen.append(key)
        raise RuntimeError("not public")

    monkeypatch.setattr(env.db, "purge", fail)
    assert focus(env.client, first).status_code == 404
    assert focus(env.client, active).json()["target"]["item"] == "D1"
    r = send(env.client, "你好")
    assert r.status_code == 503 and "not public" not in r.text
    assert len(set(seen)) == 1 and rows(env) == (2, 6, 2)
    monkeypatch.setattr(env.db, "purge", purge)
    assert focus(env.client, active).status_code == 200
    assert rows(env) == (1, 3, 1)
    assert begin(env, "你好")["session_id"] not in (active, first)


def test_busy_session_lock_does_not_block_directory(env):
    """TEST-415 / SC-415 持有旧授权锁时，不得反向等待，释放后精确回收。"""
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event

    sid = begin(env)["session_id"]
    session = env.sessions._rows[sid][0]
    entered, release = Event(), Event()

    def hold():
        with session.lock:
            entered.set()
            assert release.wait(5)

    with ThreadPoolExecutor(2) as pool:
        job = pool.submit(hold)
        try:
            assert entered.wait(2)
            env.tick += 1800
            created = pool.submit(env.sessions.resolve, "b", None).result(timeout=2)
            assert created.is_current() and rows(env) == (1, 3, 1)
            assert not session.is_current()
        finally:
            release.set()
        job.result(timeout=2)
    assert focus(env.client, sid).status_code == 404 and rows(env) == (0, 0, 0)


def test_purge_in_flight_does_not_reuse_or_block(env, monkeypatch):
    """TEST-415 / SC-415 同号在回收结束前拒绝，处理过程中不阻塞无关会话。"""
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    from fastapi import HTTPException

    sid = begin(env)["session_id"]
    old = env.sessions._rows[sid][0]
    env.tick += 1
    live = env.sessions.resolve("b", None)
    env.tick += 1799
    entered, release = Event(), Event()
    purge = env.db.purge

    def hold(key):
        entered.set()
        if not release.wait(5):
            raise RuntimeError
        purge(key)

    monkeypatch.setattr(env.db, "purge", hold)
    monkeypatch.setattr(access.secrets, "token_hex", lambda _: sid)
    with ThreadPoolExecutor(3) as pool:
        job = pool.submit(env.sessions.resolve, "b", live.sid)
        try:
            assert entered.wait(2)
            assert pool.submit(env.sessions.resolve, "b", live.sid).result(timeout=2) is live
            with pytest.raises(HTTPException) as blocked:
                pool.submit(env.sessions.resolve, old.actor, None).result(timeout=2)
            assert blocked.value.status_code == 503 and not old.is_current()
        finally:
            release.set()
        assert job.result(timeout=2) is live
    assert rows(env) == (0, 0, 0)
    fresh = env.sessions.resolve(old.actor, None)
    assert fresh.sid == old.sid and fresh.is_current() and not old.is_current()
    assert focus(env.client, sid).json()["target"] is None


def test_batch_limit_and_retry_order(env, monkeypatch):
    """TEST-415 / SC-415 回收分批，持续失败的旧项不能挡住尚未尝试的会话。"""
    directory = env.sessions
    stale = [directory.resolve("a", None) for _ in range(71)]
    attempts = []
    purge = env.db.purge
    stubborn = {s.scope for s in stale[:32]}

    def retry(key):
        attempts.append(key)
        if key in stubborn:
            raise OSError
        purge(key)

    monkeypatch.setattr(env.db, "purge", retry)
    env.tick += 1800
    keep = directory.resolve("a", None)
    assert len(attempts) == 32 and len(directory) == 1
    for _ in range(2):
        directory.resolve("a", keep.sid)
    assert set(attempts) == {s.scope for s in stale}
    assert len(attempts) <= 96
    assert len(directory._retired) == 32
    stubborn.clear()
    directory.resolve("a", keep.sid)
    assert not directory._retired and keep.is_current()


def test_close_to_expiry_request_never_reopens(env):
    """TEST-414 / SC-414 内部授权检查只撤销身份，下一次对外解析才尝试存储清理。"""
    sid = begin(env)["session_id"]
    old = env.sessions._rows[sid][0]
    env.tick += 1800
    assert not old.is_current() and rows(env) == (1, 3, 1)
    env.tick -= 1800
    assert not old.is_current()
    assert focus(env.client, sid).status_code == 404
    assert rows(env) == (0, 0, 0)
