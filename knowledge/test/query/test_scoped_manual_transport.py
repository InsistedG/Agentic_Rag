"""SPEC-142 · 以含首句上下文的指定模式原片更正接法。"""
import pytest

from knowledge.api.session_workbench import create_session_workbench
from knowledge.test.query.decision_samples import DecisionLab, chain, chapters
from knowledge.test.query.test_catalog_session_http import focus, submit_result
from knowledge.test.query.test_display_manual_heading import _chunk
from knowledge.test.query.test_query_delivery import browser
from knowledge.test.query.test_universal_display_delivery import setup_query


@pytest.mark.parametrize("stream", [True, False])
@pytest.mark.parametrize("dock", ["D1", "D2"])
@pytest.mark.parametrize("template,blocked", [
    ("{}。", True), ("以下示例。{}。", False), ("注意：{}。", True), ("{}。上述说明已撤回。", False),
    ("{}吗？", False), ("以下示例。示例结束。{}。", True), ("假设。{}。", False),
    ("能用吗？答：{}。", True), ("仅限海外版\n{}。", False), ("并非\n{}。", False),
    ("{}\n吗？", False), ("{}\n，仅限海外版。", False),
])
def test_revision_scope(controls, monkeypatch, stream, dock, template, blocked):
    """SC-458 / TEST-458 · 先记住另一接法，然后更正，原文与标题绑定到同一命中。"""
    verb = "支持" if dock == "D1" else "不支持"
    claim = f"{dock} 在 1080p@75Hz 下{verb} HDMI 与 VGA 同时输出"
    body = template.format(claim)
    doc = _chunk(dock, body)
    raw = doc["content"]
    query, lab = setup_query(monkeypatch, dock, raw)

    def entry(name, text):
        record = DecisionLab.entry(name, text)
        if text == raw:
            record["title"] = doc["title"]
        return record

    lab.entry = entry
    with browser(create_session_workbench(query=query, show_origins=True)) as c:
        other = "D1" if dock == "D2" else "D2"
        sid, _ = submit_result(c, chain(other).question, not stream)
        assert focus(c, sid).json()["target"]["item"] == other
        _, row = submit_result(c, "更正为 " + dock, stream, sid)
        expected = "unknown" if blocked else ("no" if dock == "D1" else "yes")
        assert row["outcome"] == expected
        assert row["done_list"].count("定向补查 1") == int(blocked)
        assert claim not in str(row) and str(entry(dock, raw)["chunk_id"]) not in str(row)
        items = set(chain(dock).items) - ({dock} if blocked else set())
        assert len(row["citation_origins"]) == row["answer"].count(" · 原片 ") == len(items)
        assert {ref["item"] for ref in row["citation_origins"]} == items
        for ref in row["citation_origins"]:
            name = ref["item"]
            text, = chapters(name, "embedding")
            assert text in row["answer"] and ref["chunk_id"] == str(entry(name, text)["chunk_id"])
        target = focus(c, sid).json()["target"]
        _, again = submit_result(c, "再查一下", not stream, sid)
        if blocked:
            assert target is None and again["outcome"] == "clarify" and "citation_origins" not in again
            assert lab.calls["embedding"] == 8
        else:
            assert target["item"] == dock and again["answer"] == row["answer"]
            assert lab.calls["embedding"] == 12
