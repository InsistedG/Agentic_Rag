"""TEST-208 / SC-208 多轮预览的口语意图，经实际 ASGI 授权、同步交付和 SSE 队列。"""
import json
import re

import pytest

from knowledge.test.query.decision_samples import chain
from knowledge.test.query.test_focus_lifetime import TTL
from knowledge.test.query.test_memory_preview import (
    ORIGIN, PENDING, VERSION, _dock_clients, _dock_headers, _dock_query, ask, client, create_preview,
)
from knowledge.test.query.test_pending_delivery import COMPARE, MODE, PAIR, PART, SETUP, _post, _start
from knowledge.test.query.test_replan_delivery import FULL, TARGET
from knowledge.test.query.test_spoken_delivery import DOCK


_PROBES = [
    (PENDING, DOCK, "D2 吗？", "D2"),
    (COMPARE, PAIR, "是 B2 吗？", "B2"),
    (MODE, PART, "75 赫兹吗？", "75Hz"),
    (MODE.replace("1080p", "75Hz"), dict(PART, mode="75Hz"), "1080p 吗？", "1080p"),
]


def _origins(result, items):
    assert result["status"] == "completed" and "答案已核验" in result["done_list"]
    pairs = re.findall(r"〔([A-Z0-9]+) · 原片 ([0-9]+)〕", result["answer"])
    assert len(pairs) == len(items) and {n for n, _ in pairs} == set(items)
    expected = []
    for item, key in pairs:
        assert int(key) > 2**53
        channel, turn = {"S5": ("hyde", 2), "S6": ("kg", 3)}.get(item, ("embedding", 1))
        expected.append(dict(item=item, chunk_id=key, hits=[dict(channel=channel, round=turn)]))
    assert sorted(result["citation_origins"], key=lambda x: x["item"]) == sorted(expected, key=lambda x: x["item"])


def _preserved(before, after):
    assert after.json() == before.json()
    assert _dock_headers(after) == _dock_headers(before)
    assert int(after.headers[TTL]) == int(before.headers[TTL]) - 1000


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("phrase", ["别忘了这套设备", "你还记得这套设备吗？"])
def test_spoken_intent_delivery_keep(isolated, monkeypatch, stream, phrase):
    """TEST-208 / SC-208 不回显旧设备，保留版本和期限。重查仍核验每条来源，真实撤销立即生效。"""
    app = create_preview(monkeypatch, ORIGIN)
    now = 1000
    app.state.memory.clock = lambda: now
    with client(app) as c:
        start = ask(c, FULL, stream=not stream)
        _origins(start, ["H1", "D2", "S5", "S6"])
        sid = start["session_id"]
        path = f"/history/{sid}/focus"
        before = c.get(path)
        assert before.json()["target"] == TARGET
        calls = _dock_clients(app)
        now += 1
        reply = _dock_query(c, sid, before, phrase, stream)
        assert reply["outcome"] == "clarify" and "citation_origins" not in reply
        assert all(t not in reply["answer"] for t in ("D2", "S5", "S6", "1080p", "原片"))
        _preserved(before, c.get(path))
        assert _dock_clients(app) == calls
        check = _dock_query(c, sid, before, "再查一下", stream)
        assert check["outcome"] == "yes"
        _origins(check, ["H1", "D2", "S5", "S6"])
        assert _dock_clients(app)["embedding"] == calls["embedding"] + 4
        assert _dock_query(c, sid, before, "忘记设备", not stream)["outcome"] == "forgotten"
        assert c.get(path).json()["target"] is None
        assert _post(c, sid, before, "换成 D1", stream).status_code == 409


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("question,target,probe,confirm", _PROBES)
def test_spoken_intent_delivery_probe(isolated, monkeypatch, stream, question, target, probe, confirm):
    """TEST-208 / SC-208 试探只澄清；确认才重新检索，不能复用已消费的待补版本。"""
    app = create_preview(monkeypatch, ORIGIN)
    now = 1000
    app.state.memory.clock = lambda: now
    with client(app) as c:
        sid, path, before = _start(c, question, target, not stream)
        now += 1
        reply = _dock_query(c, sid, before, probe, stream)
        assert reply["outcome"] == "clarify" and "citation_origins" not in reply
        _preserved(before, c.get(path))
        assert confirm in reply["answer"] and not _dock_clients(app)
        out = _dock_query(c, sid, before, confirm, stream)
        compare = target == PAIR
        assert out["outcome"] == ("facts" if compare else "yes")
        _origins(out, ["A1", "B2"] if compare else ["H1", "D2", "S1", "S2"])
        assert c.get(path).json()["target"] == (None if compare else SETUP)
        assert _post(c, sid, before, confirm, stream).status_code == 409
        assert _dock_clients(app)["embedding"] == (2 if compare else 4)


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("phrase", ["换成 D1", "不是 D2，是 D1"])
def test_spoken_intent_delivery_correct(isolated, monkeypatch, stream, phrase):
    """TEST-208 / SC-208 另一主体、旧版本均不得更正；当前主体按新型号重新取证。"""
    app = create_preview(monkeypatch, ORIGIN)
    with client(app) as c, client(app) as other:
        sid = ask(c, chain("D2").question, stream=not stream)["session_id"]
        path = f"/history/{sid}/focus"
        before = c.get(path)
        assert before.json()["target"] == SETUP
        ask(other, "你好")
        assert other.get(path).status_code == 404
        assert _post(other, sid, before, phrase, stream).status_code == 404
        assert _dock_headers(c.get(path)) == _dock_headers(before)
        assert _dock_clients(app)["embedding"] == 4
        out = _dock_query(c, sid, before, phrase, stream)
        assert out["outcome"] == "no" and "D2" not in out["answer"]
        _origins(out, ["H1", "D1", "S1", "S2"])
        current = c.get(path)
        assert current.json()["target"] == dict(SETUP, item="D1")
        assert current.headers[VERSION] != before.headers[VERSION]
        assert _post(c, sid, before, "换成 D2", stream).status_code == 409
        assert _dock_headers(c.get(path)) == _dock_headers(current)
        assert _dock_clients(app)["embedding"] == 8


@pytest.mark.parametrize("question,target,probe,confirm", _PROBES)
def test_spoken_intent_delivery_expired(isolated, monkeypatch, question, target, probe, confirm):
    """TEST-208 / SC-208 待补到期后不得订阅旧提示，不泄露条件、引用，不能继续提交旧答案。"""
    app = create_preview(monkeypatch, ORIGIN)
    now = 1000
    app.state.memory.clock = lambda: now
    with client(app) as c, client(app) as other:
        sid, path, before = _start(c, question, target, False)
        ask(other, "你好")
        now += app.state.memory.pending_ttl - 1
        sse = _dock_query(c, sid, before, probe, True, delayed=True)
        assert other.get(sse).status_code == 404
        assert c.get(path).headers.get(TTL) == "1000"
        now += 1
        frames = c.get(sse).text
        assert frames.count("event: final") == 1 and "event: delta" not in frames
        assert not any(x in frames for x in ("D2", "B2", "75Hz", "1080p", "原片", "citation_origins"))
        reply = json.loads(frames.split("event: final\ndata: ")[1])
        assert reply["status"] == reply["outcome"] == "failed" and not reply["answer"]
        assert c.get(path).json()["target"] is None
        assert _post(c, sid, before, confirm, True).status_code == 409 and not _dock_clients(app)
