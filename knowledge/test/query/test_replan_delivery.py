"""经多轮页真实 ASGI 入口验证二次补查与延迟交付。"""
import json
import re

import pytest

from knowledge.test.query.memory_preview import create_preview
from knowledge.test.query.test_decision_receipt import _expected, _project
from knowledge.test.query.test_memory_preview import (
    ORIGIN, VERSION, _dock_clients, _dock_query, ask, client,
)
from knowledge.test.query.test_pending_delivery import SETUP, _post, _start


FULL = "H1 通过 D2 同时连接 S5 和 S6，1080p 75Hz 可行吗？"
TARGET = dict(SETUP, left="S5", right="S6")


def _verified(app, result, turns=1):
    assert result["outcome"] == "yes" and result["status"] == "completed"
    lab = app.state.lab
    assert [lab.calls[name] for name in ("embedding", "hyde", "kg_load")] == [4*turns, 2*turns, turns]
    assert [lab.calls[name] for name in ("hyde_model", "kg_model")] == [2*turns, turns]
    assert _project([(result, 4)]) == [_expected(2, 4)]
    expected = {}
    for device, channel in (("H1", "embedding"), ("D2", "embedding"), ("S5", "hyde"), ("S6", "kg")):
        sentence, = lab.catalog(device, channel)
        assert sentence in result["answer"]
        expected[device] = str(lab.entry(device, sentence)["chunk_id"])
    actual = re.findall(r"〔([A-Z0-9]+) · 原片 ([0-9]+)〕", result["answer"])
    assert len(actual) == len(expected) == 4 and dict(actual) == expected
    assert all(int(v) > 2**53 for v in expected.values())


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("first,target,reply", [
    (FULL.replace("D2", "扩展坞"), dict(TARGET, kind="pending", item=""), "选 D2"),
    (FULL.replace(" 75Hz", ""), dict(TARGET, kind="pending_mode", mode="1080p"), "刷新率是 75 赫兹"),
    (FULL.replace("1080p ", ""), dict(TARGET, kind="pending_mode", mode="75Hz"), "分辨率是 1080p"),
])
def test_replan_delivery_fill(isolated, monkeypatch, stream, first, target, reply):
    """TEST-190 / SC-190 补齐任何一项都需重跑取证，只在四份引文完备时保存接法。"""
    app = create_preview(monkeypatch, ORIGIN)
    with client(app) as c:
        sid, path, focus = _start(c, first, target, not stream)
        trial = _dock_query(c, sid, focus, reply + "？", stream)
        assert trial["outcome"] == "clarify" and not _dock_clients(app)
        assert c.get(path).json()["target"] == target
        _verified(app, _dock_query(c, sid, focus, reply, stream))
        saved = c.get(path)
        assert saved.json()["target"] == TARGET
        assert saved.headers[VERSION] != focus.headers[VERSION]
        assert _post(c, sid, focus, reply, stream).status_code == 409
        _verified(app, _dock_query(c, sid, saved, "再查一下", not stream), turns=2)
        assert c.get(path).json()["target"] == TARGET


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("dock,code,rounds,clips", [
    ("D1", "no", 0, 2), ("D4", "no", 1, 3), ("D3", "unknown", 2, 3), ("D5", "conflict", 0, 3),
])
def test_replan_delivery_change(isolated, monkeypatch, stream, dock, code, rounds, clips):
    """TEST-190 / SC-190 更正只改扩展坞，反证、冲突或资料不足须停在相应轮次，不能沿用成功配置。"""
    app = create_preview(monkeypatch, ORIGIN)
    with client(app) as c:
        initial = ask(c, FULL, stream=stream)
        _verified(app, initial)
        sid = initial["session_id"]
        path = f"/history/{sid}/focus"
        result = _dock_query(c, sid, c.get(path), "更正为 " + dock, not stream)
        assert result["outcome"] == code
        assert "D2" not in result["answer"] and dock in result["answer"]
        assert result["answer"].count("原片") == clips
        assert _project([(result, clips)]) == [_expected(rounds, clips)]
        assert c.get(path).json()["target"] is None
        assert ask(c, "再查一下", sid)["outcome"] == "clarify"


@pytest.mark.parametrize("stream", [False, True])
def test_replan_delivery_removed(isolated, monkeypatch, stream):
    """TEST-190 / SC-190 图谱原片撤回后不可从旧答案或旧图谱缓存保留 S6 肯定结论。"""
    app = create_preview(monkeypatch, ORIGIN)
    with client(app) as c:
        initial = ask(c, FULL, stream=stream)
        _verified(app, initial)
        sid, lab = initial["session_id"], app.state.lab
        original = lab.catalog
        monkeypatch.setattr(lab, "catalog", lambda name, channel: [] if name == "S6" else original(name, channel))
        result = ask(c, "再查一下", sid, not stream)
        assert result["outcome"] == "unknown" and "S6 · 原片" not in result["answer"]
        assert result["answer"].count("原片") == 3
        assert _project([(result, 3)]) == [_expected(2, 3)]
        assert lab.calls["kg_model"] == 2


def test_replan_delivery_delayed(isolated, monkeypatch):
    """TEST-190 / SC-190 已核验的二轮结果仍须绑定订阅主体和设备版本。"""
    app = create_preview(monkeypatch, ORIGIN)
    with client(app) as c, client(app) as other:
        sid = ask(c, "你好")["session_id"]
        path = f"/history/{sid}/focus"
        sse = _dock_query(c, sid, c.get(path), FULL, True, delayed=True)
        assert c.get(path).json()["target"] == TARGET and app.state.lab.calls["kg_load"] == 1
        assert ask(other, "再查一下")["outcome"] == "clarify"
        assert other.get(sse).status_code == 404
        assert ask(c, "忘记设备", sid)["outcome"] == "forgotten"
        frames = c.get(sse).text
        assert frames.count("event: final") == 1 and "event: delta" not in frames
        final = json.loads(frames.split("event: final\ndata: ")[1])
        assert final["outcome"] == "failed" and not final["answer"]
        assert not any(value in frames for value in ("原片", "S5", "S6", "D2", "75Hz"))
        assert c.get(sse).status_code == 404
