"""SC-196 无效章节仍有审计命中，不占候选窗口或进入裁判。"""
from dataclasses import replace

import pytest

from knowledge.processor.query_process.agent.grading import grade
from knowledge.processor.query_process.agent.graph import AgentGraph, RerankNode
from knowledge.test.query.test_agent_tools import run
from knowledge.test.query.test_evidence_pool import local, result
from knowledge.test.query.test_grading import Judge, NEG, POS, TARGET, UNCLEAR, source


def _with_title(title, *sentences, visible=True):
    args = source(*sentences)
    docs, selected = args[2].evidence, args[3]["a"]["selected"]
    key = selected[-1]
    docs[key] = docs[key].model_copy(update={"title": title})
    if not visible:
        selected.pop()
    return args


@pytest.mark.parametrize("title", ["D1 模拟手册（已作废）", "错误示例", "【已撤回】输出说明"])
@pytest.mark.parametrize("sentence", [POS, NEG, UNCLEAR])
def test_manual_title_grade_exclude(title, sentence):
    """TEST-196 / SC-196 即使带有已选标记，原片也不得用于正反证明或语义判断。"""
    judge = Judge()
    g, = grade(*_with_title(title, sentence), judge=judge)
    assert not judge.seen
    assert g.status == "missing" and not g.unavailable and not g.citations


@pytest.mark.parametrize("visible", [True, False])
@pytest.mark.parametrize("other", [NEG, "注意：" + NEG, UNCLEAR.replace("可实现", "无法实现")])
def test_manual_title_grade_independent(visible, other):
    """TEST-196 / SC-196 同一型号下独立有效的原片可保留，已排除的资料不制造异议。"""
    judge = Judge(polarity="refutes")
    g, = grade(*_with_title("错误示例", POS, other, visible=visible), judge=judge)
    assert not judge.seen and g.status == "supports"
    assert [c.text for c in g.citations] == [POS]


@pytest.mark.parametrize("title", ["", "D1（未作废）", "作废记录的处理方式", "D1 兼容性"])
def test_manual_title_grade_ordinary(title):
    """TEST-196 / SC-196 不以关键词粗滤普通标题，不将题头本身当作支持证据。"""
    assert grade(*_with_title(title, NEG))[0].status == "refutes"
    assert grade(*_with_title(POS, "接口外观。"))[0].status == "missing"


@pytest.mark.parametrize("remaining", [False, True])
def test_manual_title_grade_rank(isolated, monkeypatch, remaining):
    """TEST-196 / SC-196 单槽截断前排除作废高位片，保留原始两轮命中，不能沿用旧排名。"""
    graph = AgentGraph(run())
    registry = graph.run.authority.registry
    registry.config = replace(registry.config, rrf_max_results=1)
    seen = []

    def rank(self, question, rows):
        seen.append([d["chunk_id"] for d in rows])
        return rows, ""

    monkeypatch.setattr(RerankNode, "rank_task", rank)
    rows = []
    steps = {"a": source(POS)[1].steps[0]}
    old = local(123, NEG, item_name="D1", title="D1 模拟手册")
    good = local(124, POS, item_name="D1", title="D1 接口说明", rank=2)
    candidates = [old, good] if remaining else [old]
    rows.append(result("embedding", *candidates, task="a", run=graph.run.request.run_ref))
    initial = graph.rank(rows, steps, {"dock": TARGET})
    assert seen == [["123"]]
    withdrawn = old.model_copy(update={"title": "D1 模拟手册（已作废）"})
    rows.append(result("hyde", withdrawn, task="a", turn=2, run=graph.run.request.run_ref))
    final = graph.rank(rows, steps, {"dock": TARGET}, initial["rankings"])
    assert seen == ([["123"], ["124"]] if remaining else [["123"]])
    assert final["usage"]["attempts"] == 2
    assert len(final["pool"]["hits"]) == len(candidates) + 1
    actual = final["rankings"].get("a", {}).get("selected", [])
    assert [final["pool"]["evidence"][key]["chunk_id"] for key in actual] == (["124"] if remaining else [])


def test_manual_title_grade_empty_rank(isolated, monkeypatch):
    """TEST-196 / SC-196 本轮只有作废资料时不送重排，工具计数和可追溯命中保留。"""
    graph = AgentGraph(run())
    calls = []
    monkeypatch.setattr(RerankNode, "rank_task", lambda *args: (calls.append(1) or [], ""))
    old = local(123, UNCLEAR, item_name="D1", title="错误示例")
    row = result("embedding", old, task="a", run=graph.run.request.run_ref)
    state = graph.rank([row], {"a": source(POS)[1].steps[0]}, {"dock": TARGET})
    assert calls == []
    assert not state["rankings"] and state["usage"]["attempts"] == 1
    assert len(state["pool"]["hits"]) == len(state["pool"]["evidence"]) == 1
