"""TEST-283 / SC-283 通过多轮 ASGI 入口核对显式端口的会话归属和重复取证。"""
import pytest

from knowledge.test.query.memory_preview import create_preview
from knowledge.test.query.test_memory_preview import (
    ORIGIN, VERSION, _dock_clients, _dock_query, ask, client,
)
from knowledge.test.query.test_pending_delivery import SETUP, _post, _start
from knowledge.test.query.test_replan_delivery import TARGET, _verified


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("question,target,answer", [
    ("H1 经扩展坞同时接 S6(HDMI) 和 S5(VGA)，1080p 75Hz", dict(TARGET, kind="pending", item=""), "D2"),
    ("H1 通过 D2 同时连接 S5（VGA）和 S6（HDMI），1080p", dict(TARGET, kind="pending_mode", mode="1080p"), "75Hz"),
    ("请问，h1 经 d2 同时接 s6 ( hdmi ) 与 s5 ( vga )，75 赫兹能用吗？",
     dict(TARGET, kind="pending_mode", mode="75Hz"), "1080p"),
])
def test_session_display_ports_fill(isolated, monkeypatch, stream, question, target, answer):
    """TEST-283 / SC-283 待补内容只由当前会话明确确认，再查仍需两轮补证。"""
    app = create_preview(monkeypatch, ORIGIN)
    with client(app) as c, client(app) as other:
        sid, path, focus = _start(c, question, target, stream)
        assert ask(other, answer, stream=stream)["outcome"] == "clarify"
        assert other.get(path).status_code == 404
        assert _post(other, sid, focus, answer, stream).status_code == 404
        separate = ask(c, answer, stream=stream)
        assert separate["session_id"] != sid and separate["outcome"] == "clarify"
        probe = _dock_query(c, sid, focus, answer + "？", stream)
        assert probe["outcome"] == "clarify" and "原片" not in probe["answer"]
        assert c.get(path).headers[VERSION] == focus.headers[VERSION]
        assert not _dock_clients(app)
        _verified(app, _dock_query(c, sid, focus, answer, stream))
        saved = c.get(path)
        assert saved.json()["target"] == TARGET and saved.headers[VERSION] != focus.headers[VERSION]
        assert _post(c, sid, focus, answer, stream).status_code == 409
        _verified(app, _dock_query(c, sid, saved, "再查一下", stream), turns=2)
        assert c.get(path).json()["target"] == TARGET


@pytest.mark.parametrize("stream", [False, True])
def test_session_display_ports_correction(isolated, monkeypatch, stream):
    """TEST-283 / SC-283 更正扩展坞可改变结论，不可改变显示器角色或引用旧设备。"""
    app = create_preview(monkeypatch, ORIGIN)
    with client(app) as c:
        result = ask(c, "H1 通过 D1 同时连接 S2（HDMI）和 S1（VGA），1080p 75Hz 可行吗？", stream=stream)
        sid = result["session_id"]
        path = f"/history/{sid}/focus"
        for turn, (dock, code) in enumerate((("D1", "no"), ("D2", "yes")), 1):
            if turn == 2:
                result = _dock_query(c, sid, c.get(path), "更正为 D2", stream)
                assert "D1" not in result["answer"]
            assert result["outcome"] == code and _dock_clients(app)["embedding"] == 4 * turn
            assert c.get(path).json()["target"] == dict(SETUP, item=dock)
            origins = result["citation_origins"]
            assert len(origins) == 4 and {o["item"] for o in origins} == {"H1", dock, "S1", "S2"}
            for origin in origins:
                name = origin["item"]
                sentence, = app.state.lab.catalog(name, "embedding")
                assert sentence in result["answer"]
                assert origin["chunk_id"] == str(app.state.lab.entry(name, sentence)["chunk_id"])


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("screens", [
    "S1（HDMI）和 S2（VGA）", "S1(VGA) 和 S2(VGA)", "S1 和 S2(HDMI)",
    "S1(VGA）与 S2（HDMI）", "S6（HDMI）和 S1（VGA）", "S1（DP）和 S2（HDMI）",
    "s1 vga）和 s2 hdmi）",
])
def test_session_display_ports_reject(isolated, monkeypatch, stream, screens):
    """TEST-283 / SC-283 两屏接反时说明端口限制，不误导用户去补已有的逗号。"""
    app = create_preview(monkeypatch, ORIGIN)
    with client(app) as c:
        bad = f"H1 通过 D2 同时连接 {screens}，1080p 75Hz 可行吗？"
        result = ask(c, bad, stream=stream)
        assert result["outcome"] == "clarify" and not _dock_clients(app)
        assert "端口" in result["answer"] and "逗号" not in result["answer"]
        assert all(label in result["answer"] for label in ("VGA", "HDMI"))
        assert c.get(f"/history/{result['session_id']}/focus").json()["target"] is None


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("dock,mode,fill,kind", [
    ("扩展坞", "1080p 75Hz", "D2", "pending"),
    ("D2", "1080p", "75Hz", "pending_mode"),
    ("D2", "1080p 75Hz", "再查一下", "setup"),
])
@pytest.mark.parametrize("screens", ["S5(HDMI) 和 S6(VGA)", "S6 和 S5"])
def test_session_display_ports_discard(isolated, monkeypatch, stream, dock, mode, fill, kind, screens):
    """TEST-283 / SC-283 错序使待补条件和原有接法失效，旧版本及新版本均不能恢复。"""
    app = create_preview(monkeypatch, ORIGIN)
    with client(app) as c:
        first = ask(c, f"H1 经 {dock} 同时接 S1(VGA) 与 S2(HDMI)，{mode}", stream=stream)
        sid = first["session_id"]
        path = f"/history/{sid}/focus"
        before = c.get(path)
        assert before.json()["target"]["kind"] == kind
        calls = _dock_clients(app)
        assert calls["embedding"] == (4 if kind == "setup" else 0)
        bad = f"H1 通过 D2 同时连接 {screens}，1080p 75Hz 可行吗？"
        out = _dock_query(c, sid, before, bad, stream)
        assert out["outcome"] == "clarify" and "原片" not in out["answer"]
        assert ("端口" in out["answer"]) == ("(" in screens)
        after = c.get(path)
        assert after.json()["target"] is None and after.headers[VERSION] != before.headers[VERSION]
        assert _post(c, sid, before, fill, stream).status_code == 409
        retry = _dock_query(c, sid, after, fill, stream)
        assert retry["outcome"] == "clarify" and "原片" not in retry["answer"]
        assert c.get(path).json()["target"] is None and _dock_clients(app) == calls
