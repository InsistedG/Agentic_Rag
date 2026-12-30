"""SPEC-141 · Markdown 原片经候选图交付及会话重查。"""
import pytest

from knowledge.api.session_workbench import create_session_workbench
from knowledge.test.query.decision_samples import DecisionLab, chain, chapters
from knowledge.test.query.test_agent_query_service import _build
from knowledge.test.query.test_catalog_session_http import focus, submit_result
from knowledge.test.query.test_display_manual_heading import _chunk
from knowledge.test.query.test_query_delivery import browser
from knowledge.test.query.test_universal_display_delivery import NOTES, setup_query


@pytest.mark.parametrize("stream", [True, False])
@pytest.mark.parametrize("enabled", [True, False])
@pytest.mark.parametrize("dock,item,expected", [
    ("D1", "D1", "unknown"), ("D2", "D2", "unknown"),
    ("D1", "S1", "no"), ("D2", "S1", "unknown"),
])
@pytest.mark.parametrize("withdrawn", [False, True])
def test_bound_manual(controls, monkeypatch, stream, enabled, dock, item, expected, withdrawn):
    """SC-455 / TEST-455 · 规范标题处理不能改变结论或给未决接法续问资格。"""
    body = NOTES[item] + ("上述说明已撤回。" if withdrawn else "")
    chunk = _chunk(item, body)
    raw = chunk["content"]
    query, lab = setup_query(monkeypatch, item, raw)

    def entry(name, text):
        record = DecisionLab.entry(name, text)
        if text == raw:
            record["title"] = chunk["title"]
        return record

    lab.entry = entry
    if enabled:
        query = _build(catalog=query.catalog, read_mode_paragraphs=True)
    with browser(create_session_workbench(query=query, show_origins=True)) as c:
        intent = chain(dock)
        sid, row = submit_result(c, intent.question, stream)
        code = ("no" if dock == "D1" else "yes") if withdrawn else expected
        assert row["outcome"] == code
        assert row["done_list"].count("定向补查 1") == int(code == "unknown")
        assert str(entry(item, raw)["chunk_id"]) not in str(row) and body not in str(row)
        known = set(intent.items) - (set() if withdrawn else {item})
        assert {c["item"] for c in row["citation_origins"]} == known
        assert len(row["citation_origins"]) == row["answer"].count(" · 原片 ") == len(known)
        for name in known:
            assert chapters(name, "embedding")[0] in row["answer"]
        target = focus(c, sid).json()["target"]
        _, again = submit_result(c, "再查一下", not stream, sid)
        if withdrawn:
            assert target["item"] == dock and again["answer"] == row["answer"]
            assert lab.calls["embedding"] == 8
            _, forget = submit_result(c, "忘记设备", stream, sid)
            assert forget["outcome"] == "forgotten" and focus(c, sid).json()["target"] is None
        else:
            assert target is None and again["outcome"] == "clarify" and "citation_origins" not in again
            assert lab.calls["embedding"] == 4
