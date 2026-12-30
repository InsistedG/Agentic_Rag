"""从真实 ASGI 的追问、试探到交付。仅使用本机合成设备和任务。"""
import json

import pytest

from knowledge.test.query.memory_preview import create_preview
from knowledge.test.query.test_memory_preview import (
    ORIGIN, PENDING, VERSION, _dock_clients, _dock_headers, _dock_query, ask, client,
)
from knowledge.test.query.test_pending_delivery import (
    COMPARE, MODE, PAIR, PART, SETUP, _post, _start,
)


DOCK = dict(SETUP, kind="pending", item="")
CASES = [
    (COMPARE, PAIR, "选 B2", "facts", None, 2),
    (MODE, PART, "刷新率是 75 赫兹", "yes", SETUP, 4),
    (MODE.replace("1080p", "75Hz"), dict(PART, mode="75Hz"), "分辨率为 1080p", "yes", SETUP, 4),
    (PENDING, DOCK, "选 D2", "yes", SETUP, 4),
]


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("question,target,phrase,code,updated,count", CASES)
def test_spoken_delivery_confirm(isolated, monkeypatch, stream, question, target, phrase, code, updated, count):
    """TEST-184 / SC-184 试探不续期或取证，刷新后确认时用原设备核验，旧版本不得再用。"""
    app = create_preview(monkeypatch, ORIGIN)
    with client(app) as c:
        sid, path, focus = _start(c, question, target, not stream)
        trial = _dock_query(c, sid, focus, phrase + "？", not stream)
        assert trial["outcome"] == "clarify" and "原片" not in trial["answer"]
        assert c.get("/front/chat.html").status_code == 200
        fresh = c.get(path)
        assert fresh.json() == focus.json() and _dock_headers(fresh) == _dock_headers(focus)
        assert not _dock_clients(app)
        final = _dock_query(c, sid, fresh, phrase, stream)
        assert final["outcome"] == code and final["answer"].count("原片") == count
        expected = ["A1", "B2"] if code == "facts" else ["H1", "D2", "S1", "S2", "1080p 75Hz"]
        assert all(x in final["answer"] for x in expected)
        assert c.get(path).json()["target"] == updated
        assert _post(c, sid, focus, phrase, stream).status_code == 409
        assert _dock_clients(app)["embedding"] == count


@pytest.mark.parametrize("question,target,phrase", [(x, y, z) for x, y, z, *_ in CASES])
@pytest.mark.parametrize("operation", ["expire", "clear", "replace"])
def test_spoken_delivery_delayed(isolated, monkeypatch, question, target, phrase, operation):
    """TEST-184 / SC-184 试探消息排队期间切换会话、过期、清理、换题时，未发布的提示必须失效。"""
    app = create_preview(monkeypatch, ORIGIN)
    manager = app.state.memory
    now = 1000
    monkeypatch.setattr(manager, "clock", lambda: now)
    with client(app) as c, client(app) as other:
        sid, path, focus = _start(c, question, target, False)
        assert ask(other, phrase)["outcome"] == "clarify"
        assert _post(other, sid, focus, phrase, True).status_code == 404
        now += manager.pending_ttl - 1
        sse = _dock_query(c, sid, focus, phrase + "?", True, delayed=True)
        assert other.get(sse).status_code == 404
        assert _dock_headers(c.get(path)) == _dock_headers(focus)
        assert not _dock_clients(app)
        if operation == "clear":
            headers = {**_dock_headers(focus), "Idempotency-Key": "reset"}
            assert c.delete(f"/history/{sid}", headers=headers).status_code == 200
            assert c.get(sse).status_code == 404 and c.get(path).json() == {"generation": 2, "target": None}
        else:
            if operation == "expire":
                now += 1
            else:
                assert _dock_query(c, sid, focus, "A1 有哪些接口", False)["outcome"] == "facts"
            frames = c.get(sse).text
            assert frames.count("event: final") == 1 and "event: delta" not in frames
            end = json.loads(frames.split("event: final\ndata: ")[1])
            assert end["outcome"] == "failed" and end["answer"] == ""
            assert not any(x in frames for x in ("原片", "D2", "B2", "75Hz", "1080p"))
            assert c.get(path).headers[VERSION] != focus.headers[VERSION]
        assert _post(c, sid, focus, phrase, False).status_code == 409


@pytest.mark.parametrize("phrase", ["75Hz", "B2", "1080p", "型号是 S1"])
def test_spoken_delivery_mismatch(isolated, monkeypatch, phrase):
    """TEST-184 / SC-184 把屏幕、模式或其他商品填成扩展坞时，不得在执行记录里宣称沿用条件。"""
    app = create_preview(monkeypatch, ORIGIN)
    with client(app) as c:
        sid, path, focus = _start(c, PENDING, DOCK, True)
        sse = _dock_query(c, sid, focus, phrase, True, delayed=True)
        frames = c.get(sse).text
        end = json.loads(frames.split("event: final\ndata: ")[1])
        assert end["outcome"] == "clarify" and not _dock_clients(app)
        assert "沿用已确认条件" not in frames and "更新会话目标" not in frames
        assert c.get(path).json()["target"] is None
