"""TEST-389 / SC-389 通过实际多轮宿主检查版本及最终帧。"""
import json

import pytest

from knowledge.test.query.memory_preview import create_preview
from knowledge.test.query.test_display_revision import INITIAL, revised_catalog
from knowledge.test.query.test_memory_preview import ORIGIN, VERSION, _dock_query, ask, client
from knowledge.test.query.test_pending_delivery import SETUP, _post


def start(c, stream):
    first = ask(c, INITIAL, stream=stream)
    assert first["outcome"] == "yes" and first["answer"].count("原片") == 4
    sid = first["session_id"]
    path = f"/history/{sid}/focus"
    old = c.get(path)
    assert old.json()["target"] == SETUP
    return sid, path, old


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("command,mode", [
    ("刷新率改成 60 Hz", "1080p 60Hz"), ("改为 120Hz", "1080p 120Hz"),
    ("分辨率更正为 2160p", "2160p 75Hz"),
])
def test_display_revision_delivery_unknown(isolated, monkeypatch, stream, command, mode):
    app = create_preview(monkeypatch, ORIGIN)
    with client(app) as c:
        sid, path, old = start(c, not stream)
        result = _dock_query(c, sid, old, command, stream)
        assert result["outcome"] == "unknown" and mode in result["answer"]
        assert not result.get("citation_origins") and "原片" not in result["answer"]
        assert "1080p 75Hz" not in result["answer"] and app.state.lab.calls["embedding"] == 8
        current = c.get(path)
        assert current.headers[VERSION] != old.headers[VERSION] and current.json()["target"] is None
        stale = _post(c, sid, old, "改为75Hz", stream)
        assert stale.status_code == 409 and stale.json() == {"detail": "device_conflict"}
        assert _dock_query(c, sid, current, "再查一下", not stream)["outcome"] == "clarify"
        assert app.state.lab.calls["embedding"] == 8


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("code", ["yes", "no", "conflict"])
def test_display_revision_delivery_updated(isolated, monkeypatch, stream, code):
    app = create_preview(monkeypatch, ORIGIN)
    with client(app) as c:
        sid, path, old = start(c, stream)
        monkeypatch.setattr(app.state.lab, "catalog", revised_catalog(code))
        result = _dock_query(c, sid, old, "换成60赫兹", stream)
        assert result["outcome"] == code and "75Hz" not in result["answer"]
        assert result["answer"].count("原片") == (5 if code == "conflict" else 4)
        assert "1080p 60Hz" in result["answer"] and app.state.lab.calls["embedding"] == 8
        current = c.get(path)
        assert current.headers[VERSION] != old.headers[VERSION]
        expected = None if code == "conflict" else dict(SETUP, mode="1080p 60Hz")
        assert current.json()["target"] == expected


@pytest.mark.parametrize("case", ["probe", "unknown", "yes", "conflict"])
@pytest.mark.parametrize("action", ["read", "expire", "switch"])
def test_display_revision_delivery_final(isolated, monkeypatch, case, action):
    app = create_preview(monkeypatch, ORIGIN)
    manager = app.state.memory
    now = 2000
    monkeypatch.setattr(manager, "clock", lambda: now)
    with client(app) as c:
        sid, path, old = start(c, False)
        now += manager.ttl - 1
        if case in ("yes", "conflict"):
            monkeypatch.setattr(app.state.lab, "catalog", revised_catalog(case))
        query = "改成60Hz吗" if case == "probe" else "改成60Hz"
        ticket = _dock_query(c, sid, old, query, True, delayed=True)
        assert app.state.lab.calls["embedding"] == (4 if case == "probe" else 8)
        if action == "expire":
            now += 1
        if action == "switch":
            other = _dock_query(c, sid, c.get(path), "A1 和 B 系列有哪些接口", False)
            assert other["outcome"] == "clarify"
        frames = c.get(ticket).text
        assert frames.count("event: final") == 1 and "event: delta" not in frames
        before, data = frames.split("event: final\ndata: ")
        final = json.loads(data)
        assert not any(s in before for s in ("D2", "60Hz", "原片"))
        if action == "switch" or (action == "expire" and case != "yes"):
            assert final["status"] == "failed" and not final["answer"]
            assert not any(s in frames for s in ("D2", "60Hz", "原片"))
        else:
            expected = "clarify" if case == "probe" else case
            assert final["outcome"] == expected and "1080p 60Hz" in final["answer"]
            assert "75Hz" not in final["answer"]
