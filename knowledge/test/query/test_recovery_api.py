"""回环应用。显式设置 RECOVERY_SQLITE_TEST=1 后同一组用例委托真实检查点插件。"""
from contextlib import closing
import json
import os
import re

from fastapi.testclient import TestClient
import pytest

from knowledge.api import query_access
from knowledge.processor.query_process.recovery import checkpoint
from knowledge.test.query.recovery_preview import create_preview

ORIGIN = "http://127.0.0.1:18766"
BASE = "/query/runs"


def client(app):
    return TestClient(app, base_url=ORIGIN, headers={"Origin": ORIGIN})


@pytest.fixture
def api(isolated, monkeypatch):
    seen = []
    real = checkpoint.advance if os.getenv("RECOVERY_SQLITE_TEST") == "1" else None

    def advance(path, lease, *, clock, resume=False, pause=False):
        seen.append((lease.run_id, resume, pause))
        if real:
            return real(path, lease, clock=clock, resume=resume, pause=pause)
        return not pause

    monkeypatch.setattr(checkpoint, "advance", advance)
    app = create_preview(monkeypatch, ORIGIN)
    app.state.advances = seen
    with client(app) as c:
        yield c


def _post(c, path, data):
    response = c.post(path, json=data)
    assert response.status_code == 200
    assert "no-store" in response.headers["cache-control"]
    assert "PRIVATE" not in response.text
    snapshot = response.json()
    assert set(snapshot) == {"run_id", "status", "revision", "answer"}
    assert re.fullmatch("r_[0-9a-f]{32}", snapshot["run_id"])
    return snapshot


def start(c, sample="d1", pause=True):
    return _post(c, BASE, {"sample": sample, "pause": pause})


def read(c, path):
    response = c.get(path + "/events")
    assert response.status_code == 200
    assert "no-store" in response.headers["cache-control"]
    assert response.headers["content-type"].startswith("text/event-stream")
    assert response.text.startswith("event: snapshot\ndata: ")
    assert response.text.endswith("\n\n") and response.text.count("\n") == 3
    return json.loads(response.text.split("data: ", 1)[1])


@pytest.mark.parametrize(("sample", "expected"), [("a1", "USB"), ("d1", "不可行"), ("d2", "条件下可行")])
def test_recovery_stream_reconnect(api, sample, expected):
    """TEST-120 / SC-120 暂停、刷新、恢复、重新连接不重发检索或重复副作用。"""
    paused = start(api, sample)
    assert paused["status"] == "paused" and paused["answer"] == ""
    path = BASE + "/" + paused["run_id"]
    state = api.app.state
    calls = state.lab.calls["embedding"]
    assert calls == (1 if sample == "a1" else 4)
    assert read(api, path) == read(api, path) == paused
    assert len(state.advances) == 1
    done = _post(api, path + "/resume", {})
    assert done["status"] == "completed" and done["revision"] > paused["revision"]
    assert expected in done["answer"] and "原片" in done["answer"]
    assert read(api, path) == read(api, path) == done
    assert _post(api, path + "/resume", {}) == _post(api, path + "/cancel", {}) == done
    assert len(state.advances) == 2 and state.lab.calls["embedding"] == calls
    assert not state.lab.calls["forbidden_storage"]


def test_recovery_stream_cancel(api):
    """TEST-120 / SC-120 重复取消、取消后接续和重连均不能发布。"""
    run = start(api)
    path = BASE + "/" + run["run_id"]
    cancelled = _post(api, path + "/cancel", {})
    assert cancelled["status"] == "cancelled" and not cancelled["answer"]
    assert _post(api, path + "/cancel", {}) == _post(api, path + "/resume", {}) == cancelled
    assert read(api, path) == cancelled and len(api.app.state.advances) == 1


def test_recovery_stream_scope(api):
    """TEST-120 / SC-120 仅持有 run_id 不能跨主体或代次访问。"""
    run = start(api)
    path = BASE + "/" + run["run_id"]

    def denied(c, code):
        assert c.get(path + "/events").status_code == code
        for action in ("resume", "cancel"):
            assert c.post(path + "/" + action, json={}).status_code == code

    with closing(client(api.app)) as other:
        denied(other, 401)
        assert start(other, "a1", False)["status"] == "completed"
        denied(other, 404)
    assert read(api, path) == run
    for doc in query_access._controls().docs.values():
        doc["generation"] += 1
    denied(api, 404)


@pytest.mark.parametrize("body", [
    {"pause": True, "sample": "other"}, {"pause": "false", "sample": "a1"},
    {"pause": 1, "sample": "a1"}, {"sample": "d1"}, {"pause": True},
    {"pause": False, "sample": "d2", "scope": "ANOTHER"},
    {"pause": False, "sample": "d2", "query": "PRIVATE"},
])
def test_recovery_stream_allowlist(api, body):
    """TEST-120 / SC-120 只允许服务器端的合成样例，不接受自由文本和身份覆盖。"""
    result = api.post(BASE, json=body)
    assert result.status_code == 422 and result.json() == {"detail": "invalid_request"}
    assert not api.app.state.advances and not api.app.state.lab.calls["embedding"]


def test_recovery_page_http(api):
    """TEST-121 / SC-121 只挂载独立页面与预定任务接口，禁用文档、原查询和任意文件。"""
    page = api.get("/front/chat.html")
    assert page.status_code == 200 and "核验任务恢复" in page.text
    assert "no-store" in page.headers["cache-control"]
    assert "frame-ancestors 'none'" in page.headers["content-security-policy"]
    assert "connect-src 'self'" in page.headers["content-security-policy"]
    for url in ("/front/recovery_preview.py", "/docs", "/openapi.json", "/stream/missing"):
        assert api.get(url).status_code == 404
    assert api.post("/query", json={"query": "PRIVATE"}).status_code == 404


def test_recovery_page_lifetime(isolated, monkeypatch):
    """TEST-121 / SC-121 服务退出后测试库及身份映射不可继续使用。"""
    app = create_preview(monkeypatch, ORIGIN)
    with client(app) as c:
        path = app.state.manager.store.path
        assert path.is_file()
    assert not path.parent.exists()


@pytest.mark.parametrize("origin", ["https://127.0.0.1:18766", "http://localhost:18766",
                                    "http://0.0.0.0:18766", "http://127.0.0.1:65536"])
def test_recovery_page_origin(isolated, monkeypatch, origin):
    """TEST-121 / SC-121 只可在有效回环预览的端口启动。"""
    with pytest.raises(ValueError, match="invalid_preview_origin"):
        create_preview(monkeypatch, origin)


def test_recovery_page_fault(api):
    """TEST-121 / SC-121 真实故障路径不带错误正文，失败后能重新发起独立样例。"""
    failed = start(api, "fault")
    assert failed["status"] == "failed" and not failed["answer"]
    assert read(api, BASE + "/" + failed["run_id"]) == failed
    assert not api.app.state.advances
    successful = start(api, "a1", False)
    assert successful["run_id"] != failed["run_id"]
    assert successful["status"] == "completed" and "USB" in successful["answer"]


def test_recovery_stream_origin(api):
    """TEST-120 / SC-120 跨站、错误主机和带额外状态的操作不生效。"""
    run = start(api)
    path = BASE + "/" + run["run_id"]
    foreign = {"Origin": "https://example.invalid"}
    assert api.get(path + "/events", headers=foreign).status_code == 403
    assert api.get(path + "/events", headers={"host": "example.invalid"}).status_code == 400
    for action in ("/resume", "/cancel"):
        assert api.post(path + action, json={}, headers=foreign).status_code == 403
        result = api.post(path + action, json={"checkpoint_id": "PRIVATE"})
        assert result.status_code == 422 and "PRIVATE" not in result.text
    assert read(api, path) == run


def test_recovery_stream_expired(api):
    """TEST-120 / SC-120 任务到期后旧身份亦不能读、恢复或取消。"""
    store = api.app.state.manager.store
    store.clock = lambda: 100
    path = BASE + "/" + start(api)["run_id"]
    store.clock = lambda: 100 + store.ttl
    for result in (api.get(path + "/events"), api.post(path + "/cancel", json={}),
                   api.post(path + "/resume", json={})):
        assert result.status_code == 404 and "原片" not in result.text


def test_recovery_stream_race(api, monkeypatch):
    """TEST-120 / SC-120 恢复尚未结束时允许重读、拒绝并行恢复，取消先赢。"""
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event

    path = BASE + "/" + start(api)["run_id"]
    entered, release = Event(), Event()

    def delayed(*args, **kwargs):
        entered.set()
        assert release.wait(10)
        return True

    monkeypatch.setattr(checkpoint, "advance", delayed)
    with ThreadPoolExecutor(1) as executor:
        future = executor.submit(api.post, path + "/resume", json={})
        try:
            assert entered.wait(5)
            active = read(api, path)
            assert active["status"] == "running" and not active["answer"]
            assert api.post(path + "/resume", json={}).status_code == 409
            cancelled = _post(api, path + "/cancel", {})
        finally:
            release.set()
        late = future.result(timeout=10)
    assert late.status_code == 409 and "原片" not in late.text
    assert read(api, path) == cancelled and cancelled["status"] == "cancelled"


@pytest.mark.parametrize("action", ["start", "resume", "cancel", "snapshot"])
def test_recovery_stream_unavailable(api, monkeypatch, action):
    """TEST-120 / SC-120 即使依赖直接抛出异常也不允许写出底层路径和错误详情。"""
    path = BASE + "/" + start(api)["run_id"]

    def fail(*args, **kwargs):
        raise RuntimeError("SYNTHETIC_PRIVATE_PATH")

    monkeypatch.setattr(api.app.state.manager, action, fail)
    with closing(TestClient(api.app, base_url=ORIGIN, headers={"Origin": ORIGIN},
                            raise_server_exceptions=False, cookies=api.cookies)) as c:
        if action == "snapshot":
            result = c.get(path + "/events")
        elif action == "start":
            result = c.post(BASE, json={"sample": "d1", "pause": False})
        else:
            result = c.post(path + "/" + action, json={})
    assert result.status_code == 503
    assert result.json() == {"detail": "run_unavailable"}
    assert "no-store" in result.headers["cache-control"]


@pytest.mark.parametrize("code", [404, 503])
def test_recovery_stream_http_details(api, monkeypatch, code):
    """TEST-120 / SC-120 依赖抛出的 HTTPException 也不得透传私有错误正文与响应头。"""
    from fastapi import HTTPException

    path = BASE + "/" + start(api)["run_id"]

    def fail(*args):
        raise HTTPException(code, "PRIVATE_DEPENDENCY", headers={"x-diagnostic": "PRIVATE"})

    monkeypatch.setattr(api.app.state.manager, "snapshot", fail)
    result = api.get(path + "/events")
    assert result.status_code == code
    assert "PRIVATE" not in result.text and "x-diagnostic" not in result.headers


def test_recovery_stream_revoked_after_read(api, monkeypatch):
    """TEST-120 / SC-120 查询快照成功后，交付前撤销旧代次也不能读取。"""
    path = BASE + "/" + start(api, pause=False)["run_id"]
    manager = api.app.state.manager
    snapshot = manager.snapshot

    def revoked(access, run_id):
        result = snapshot(access, run_id)
        query_access._controls().docs[access.session.sid]["generation"] += 1
        return result

    monkeypatch.setattr(manager, "snapshot", revoked)
    response = api.get(path + "/events")
    assert response.status_code == 404 and "原片" not in response.text


@pytest.mark.parametrize("operation,sample,expected", [
    ("pause", "d1", "paused"), ("finish", "d2", "completed"), ("finish", "fault", "failed"),
])
def test_recovery_stream_lost_ack(api, monkeypatch, operation, sample, expected):
    """TEST-120 / SC-120 提交已完成但确认丢失，原服务仍能返回可重连的运行号。"""
    import sqlite3

    store = api.app.state.manager.store
    method = getattr(store, operation)
    ids = []

    def lost(*args, **kwargs):
        result = method(*args, **kwargs)
        ids.append(result.run_id)
        raise sqlite3.OperationalError("lost confirmation")

    monkeypatch.setattr(store, operation, lost)
    reply = start(api, sample, operation == "pause")
    assert ids == [reply["run_id"]]
    assert reply["status"] == expected
    assert read(api, BASE + "/" + ids[0]) == reply
    if expected == "completed":
        from contextlib import closing
        with closing(sqlite3.connect(store.path)) as db:
            assert db.execute("SELECT effect FROM runs").fetchone() == ("applied",)


@pytest.mark.parametrize("delivered", [False, True])
def test_recovery_page_running_takeover(api, monkeypatch, delivered):
    """TEST-134 / SC-134 恢复者在交付前或交付后断开，过期才允许新执行者接续一次。"""
    import sqlite3

    state = api.app.state
    store, memory = state.manager.store, state.manager.memory
    now, effects = [100], []
    store.clock = lambda: now[0]
    write = memory.write

    def watch(*args, **kwargs):
        receipt = write(*args, **kwargs)
        effects.append(receipt.status)
        return receipt

    monkeypatch.setattr(memory, "write", watch)
    rid = start(api, "d2")["run_id"]
    path = BASE + "/" + rid
    doc, = query_access._controls().docs.values()
    session = query_access.session_for(doc["actor"], doc["_id"])
    # 同一任务的上次接管在完成条件更新前中断，保留真实租约。
    stale = store.acquire(session.scope, rid, resume=True)
    if delivered:
        assert checkpoint.advance(store.path, stale, clock=store.clock, resume=True)
    active = read(api, path)
    assert active["status"] == "running" and not active["answer"] and not effects
    before = state.advances.copy()
    now[0] += store.lease_seconds - 1
    clash = api.post(path + "/resume", json={})
    assert clash.status_code == 409 and clash.json() == {"detail": "run_conflict"}
    assert read(api, path) == active and state.advances == before and not effects
    now[0] += 1
    done = _post(api, path + "/resume", {})
    assert done["status"] == "completed" and "条件下可行" in done["answer"]
    assert read(api, path) == _post(api, path + "/resume", {}) == done
    assert state.advances == before + [(rid, True, False)] and effects == ["written"]
    assert state.lab.calls["embedding"] == 4
    with closing(sqlite3.connect(store.path)) as db:
        assert db.execute("SELECT epoch,effect FROM runs").fetchall() == [(stale.epoch + 1, "applied")]
        if os.getenv("RECOVERY_SQLITE_TEST") == "1":
            assert db.execute("SELECT COUNT(*) FROM checkpoints").fetchone() == (4,)
            assert db.execute("SELECT COUNT(*) FROM writes").fetchone() == (7,)
