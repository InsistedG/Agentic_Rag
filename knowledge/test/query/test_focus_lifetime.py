"""通过进程内 ASGI 读取多轮设备焦点，时钟与存储都在本测试中隔离。"""
from contextlib import contextmanager

import pytest

from knowledge.api.query_access import Session
from knowledge.test.query.test_memory_preview import (
    ORIGIN, PENDING, VERSION, _dock_headers, ask, client, create_preview,
)
from knowledge.test.query.test_pending_delivery import COMPARE, MODE

TTL = "X-Device-TTL-Ms"


@pytest.fixture
def host(isolated, monkeypatch):
    app = create_preview(monkeypatch, ORIGIN)
    now = [1000.75]
    monkeypatch.setattr(app.state.memory, "clock", lambda: now[0])
    with client(app) as c:
        yield c, app.state.memory, now


@pytest.mark.parametrize("query,kind,seconds", [
    (PENDING, "pending", 300), (COMPARE, "pending_compare", 300), (MODE, "pending_mode", 300),
    ("A1 的接口", "single", 3600), (PENDING.replace("扩展坞", "D2"), "setup", 3600),
])
def test_focus_lifetime_remaining(host, query, kind, seconds):
    """TEST-191 / SC-191 各种目标按实际到期点向下取整，时钟回拨最多显示原期限。"""
    c, _, now = host
    sid = ask(c, query)["session_id"]
    path = f"/history/{sid}/focus"
    first = c.get(path)
    assert first.json()["target"]["kind"] == kind and set(first.json()) == {"generation", "target"}
    assert first.headers.get_list(TTL) == [str(seconds * 1000 - 750)]
    assert "no-store" in first.headers["cache-control"]
    end = 1000 + seconds
    for instant, expected in ((900, seconds * 1000), (end - .015625, 15), (end - .0005, 0)):
        now[0] = instant
        fresh = c.get(path)
        assert fresh.json() == first.json() and fresh.headers[VERSION] == first.headers[VERSION]
        assert fresh.headers.get_list(TTL) == [str(expected)]
    now[0] = end
    expired = c.get(path)
    assert expired.json() == {"generation": 1, "target": None} and TTL not in expired.headers
    assert int(expired.headers[VERSION]) == int(first.headers[VERSION]) + 1
    now[0] = 1000
    assert c.get(path).headers[VERSION] == expired.headers[VERSION]
    assert c.get(path).json() == expired.json()


def test_focus_lifetime_transition(host):
    """TEST-191 / SC-191 刷新与试探不续期，成功保存才切换完整配置的期限。"""
    c, manager, now = host
    manager.ttl, manager.pending_ttl = 60, 12
    sid = ask(c, MODE)["session_id"]
    path = f"/history/{sid}/focus"
    first = c.get(path)
    now[0] = 1011.75
    assert ask(c, "75Hz？", sid)["outcome"] == "clarify"
    probe = c.get(path)
    assert probe.headers[VERSION] == first.headers[VERSION] and probe.headers.get(TTL) == "250"
    assert ask(c, "75Hz", sid)["outcome"] == "yes"
    fresh = c.get(path)
    assert fresh.headers[VERSION] != first.headers[VERSION] and fresh.headers[TTL] == "59250"
    now[0] += 1
    assert ask(c, "再查一下", sid)["outcome"] == "yes"
    assert c.get(path).headers[TTL] == "58250"
    assert ask(c, "忘记设备", sid)["outcome"] == "forgotten"
    assert TTL not in c.get(path).headers


def test_focus_lifetime_boundary(host, monkeypatch):
    """TEST-191 / SC-191 首次读取中跨越到期点，在同一会话锁内复读一次，以存储的新版本为准。"""
    c, manager, now = host
    sid = ask(c, PENDING)["session_id"]
    path = f"/history/{sid}/focus"
    first = c.get(path)
    depths, depth = [], 0
    guard, read = Session.guard, manager.read

    @contextmanager
    def guarded(session):
        nonlocal depth
        with guard(session):
            depth += 1
            try:
                yield
            finally:
                depth -= 1

    def cross(*args, **kwargs):
        depths.append(depth)
        result = read(*args, **kwargs)
        now[0] = 1300
        return result

    with monkeypatch.context() as patch:
        patch.setattr(Session, "guard", guarded)
        patch.setattr(manager, "read", cross)
        current = c.get(path)
    assert depths == [1, 1]
    assert current.json() == {"generation": 1, "target": None} and TTL not in current.headers
    assert int(current.headers[VERSION]) == int(first.headers[VERSION]) + 1
    assert current.headers[VERSION] == c.get(path).headers[VERSION]


def test_focus_lifetime_clock_reversal(host, monkeypatch):
    """TEST-191 / SC-191 已观察到期却在重读前回拨，拒绝旧快照，不循环读取或虚构新版本。"""
    c, manager, now = host
    sid = ask(c, PENDING)["session_id"]
    clock = iter((1000, 1300, 1000))
    monkeypatch.setattr(manager, "clock", lambda: next(clock))
    response = c.get(f"/history/{sid}/focus")
    assert response.status_code == 503 and response.json() == {"detail": "memory_unavailable"}
    assert TTL not in response.headers and VERSION not in response.headers


@pytest.mark.parametrize("bad", [None, float("nan"), float("inf"), True])
def test_focus_lifetime_bad_clock(host, monkeypatch, bad):
    """TEST-191 / SC-191 取到快照后时钟不可用，禁止返回误导性的目标、版本或剩余期限。"""
    c, manager, now = host
    sid = ask(c, MODE)["session_id"]
    read = manager.read

    def broken(*args, **kwargs):
        view = read(*args, **kwargs)
        now[0] = bad
        return view

    monkeypatch.setattr(manager, "read", broken)
    response = c.get(f"/history/{sid}/focus")
    assert response.status_code == 503 and response.json() == {"detail": "memory_unavailable"}
    assert TTL not in response.headers and VERSION not in response.headers


def test_focus_lifetime_scope(host):
    """TEST-191 / SC-191 缩短总期限时待补也受限。伪造 TTL 不越过身份、版本与代次校验。"""
    c, manager, now = host
    manager.ttl = 5
    sid = ask(c, PENDING)["session_id"]
    path = f"/history/{sid}"
    first = c.get(path + "/focus")
    assert first.headers.get(TTL) == "4250"
    with client(c.app) as other:
        assert ask(other, "你好")["outcome"] == "direct"
        foreign = other.get(path + "/focus")
        assert foreign.status_code == 404 and TTL not in foreign.headers and VERSION not in foreign.headers
        now[0] = 1005
        stale = {**_dock_headers(first), TTL: "3600000"}
        body = {"session_id": sid, "query": "D2", "is_stream": True}
        rejected = c.post("/query", headers=stale, json=body)
        assert rejected.status_code == 409 and rejected.json() == {"detail": "device_conflict"}
        assert c.delete(path, headers={**stale, "Idempotency-Key": "old"}).status_code == 409
        fresh = c.get(path + "/focus")
        assert fresh.json() == {"generation": 1, "target": None} and TTL not in fresh.headers
        headers = {**_dock_headers(fresh), "Idempotency-Key": "current"}
        assert c.delete(path, headers=headers).json()["generation"] == 2
        assert c.post("/query", headers=stale, json=body).json() == {"detail": "generation_conflict"}
