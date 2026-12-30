"""SC-170 多轮预览的待补交付边界。只用进程内 ASGI、合成目录及内存存储。"""
from concurrent.futures import ThreadPoolExecutor
import json
from threading import Event

import pytest

from knowledge.test.query.memory_preview import create_preview
from knowledge.test.query.test_memory_dialog import chat
from knowledge.test.query.test_memory_preview import (
    ORIGIN, VERSION, _dock_clients, _dock_headers, _dock_query, ask, client,
)


COMPARE = "A1 和 B 系列有哪些接口？"
MODE = "H1 通过 D2 同时连接 S1 和 S2，1080p 可行吗？"
PAIR = dict(kind="pending_compare", item="A1", options=["B1", "B2"],
            host="", left="", right="", mode="")
PART = dict(kind="pending_mode", item="D2", host="H1", left="S1", right="S2", mode="1080p")
SETUP = dict(PART, kind="setup", mode="1080p 75Hz")
CASES = [(COMPARE, PAIR, "B2"), (MODE, PART, "75Hz")]


def _start(c, question, target, stream):
    first = ask(c, question, stream=stream)
    assert first["outcome"] == "clarify" and "原片" not in first["answer"]
    sid = first["session_id"]
    path = f"/history/{sid}/focus"
    focus = c.get(path)
    assert focus.status_code == 200 and "no-store" in focus.headers["cache-control"]
    assert focus.json() == {"generation": 1, "target": target}
    return sid, path, focus


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("question, target, answer, outcome, next_target, count", [
    (*CASES[0], "facts", None, 2),
    (*CASES[1], "yes", SETUP, 4),
    (MODE.replace("1080p", "75Hz"), dict(PART, mode="75Hz"), "1080p", "yes", SETUP, 4),
    (MODE, PART, "120Hz", "unknown", None, 4),
])
def test_pending_delivery_confirm(isolated, monkeypatch, stream, question, target, answer,
                                  outcome, next_target, count):
    """TEST-170 / SC-170 试探和刷新不改版本，明确回复才取证，按结果消费待补。"""
    app = create_preview(monkeypatch, ORIGIN)
    with client(app) as c:
        sid, path, focus = _start(c, question, target, stream)
        probe = _dock_query(c, sid, focus, answer.replace("Hz", " Hz") + "？", stream)
        assert probe["outcome"] == "clarify" and "原片" not in probe["answer"]
        assert c.get("/front/chat.html").status_code == 200
        current = c.get(path)
        assert current.json() == focus.json() and _dock_headers(current) == _dock_headers(focus)
        assert not _dock_clients(app)
        out = _dock_query(c, sid, current, answer, not stream)
        assert out["outcome"] == outcome
        assert app.state.lab.calls["embedding"] == count
        fresh = c.get(path)
        assert fresh.json() == {"generation": 1, "target": next_target}
        assert fresh.headers[VERSION] != focus.headers[VERSION]
        if outcome == "facts":
            assert "A1" in out["answer"] and "B2" in out["answer"]
            assert out["answer"].count("原片") == 2
        elif outcome == "yes":
            assert "1080p 75Hz" in out["answer"] and out["answer"].count("原片") == 4
        else:
            assert "120Hz" in out["answer"] and "75Hz" not in out["answer"]
            assert "原片" not in out["answer"]
        if next_target is None:
            calls = _dock_clients(app)
            assert _dock_query(c, sid, fresh, "再查一下", stream)["outcome"] == "clarify"
            assert _dock_clients(app) == calls


@pytest.mark.parametrize("question, target, answer", CASES)
def test_pending_delivery_opt_in(chat, question, target, answer):
    """TEST-170 / SC-170 未启用本机承接的普通宿主，不保存也不消费新的待补类型。"""
    for text in (question, answer):
        reply = chat.ask(text)
        assert reply.outcome.code == "clarify" and not reply.inherited
        assert chat.view().target is None and not chat.lab.calls


def _post(c, sid, focus, text, stream):
    return c.post("/query", headers=_dock_headers(focus),
                  json={"session_id": sid, "query": text, "is_stream": stream})


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("question, target, answer", CASES)
def test_pending_delivery_isolation(isolated, monkeypatch, stream, question, target, answer):
    """TEST-170 / SC-170 异主体即使知道会话及版本也不能读写，当前主体的新会话不能继承。"""
    app = create_preview(monkeypatch, ORIGIN)
    with client(app) as c, client(app) as other:
        sid, path, focus = _start(c, question, target, stream)
        assert ask(other, answer, stream=stream)["outcome"] == "clarify"
        assert other.get(path).status_code == 404
        assert _post(other, sid, focus, answer, stream).status_code == 404
        headers = {**_dock_headers(focus), "Idempotency-Key": "foreign"}
        assert other.delete(f"/history/{sid}", headers=headers).status_code == 404
        separate = ask(c, answer, stream=stream)
        assert separate["session_id"] != sid and separate["outcome"] == "clarify"
        assert _dock_headers(c.get(path)) == _dock_headers(focus)
        assert c.get(path).json() == focus.json() and not _dock_clients(app)
        assert _dock_query(c, sid, focus, "忘记设备", stream)["outcome"] == "forgotten"
        stale = _post(c, sid, focus, answer, stream)
        assert stale.status_code == 409 and stale.json() == {"detail": "device_conflict"}
        fresh = c.get(path)
        assert fresh.json()["target"] is None
        assert _dock_query(c, sid, fresh, answer, stream)["outcome"] == "clarify"
        assert not _dock_clients(app)


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("question, target, answer", CASES)
def test_pending_delivery_switch(isolated, monkeypatch, stream, question, target, answer):
    """TEST-170 / SC-170 切换待补类型后，旧版本和另一类型的值都不能取证。"""
    app = create_preview(monkeypatch, ORIGIN)
    with client(app) as c:
        sid, path, focus = _start(c, question, target, stream)
        other, expected, _ = CASES[1] if question == COMPARE else CASES[0]
        assert _dock_query(c, sid, focus, other, not stream)["outcome"] == "clarify"
        fresh = c.get(path)
        assert fresh.json()["target"] == expected and fresh.headers[VERSION] != focus.headers[VERSION]
        rejected = _post(c, sid, focus, answer, stream)
        assert rejected.status_code == 409 and rejected.json() == {"detail": "device_conflict"}
        assert _dock_query(c, sid, fresh, answer, stream)["outcome"] == "clarify"
        assert c.get(path).json()["target"] in (None, expected)
        assert not _dock_clients(app)


@pytest.mark.parametrize("question, target, answer", CASES)
@pytest.mark.parametrize("action", ["expire", "forget", "replace", "clear"])
def test_pending_delivery_delayed(isolated, monkeypatch, question, target, answer, action):
    """TEST-170 / SC-170 试探不续期。过期、撤销、切题、清空后不可交付已排队澄清。"""
    app = create_preview(monkeypatch, ORIGIN)
    now = 1000
    manager = app.state.memory
    monkeypatch.setattr(manager, "clock", lambda: now)
    with client(app) as c, client(app) as other:
        sid, path, focus = _start(c, question, target, False)
        now += manager.pending_ttl - 1
        sse = _dock_query(c, sid, focus, answer + "？", True, delayed=True)
        assert other.get(sse).status_code == 401
        assert ask(other, "你好")["session_id"] != sid
        assert other.get(sse).status_code == 404
        assert _dock_headers(c.get(path)) == _dock_headers(focus) and not _dock_clients(app)
        if action == "clear":
            headers = {**_dock_headers(focus), "Idempotency-Key": "reset"}
            response = c.delete(f"/history/{sid}", headers=headers)
            assert response.status_code == 200 and response.json()["generation"] == 2
            assert c.get(sse).status_code == 404
            assert c.get(path).json() == {"generation": 2, "target": None}
            for stream in (True, False):
                stale = _post(c, sid, focus, answer, stream)
                assert stale.status_code == 409 and stale.json() == {"detail": "generation_conflict"}
            assert _dock_query(c, sid, c.get(path), answer, False)["outcome"] == "clarify"
            assert _dock_clients(app) == {"history_reads": 1, "clear_summary": 1, "clear_fragments": 1}
            return
        if action == "expire":
            now += 1
        elif action == "forget":
            assert _dock_query(c, sid, focus, "忘记这套设备", False)["outcome"] == "forgotten"
        else:
            assert _dock_query(c, sid, focus, "B1 有哪些接口", False)["outcome"] == "facts"
        result = c.get(sse)
        assert result.status_code == 200 and result.text.count("event: final") == 1
        terminal = json.loads(result.text.split("event: final\ndata: ")[1])
        assert terminal["status"] == "failed" and not terminal["answer"]
        assert all(word not in result.text for word in ("原片", "B2", "D2", "75Hz", "1080p"))
        assert c.get(sse).status_code == 404
        fresh = c.get(path)
        assert fresh.headers[VERSION] != focus.headers[VERSION]
        if action == "replace":
            assert fresh.json()["target"]["item"] == "B1"
        else:
            assert fresh.json()["target"] is None and not _dock_clients(app)
            now = 1000
            assert c.get(path).json()["target"] is None
            assert _post(c, sid, focus, answer, True).status_code == 409
            assert _dock_query(c, sid, fresh, answer, False)["outcome"] == "clarify"
            assert not _dock_clients(app)


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("question, target, answer", CASES)
def test_pending_delivery_expiring_lookup(isolated, monkeypatch, stream, question, target, answer):
    """TEST-170 / SC-170 预检时有效，检索中刚好到期。拒绝旧答案，回拨时间不能复活待补。"""
    app = create_preview(monkeypatch, ORIGIN)
    manager, lab = app.state.memory, app.state.lab
    now = 1000
    monkeypatch.setattr(manager, "clock", lambda: now)
    with client(app) as c:
        sid, path, focus = _start(c, question, target, stream)
        now += manager.pending_ttl - 1
        original = lab.catalog

        def expire(name, channel):
            nonlocal now
            now = 1000 + manager.pending_ttl
            return original(name, channel)

        monkeypatch.setattr(lab, "catalog", expire)
        reply = ask(c, answer, sid, stream)
        assert lab.calls["embedding"] > 0
        assert reply["status"] == reply["outcome"] == "failed" and not reply["answer"]
        now = 1000
        fresh = c.get(path)
        assert fresh.json()["target"] is None and fresh.headers[VERSION] != focus.headers[VERSION]
        calls = _dock_clients(app)
        assert _dock_query(c, sid, fresh, answer, stream)["outcome"] == "clarify"
        assert _dock_clients(app) == calls


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("question, target, answer", CASES)
def test_pending_delivery_retrieve_again(isolated, monkeypatch, stream, question, target, answer):
    """TEST-170 / SC-170 旧答案与新问题指向同一设备时，补齐后仍按本轮资料重新检索。"""
    from knowledge.test.query.decision_samples import chain

    app = create_preview(monkeypatch, ORIGIN)
    with client(app) as c:
        original = "A1 和 B2 有哪些接口" if question == COMPARE else chain("D2").question
        first = ask(c, original, stream=stream)
        assert first["outcome"] in ("yes", "facts") and "原片" in first["answer"]
        sid = first["session_id"]
        path = f"/history/{sid}/focus"
        before = _dock_clients(app)
        pending = _dock_query(c, sid, c.get(path), question, not stream)
        assert pending["outcome"] == "clarify" and _dock_clients(app) == before
        focus = c.get(path)
        assert focus.json()["target"] == target
        monkeypatch.setattr(app.state.lab, "catalog", lambda name, channel: [])
        result = _dock_query(c, sid, focus, answer, stream)
        assert result["outcome"] == "unknown" and "原片" not in result["answer"]
        assert _dock_clients(app)["embedding"] == 2 * before["embedding"] > 0
        assert c.get(path).json()["target"] is None


@pytest.mark.parametrize("question, target, answer", CASES)
def test_pending_delivery_stale_result(isolated, monkeypatch, question, target, answer):
    """TEST-170 / SC-170 完整答案虽已取证，订阅前切题仍不能从旧流取得答案和引用。"""
    app = create_preview(monkeypatch, ORIGIN)
    with client(app) as c:
        sid, path, focus = _start(c, question, target, False)
        old = _dock_query(c, sid, focus, answer, True, delayed=True)
        assert app.state.lab.calls["embedding"] in (2, 4)
        other, expected, _ = CASES[1] if question == COMPARE else CASES[0]
        assert _dock_query(c, sid, c.get(path), other, False)["outcome"] == "clarify"
        result = c.get(old)
        assert result.status_code == 200 and result.text.count("event: final") == 1
        final = json.loads(result.text.split("event: final\ndata: ")[1])
        assert final["status"] == "failed" and not final["answer"]
        assert all(word not in result.text for word in ("原片", "A1", "B2", "D2", "75Hz"))
        assert c.get(path).json()["target"] == expected


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("question, target, answer", CASES)
def test_pending_delivery_race(isolated, monkeypatch, stream, question, target, answer):
    """TEST-170 / SC-170 旧请求通过身份校验后，另一标签切题，旧请求入锁时必须复核设备版本。"""
    from knowledge.api import query_access

    app = create_preview(monkeypatch, ORIGIN)
    with client(app) as c, ThreadPoolExecutor(1) as pool:
        sid, path, focus = _start(c, question, target, stream)
        found, release = Event(), Event()
        original = query_access.session_for

        def pause(actor, session_id):
            session = original(actor, session_id)
            if session_id == sid and not found.is_set():
                found.set()
                assert release.wait(10)
            return session

        monkeypatch.setattr(query_access, "session_for", pause)
        old = pool.submit(_post, c, sid, focus, answer, stream)
        other, expected, _ = CASES[1] if question == COMPARE else CASES[0]
        try:
            assert found.wait(5)
            assert _dock_query(c, sid, focus, other, not stream)["outcome"] == "clarify"
        finally:
            release.set()
        result = old.result(timeout=10)
        assert result.status_code == 409 and result.json() == {"detail": "device_conflict"}
        assert c.get(path).json()["target"] == expected and not _dock_clients(app)


@pytest.mark.parametrize("question, target, answer, expected", [
    (*CASES[0], None), (*CASES[1], SETUP), (MODE, PART, "120Hz", None),
])
@pytest.mark.parametrize("expired", [False, True])
def test_pending_delivery_deadline(isolated, monkeypatch, question, target, answer, expected, expired):
    """TEST-170 / SC-170 仅新写入的完整配置拥有新期限，未保存的结果仍受原待补期限约束。"""
    app = create_preview(monkeypatch, ORIGIN)
    manager = app.state.memory
    now = 1000
    monkeypatch.setattr(manager, "clock", lambda: now)
    with client(app) as c:
        sid, path, focus = _start(c, question, target, False)
        now += manager.pending_ttl - 1
        sse = _dock_query(c, sid, focus, answer, True, delayed=True)
        assert c.get(path).json()["target"] == expected
        now += int(expired)
        response = c.get(sse)
        assert response.status_code == 200 and response.text.count("event: final") == 1
        final = json.loads(response.text.split("event: final\ndata: ")[1])
        if expired and expected is None:
            assert final["status"] == "failed" and not final["answer"]
            assert all(word not in response.text for word in ("原片", "A1", "B2", "D2", "120Hz"))
        else:
            assert final["status"] == "completed"
            assert final["outcome"] == {"75Hz": "yes", "120Hz": "unknown", "B2": "facts"}[answer]
            assert answer in final["answer"]
        assert c.get(path).json()["target"] == expected


@pytest.mark.parametrize("text", [COMPARE, MODE, "75Hz"])
def test_pending_delivery_final_read(chat, monkeypatch, text):
    """TEST-170 / SC-170 最终读取会话时发生取消，不能在取消后保存待补目标或完整配置。"""
    from knowledge.test.query.test_agent_tools import run

    if text == "75Hz":
        assert chat.ask(MODE, followups=True).memory == "written"
    runner = run()
    read = chat.manager.read
    reads = 0

    def revoke(*args, **kwargs):
        nonlocal reads
        result = read(*args, **kwargs)
        reads += 1
        if reads == 2:
            runner.cancelled.set()
        return result

    with monkeypatch.context() as patch:
        patch.setattr(chat.manager, "read", revoke)
        with pytest.raises(ValueError, match="^cancelled$"):
            chat.ask(text, runner=runner, followups=True)
    assert reads == 2 and chat.view().target is None
