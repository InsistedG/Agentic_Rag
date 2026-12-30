"""单轮工作台的会话必须限于应用和有效期。"""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest.mock import Mock

from fastapi import HTTPException
import pytest

from knowledge.api import app as entry, query_access as access, query_router
from knowledge.test.query.test_query_delivery import browser, submit, events
from knowledge.test.query.test_query_runner_scope import Runner
from knowledge.test.query.test_workbench_app import resources
from knowledge.utils import task_utils


@pytest.fixture
def hosts(controls, resources, monkeypatch):
    service, catalog, _ = resources
    runner = Runner("合成")
    monkeypatch.setattr(service, "stream", runner.stream)
    apps = [entry.create_agent_app(service=service, public_catalog=catalog) for _ in range(2)]
    return *apps, runner


@pytest.mark.parametrize("stream", [False, True])
def test_workbench_sessions_local(hosts, controls, monkeypatch, stream):
    """TEST-228 / SC-228 从签发到取流重检均不查历史控制库。"""
    app, _, runner = hosts
    forbidden = Mock(side_effect=RuntimeError("unexpected_storage"))
    monkeypatch.setattr(access, "_controls", forbidden)
    with browser(app) as client:
        sid = None
        for _ in range(2):
            res = submit(client, sid, stream=stream)
            assert res.status_code == 200
            row = res.json()
            assert not sid or row["session_id"] == sid
            sid = row["session_id"]
            if stream:
                event, row = events(client.get("/stream/" + row["task_id"]))[-1]
                assert event == "final"
            assert row["answer"] == runner.answer
        assert list(client.cookies) == ["kb_workbench"]
    forbidden.assert_not_called()
    assert not controls.docs


def test_workbench_sessions_shared_browser(hosts, controls):
    """TEST-228 / SC-228 同浏览器持有两个 Cookie，不能把原站会话带入工作台或反向认领。"""
    app, other, runner = hosts
    old = query_router.create_query_app(query_runner=runner)
    with browser(app) as a, browser(other) as b, browser(old) as original:
        existing = submit(original, stream=False).json()["session_id"]
        a.cookies.update(original.cookies)
        fresh = submit(a, stream=False).json()["session_id"]
        assert set(a.cookies) == {access.COOKIE, "kb_workbench"}
        assert a.cookies[access.COOKIE] == original.cookies[access.COOKIE]
        b.cookies.update(a.cookies)
        original.cookies.update(a.cookies)
        assert submit(a, existing, False).status_code == 404
        assert submit(original, fresh, False).status_code == 404
        assert submit(b, fresh, False).status_code == 404
        assert submit(original, existing, False).status_code == 200
        assert submit(a, fresh, False).status_code == 200
        assert len(controls.docs) == 1


def test_workbench_sessions_owner(hosts):
    """TEST-228 / SC-228 不同主体不能凭号认领同实例，失败也不能带走 SSE。"""
    app, other, _ = hosts
    with browser(app) as a, browser(app) as b, browser(other) as c:
        row = submit(a).json()
        path = "/stream/" + row["task_id"]
        c.cookies.update(a.cookies)
        assert submit(c, row["session_id"], False).status_code == 404
        assert submit(b, row["session_id"], False).status_code == 401
        assert submit(b, stream=False).status_code == 200
        assert submit(b, row["session_id"], False).status_code == 404
        assert b.get(path).status_code == c.get(path).status_code == 404
        assert a.get(path).status_code == 200


def test_workbench_sessions_expiry(hosts, monkeypatch):
    """TEST-228 / SC-228 到期前可续期，复核不会续期，过期流和旧授权均拒绝，允许新建。"""
    app, _, runner = hosts
    now = 100.0
    monkeypatch.setattr(access, "monotonic", lambda: now, raising=False)
    with browser(app) as a:
        sid = submit(a, stream=False).json()["session_id"]
        now += 1799
        row = submit(a, sid).json()
        held = task_utils.query_session(row["task_id"])
        now += 1799
        with held.guard():
            pass
        now += 1
        assert a.get("/stream/" + row["task_id"]).status_code == 404
        with pytest.raises(HTTPException) as exp:
            with held.guard():
                pytest.fail("已失效的会话")
        assert exp.value.status_code == 404
        assert submit(a, sid, False).status_code == 404
        assert submit(a, stream=False).json()["session_id"] != sid
        assert len(runner.calls) == 3


def test_workbench_sessions_capacity(hosts, monkeypatch):
    """TEST-228 / SC-228 并发争抢最后席位只发一次，满额拒绝新建，旧号可用，到期释放。"""
    app, other, _ = hosts
    assert hasattr(app.state, "workbench_sessions"), "工作台尚未配置独立会话表"
    pool = app.state.workbench_sessions
    now = 0.0
    monkeypatch.setattr(access, "monotonic", lambda: now)
    with browser(app) as a:
        sid = submit(a, stream=False).json()["session_id"]
        for _ in range(1022):
            pool.resolve("synthetic", None)
        start = Barrier(8)
        def create(i):
            start.wait(timeout=5)
            try:
                return pool.resolve(f"test-{i}", None).generation
            except HTTPException as exc:
                return exc.status_code
        with ThreadPoolExecutor(max_workers=8) as executor:
            assert sorted(executor.map(create, range(8))) == [1] + [503]*7
        assert submit(a, stream=False).status_code == 503
        assert submit(a, sid, False).status_code == 200
        with browser(other) as b:
            assert submit(b, stream=False).status_code == 200
        now += 1800
        assert submit(a, stream=False).status_code == 200
        assert submit(a, sid, False).status_code == 404
        assert len(pool) == 1


def test_workbench_sessions_preview_cookie(isolated, monkeypatch):
    """TEST-228 / SC-228 模拟宿主专名不能改全局 Cookie。"""
    from knowledge.test.query import workbench_preview
    original = access.COOKIE
    workbench_preview.create_preview(monkeypatch, "http://127.0.0.1:18767")
    assert access.COOKIE == original


@pytest.mark.parametrize("prefix", ["/stream/", "/status/"])
def test_workbench_sessions_foreign_cookie(hosts, prefix):
    """TEST-228 / SC-228 只有异站 Cookie 时任务一律不可见，不能依有效性推断任务存在。"""
    app, _, _ = hosts
    with browser(app) as a, browser(entry.app) as old:
        tid = submit(a).json()["task_id"]
        for task in (tid, "q_" + "0"*32):
            assert old.get(prefix + task).status_code == 401
        old.cookies.update(a.cookies)
        for task in (tid, "q_" + "0"*32):
            res = old.get(prefix + task)
            assert res.status_code == 404 and res.json() == {"detail": "not_found"}
            assert "set-cookie" not in res.headers
        assert a.get("/stream/" + tid).status_code == 200


def test_workbench_sessions_rejected_submit(hosts, monkeypatch):
    """TEST-228 / SC-228 在途任务阻止提交时不得续期。"""
    app, _, runner = hosts
    now = 0.0
    monkeypatch.setattr(access, "monotonic", lambda: now)
    with browser(app) as client:
        sid = submit(client, stream=False).json()["session_id"]
        held = task_utils.query_session(runner.calls[-1]["task_id"])
        task = task_utils.register_query(held, owner=app.state.query_owner)
        try:
            now = 1799
            assert submit(client, sid, False).status_code == 409
            now = 1800
            assert not held.is_current()
        finally:
            task_utils.discard_pending_query(task, None)
