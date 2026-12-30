"""TEST-390 / SC-390 多轮宿主并排对照，资料只读且不接受请求覆盖。"""
import re

import pytest
from fastapi.testclient import TestClient

from knowledge.test.query.bge_markdown import corpus
from knowledge.test.query.decision_samples import chain
from knowledge.test.query.memory_preview import create_preview as original
from knowledge.test.query.manual_memory_preview import create_preview as candidate
from knowledge.test.query.test_memory_preview import ORIGIN, ask


ADDRESS = "http://127.0.0.1:18776"
HIGH = {"D1": "no", "D2": "yes", "D3": "unknown", "D5": "conflict"}


def manual_client(patch):
    app = candidate(patch, ADDRESS)
    return TestClient(app, base_url=ADDRESS, headers={"Origin": ADDRESS})


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("dock", HIGH)
@pytest.mark.parametrize("rate", [60, 75])
@pytest.mark.parametrize("enabled", [True, False])
def test_manual_memory_pair(isolated, monkeypatch, enabled, rate, dock, stream):
    """完整使用同一套题。没有新资料时不能推断另一种频率。"""
    mode = f"1080p {rate}Hz"
    other = "75Hz" if rate == 60 else "60Hz"
    origin = ADDRESS if enabled else ORIGIN
    app = (candidate if enabled else original)(monkeypatch, origin)
    with TestClient(app, base_url=origin, headers={"Origin": origin}) as c:
        result = ask(c, chain(dock, mode).question, stream=stream)
        expected = HIGH[dock] if rate == 75 else ("yes" if enabled else "unknown")
        assert result["outcome"] == expected
        assert mode in result["answer"] and other not in result["answer"]
        n = ({"D3": 3, "D5": 5}.get(dock, 4) if rate == 75 else (4 if enabled else 0))
        assert result["answer"].count("原片") == n
        assert app.state.lab.calls["embedding"] == 4
        target = c.get("/history/" + result["session_id"] + "/focus").json()["target"]
        if expected in ("yes", "no"):
            assert target["item"] == dock and target["mode"] == mode
        else:
            assert target is None
        if not enabled:
            return
        documents = {row["chunk_id"]: row for row in corpus()}
        refs = re.findall(r"([^\n〔]+)〔([A-Z0-9]+) · 原片 (\d+)〕", result["answer"])
        assert len(refs) == n
        for quote, name, key in refs:
            doc = documents[key]
            assert name == doc["item_name"] and quote in doc["content"].splitlines()
            assert mode in quote
        assert {r[2] for r in refs} == {x["chunk_id"] for x in result["citation_origins"]}
        assert len(result["citation_origins"]) == (3 if n == 3 else 4)


def test_manual_memory_catalog(isolated, monkeypatch):
    """三条渠道上的 35 片均可按型号回源，不能在编号、标题或文档内容间错配。"""
    with manual_client(monkeypatch) as c:
        lab = c.app.state.lab
        expected = corpus()
        assert len(expected) == 35
        for channel in ("embedding", "kg", "hyde"):
            for item in ("H1", "D1", "D2", "D3", "D5", "S1", "S2"):
                texts = lab.catalog(item, channel)
                rows = [lab.entry(item, text) for text in texts]
                assert len(rows) == 5
                assert [dict(row, chunk_id=str(row["chunk_id"])) for row in rows] == [
                    row for row in expected if row["item_name"] == item]
                with pytest.raises(ValueError):
                    lab.entry(item, texts[0] + "改")
        assert lab.catalog("D9", "embedding") == []


@pytest.mark.parametrize("origin", [ORIGIN, "http://localhost:18776", ADDRESS + "/", ADDRESS + "0", None])
def test_manual_memory_origin(isolated, monkeypatch, origin):
    with pytest.raises(ValueError, match="^invalid_manual_memory_origin$"):
        candidate(monkeypatch, origin)


@pytest.mark.parametrize("text,code", [
    ("A1 有哪些接口？", "facts"), ("A1 和 B2 有哪些接口？", "facts"),
    (chain("D4").question, "no"), (chain("D2").question.replace("S1 和 S2", "S5 和 S6"), "yes"),
    (chain("D1").question.replace("D1", "D9"), "clarify"), (chain("D1", "1080p 120Hz").question, "unknown"),
])
def test_manual_memory_other(isolated, monkeypatch, text, code):
    with manual_client(monkeypatch) as c:
        result = ask(c, text)
        assert result["outcome"] == code
        if code in ("clarify", "unknown"):
            assert not result.get("citation_origins") and "原片" not in result["answer"]
        if "S5" in text:
            assert "S6" in result["answer"] and result["answer"].count("原片") == 4


@pytest.mark.parametrize("fault", ["missing", "extra", "duplicate", "alias", "title", "body", "item", "copy"])
def test_manual_memory_reject_bad_catalog(monkeypatch, fault):
    from knowledge.test.query import manual_memory_preview as preview

    rows = corpus()
    if fault == "missing":
        rows.pop()
    elif fault == "extra":
        rows.append(rows[0])
    elif fault == "copy":
        rows[0]["content"] = rows[1]["content"]
    else:
        field, value = {
            "duplicate": ("chunk_id", rows[1]["chunk_id"]),
            "alias": ("chunk_id", "0" + rows[1]["chunk_id"]),
            "title": ("title", "# D4 手册"),
            "body": ("content", rows[0]["content"].replace("H1", "D4")),
            "item": ("item_name", "D4"),
        }[fault]
        rows[0][field] = value
    monkeypatch.setattr(preview, "corpus", lambda: rows)
    with pytest.raises(ValueError, match="^invalid_manual_catalog$"):
        preview.ManualLab()


@pytest.mark.parametrize("stream", [True, False])
def test_manual_memory_no_query_switch(isolated, monkeypatch, stream):
    with manual_client(monkeypatch) as c:
        raw = c.post("/query", json={"query": chain("D1", "1080p 60Hz").question, "is_stream": stream,
                                     "read_mode_paragraphs": False, "catalog": "legacy", "scope": "user"})
        assert raw.status_code == 200
        result = raw.json()
        if stream:
            import json
            frames = c.get("/stream/" + result["task_id"]).text
            result = json.loads(frames.split("event: final\ndata: ")[1])
        assert result["outcome"] == "yes" and result["answer"].count("1080p 60Hz") == 4
        assert c.app.state.lab.calls["embedding"] == 4
