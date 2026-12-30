"""TEST-391 / SC-391 同一会话的双向更正和版本交付。"""
import json
import re

import pytest

from knowledge.test.query.decision_samples import chain
from knowledge.test.query.test_manual_memory import HIGH, manual_client
from knowledge.test.query.test_memory_preview import VERSION, _dock_query, ask
from knowledge.test.query.test_pending_delivery import _post


def start(c, dock="D1", rate=75):
    first = ask(c, chain(dock, f"1080p {rate}Hz").question)
    sid = first["session_id"]
    path = f"/history/{sid}/focus"
    return sid, path, first


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("initial", [75, 60])
@pytest.mark.parametrize("dock", ["D1", "D2"])
def test_manual_memory_delivery_roundtrip(isolated, monkeypatch, stream, initial, dock):
    with manual_client(monkeypatch) as c:
        sid, path, first = start(c, dock, initial)
        old = c.get(path)
        ids = re.findall(r"原片 (\d+)", first["answer"])
        assert len(set(ids)) == 4
        for step, rate in enumerate((135 - initial, initial, initial), 1):
            change = f"刷新率改成 {rate} Hz" if step < 3 else "再查一下"
            result = _dock_query(c, sid, c.get(path), change, stream)
            expected = "yes" if rate == 60 else HIGH[dock]
            assert result["outcome"] == expected
            assert result["answer"].count(f"1080p {rate}Hz") == 4
            assert f"{135 - rate}Hz" not in result["answer"]
            assert sorted(re.findall(r"原片 (\d+)", result["answer"])) == sorted(ids)
            assert c.app.state.lab.calls["embedding"] == (step + 1) * 4
            fresh = c.get(path)
            assert fresh.json()["target"]["mode"] == f"1080p {rate}Hz"
            assert fresh.headers[VERSION] != old.headers[VERSION]
            assert _post(c, sid, old, "改为60Hz", not stream).status_code == 409
        assert _dock_query(c, sid, fresh, "忘记设备", not stream)["outcome"] == "forgotten"
        assert ask(c, "改为60Hz", sid, stream)["outcome"] == "clarify"
        assert c.app.state.lab.calls["embedding"] == 16


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("dock,n,distinct", [("D3", 3, 3), ("D5", 5, 4)])
def test_manual_memory_delivery_uncertain(isolated, monkeypatch, dock, n, distinct, stream):
    with manual_client(monkeypatch) as c:
        sid, path, first = start(c, dock, 60)
        assert first["outcome"] == "yes"
        result = _dock_query(c, sid, c.get(path), "改为75Hz", stream)
        assert result["outcome"] == HIGH[dock] and "60Hz" not in result["answer"]
        assert len(result["citation_origins"]) == distinct and result["answer"].count("原片") == n
        if dock == "D5":
            assert result["answer"].count("D5 · 原片 9300000000000042") == 2
            assert "D5 在 1080p 75Hz 下支持" in result["answer"]
            assert "D5 在 1080p 75Hz 下不支持" in result["answer"]
        assert c.get(path).json()["target"] is None
        assert ask(c, "改为60Hz", sid, not stream)["outcome"] == "clarify"


@pytest.mark.parametrize("action", ["forget", "switch", "expire", "reverse"])
def test_manual_memory_delivery_superseded(isolated, monkeypatch, action):
    with manual_client(monkeypatch) as c:
        now = 4000
        manager = c.app.state.memory
        monkeypatch.setattr(manager, "clock", lambda: now)
        sid, path, _ = start(c)
        ticket = _dock_query(c, sid, c.get(path), "改为60Hz", True, delayed=True)
        assert c.get(path).json()["target"]["mode"] == "1080p 60Hz"
        if action == "expire":
            now += manager.ttl
        else:
            command = {"switch": "A1 有哪些接口？", "forget": "忘记设备", "reverse": "换成75Hz"}[action]
            _dock_query(c, sid, c.get(path), command, False)
        frames = c.get(ticket).text
        assert frames.count("event: final") == 1 and "event: delta" not in frames
        final = json.loads(frames.split("event: final\ndata: ")[1])
        assert final["status"] == "failed" and not final["answer"]
        assert not any(word in frames for word in ("原片", "D1", "60Hz", "930000"))


@pytest.mark.parametrize("stream", [True, False])
def test_manual_memory_delivery_separate(isolated, monkeypatch, stream):
    with manual_client(monkeypatch) as c:
        sid, path, _ = start(c)
        old = c.get(path)
        assert ask(c, "改为60Hz", stream=stream)["outcome"] == "clarify"
        assert c.get(path).headers[VERSION] == old.headers[VERSION]
        assert c.app.state.lab.calls["embedding"] == 4
        c.cookies.clear()
        anonymous = _post(c, sid, old, "改为60Hz", stream)
        assert anonymous.status_code == 401 and anonymous.json() == {"detail": "identity_required"}
        assert c.app.state.lab.calls["embedding"] == 4
        assert ask(c, "你好")["outcome"] == "direct"
        foreign = _post(c, sid, old, "改为60Hz", stream)
        assert foreign.status_code == 404 and foreign.json() == {"detail": "not_found"}
        assert c.app.state.lab.calls["embedding"] == 4
