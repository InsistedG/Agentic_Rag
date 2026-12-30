"""TEST-321 / SC-321 显式刷新率在多轮待补、试探、更正与重新核验中的归属。"""
import pytest

from knowledge.test.query.memory_preview import create_preview
from knowledge.test.query.test_memory_preview import ORIGIN, VERSION, _dock_clients, _dock_query, ask, client
from knowledge.test.query.test_pending_delivery import SETUP, _post, _start
from knowledge.test.query.test_replan_delivery import TARGET, _verified


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("mode", ["1080p@75Hz", "1080 P　＠　75 赫兹", "1080p 75Hz"])
def test_explicit_rate_pending_dock(isolated, monkeypatch, stream, mode):
    app = create_preview(monkeypatch, ORIGIN)
    question = f"请问，H1 经扩展坞同时接 S6(HDMI) 和 S5(VGA)，{mode} 能用吗？"
    with client(app) as c:
        sid, path, pending = _start(c, question, dict(TARGET, item="", kind="pending"), stream)
        probe = _dock_query(c, sid, pending, "D2？", stream)
        assert probe["outcome"] == "clarify" and not probe.get("citation_origins")
        assert c.get(path).headers[VERSION] == pending.headers[VERSION]
        assert not _dock_clients(app)
        _verified(app, _dock_query(c, sid, pending, "D2", stream))
        saved = c.get(path)
        assert saved.json()["target"] == TARGET and saved.headers[VERSION] != pending.headers[VERSION]
        assert _post(c, sid, pending, "D1", stream).status_code == 409
        _verified(app, _dock_query(c, sid, saved, "再查一下", stream), turns=2)


@pytest.mark.parametrize("stream", [False, True])
def test_explicit_rate_correction(isolated, monkeypatch, stream):
    """更正只改变扩展坞，两轮的结论、原片和步骤都应与空格对照一致。"""
    app = create_preview(monkeypatch, ORIGIN)
    records = []
    with client(app) as c:
        for i, mode in enumerate(("1080p 75Hz", "1080p@75Hz", "1080 P ＠ 75 赫兹")):
            question = f"H1 通过 D1 同时连接 S2（HDMI）和 S1（VGA），{mode} 可行吗？"
            first = ask(c, question, stream=stream)
            sid = first["session_id"]
            path = f"/history/{sid}/focus"
            before = c.get(path)
            assert first["outcome"] == "no" and before.json()["target"] == dict(SETUP, item="D1")
            assert _dock_clients(app)["embedding"] == i * 8 + 4
            after = _dock_query(c, sid, before, "更正为 D2", stream)
            assert after["outcome"] == "yes" and "D1" not in after["answer"]
            assert c.get(path).json()["target"] == SETUP and _dock_clients(app)["embedding"] == (i + 1) * 8
            origins = after["citation_origins"]
            assert len(origins) == 4 and {o["item"] for o in origins} == {"H1", "D2", "S1", "S2"}
            records.append([(r["answer"], r["citation_origins"], r["done_list"]) for r in (first, after)])
    assert records[0] == records[1] == records[2]


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("mode,expected", [("1080p@120Hz", "1080p 120Hz"), ("1440 P ＠ 75 赫兹", "1440p 75Hz")])
def test_explicit_rate_unknown(isolated, monkeypatch, stream, mode, expected):
    """新的分辨率或刷新率必须覆盖原条件，不能沿用旧的肯定答案。"""
    app = create_preview(monkeypatch, ORIGIN)
    with client(app) as c:
        first = ask(c, "H1 经 D2 同时接 S1 和 S2，1080p 75Hz", stream=stream)
        sid = first["session_id"]
        path = f"/history/{sid}/focus"
        saved = c.get(path)
        assert first["outcome"] == "yes" and saved.json()["target"] == SETUP
        question = f"H1 经扩展坞同时接 S1 和 S2，{mode}"
        assert _dock_query(c, sid, saved, question, stream)["outcome"] == "clarify"
        pending = c.get(path)
        assert pending.json()["target"] == dict(SETUP, item="", kind="pending", mode=expected)
        assert _dock_query(c, sid, pending, "D2？", stream)["outcome"] == "clarify"
        assert c.get(path).headers[VERSION] == pending.headers[VERSION]
        assert _dock_clients(app)["embedding"] == 4
        out = _dock_query(c, sid, pending, "D2", stream)
        assert out["outcome"] == "unknown" and expected in out["answer"]
        assert "1080p 75Hz" not in out["answer"] and "原片" not in out["answer"] and not out.get("citation_origins")
        empty = c.get(path)
        assert empty.json()["target"] is None
        assert _dock_query(c, sid, empty, "再查一下", stream)["outcome"] == "clarify"
        assert _dock_clients(app)["embedding"] == 8


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("mode", [
    "1080p@", "@75Hz", "1080p＠75", "1080p@＠75Hz", "10 80p@75Hz", "1080p@7 5Hz",
    "1080p@75H z", "1080p@75Hz HDR",
])
def test_explicit_rate_invalid(isolated, monkeypatch, stream, mode):
    """旧缺项照常待补。新问句条件有误时，不从旧待补猜测数值，也不留下新目标。"""
    app = create_preview(monkeypatch, ORIGIN)
    with client(app) as c:
        initial = "H1 经 D2 同时接 S1 和 S2，1080p"
        target = dict(SETUP, kind="pending_mode", mode="1080p")
        sid, path, before = _start(c, initial, target, stream)
        bad = f"H1 经 D2 同时接 S1 和 S2，{mode}"
        out = _dock_query(c, sid, before, bad, stream)
        assert out["outcome"] == "clarify" and "原片" not in out["answer"] and not out.get("citation_origins")
        empty = c.get(path)
        assert empty.json()["target"] is None and empty.headers[VERSION] != before.headers[VERSION]
        assert _post(c, sid, before, "75Hz", stream).status_code == 409
        assert _dock_query(c, sid, empty, "75Hz", stream)["outcome"] == "clarify"
        assert c.get(path).json()["target"] is None and not _dock_clients(app)
