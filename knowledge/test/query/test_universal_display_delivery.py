"""SPEC-138 · 在目录会话、双方案和独立反证中检查适用范围。"""
import pytest

from knowledge.api.query_access import session_for
from knowledge.api.session_workbench import create_session_workbench
from knowledge.processor.query_process.agent.catalog import B1Catalog
from knowledge.services.display_comparison_service import DisplayComparisonService
from knowledge.test.query.decision_samples import DecisionLab, chain, chapters
from knowledge.test.query.test_agent_query_service import _build
from knowledge.test.query.test_catalog_session_http import focus, submit_result
from knowledge.test.query.test_catalog_session_query import request
from knowledge.test.query.test_query_delivery import browser


NOTES = {
    "D1": "在任何分辨率和刷新率下，D1 的 HDMI 和 VGA 均可以同时工作。",
    "D2": "D2 在所有显示模式下 HDMI 和 VGA 不能同时工作。",
    "S1": "S1 在所有显示模式下均不支持 VGA 输入。",
}


def setup_query(monkeypatch, item, note):
    def catalog(name, tool):
        original = chapters(name, tool)
        return original + [note] if item == name and tool == "embedding" else original

    lab = DecisionLab(catalog)
    lab.install(monkeypatch)
    book = B1Catalog(layouts=(chain("D1").items, chain("D2").items))
    return _build(catalog=book), lab


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("dock,code", [("D1", "no"), ("D2", "yes")])
@pytest.mark.parametrize("case", ["universal", "withdrawn", "example", "unscoped", "foreign", "question"])
def test_catalog_confirmation(controls, monkeypatch, dock, code, stream, case):
    """TEST-446 / SC-446 · 额外说明仅首轮命中，补查不能洗掉异议或泄露原片。"""
    note = NOTES[dock]
    if case == "withdrawn":
        note += "上述说明已撤回。"
    elif case == "example":
        note = "以下示例。" + note
    elif case == "unscoped":
        note = note.replace("在所有显示模式下", "").replace("在任何分辨率和刷新率下，", "")
    elif case == "foreign":
        note = note.replace("在", "在海外版")
    elif case == "question":
        note = note[:-1] + "吗？"
    query, lab = setup_query(monkeypatch, dock, note)
    with browser(create_session_workbench(query=query, show_origins=True)) as c:
        intent = chain(dock)
        sid, row = submit_result(c, intent.question, stream)
        blocked = case == "universal"
        assert row["outcome"] == ("unknown" if blocked else code)
        assert row["done_list"].count("定向补查 1") == int(blocked)
        assert lab.calls["embedding"] == 4 and lab.calls["hyde"] == int(blocked)
        assert note not in str(row) and str(lab.entry(dock, note)["chunk_id"]) not in str(row)
        expected = set(intent.items) - ({dock} if blocked else set())
        assert len(row["citation_origins"]) == row["answer"].count(" · 原片 ") == len(expected)
        assert {source["item"] for source in row["citation_origins"]} == expected
        for source in row["citation_origins"]:
            name = source["item"]
            text, = chapters(name, "embedding")
            assert text in row["answer"] and source["chunk_id"] == str(lab.entry(name, text)["chunk_id"])
        target = focus(c, sid).json()["target"]
        _, again = submit_result(c, "再查一下", not stream, sid)
        if blocked:
            assert target is None and again["outcome"] == "clarify" and "citation_origins" not in again
            assert lab.calls["embedding"] == 4
        else:
            assert target["item"] == dock and again["answer"] == row["answer"]
            assert lab.calls["embedding"] == 8


@pytest.mark.parametrize("a,b", [("D1", "D2"), ("D2", "D1")])
@pytest.mark.parametrize("item", ["D1", "D2", "S1"])
def test_swap_and_independent_refutation(controls, monkeypatch, a, b, item):
    """TEST-446 / SC-446 · 共享显示器缺证不抹去扩展坞的明确反证，左右方案隔离。"""
    query, lab = setup_query(monkeypatch, item, NOTES[item])
    service = DisplayComparisonService(query)
    text = "对比：" + chain(a).question + "；" + chain(b).question
    with request(session_for("a", None), text, service) as state:
        pair = service.compare(state, collect_origins=True)
    assert pair.status == "compared" and len(pair.rows) == 2
    for dock, side in zip((a, b), pair.rows, strict=True):
        assert side.items == chain(dock).items
        out = side.outcome
        independent = dock == "D1" and item != "D1"
        code = "no" if independent else ("unknown" if item in side.items else "yes")
        assert out.code == code and out.rounds == int(code == "unknown")
        assert out.attempts == 4 + out.rounds
        assert {r.item for r in out.citation_origins} == set(side.items) - {item}
        assert len(out.citations) == len(out.citation_origins) == 4 - int(item in side.items)
        assert NOTES[item] not in out.text and str(lab.entry(item, NOTES[item])["chunk_id"]) not in out.text
        if independent:
            assert chapters("D1", "embedding")[0] in out.text
    assert lab.calls["embedding"] == 8 and lab.calls["hyde"] == 1
