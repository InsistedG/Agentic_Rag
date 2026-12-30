"""TEST-239 / SC-239 排名只消耗适用的命中，完整证据池仍交给评分器复核。"""
from dataclasses import replace

import pytest

from knowledge.processor.query_process.agent.grading import grade
from knowledge.processor.query_process.agent.graph import AgentGraph, RerankNode, _load
from knowledge.processor.query_process.agent.planning import Step
from knowledge.processor.query_process.retrieval.contracts import EvidencePool
from knowledge.processor.query_process.retrieval.evidence import build_pool
from knowledge.test.query.test_agent_tools import run
from knowledge.test.query.test_evidence_pool import local, result
from knowledge.test.query.test_grading import NEG, POS, TARGET, source


@pytest.fixture
def slot(isolated, monkeypatch):
    graph = AgentGraph(run())
    registry = graph.run.authority.registry
    registry.config = replace(registry.config, rrf_max_results=1)
    seen = []

    def record(self, question, docs):
        seen.append([d["chunk_id"] for d in docs])
        return docs, ""

    monkeypatch.setattr(RerankNode, "rank_task", record)
    return graph, seen


def _row(graph, *docs, task="a", turn=1):
    return result(("embedding", "hyde", "kg")[turn - 1], *docs, task=task, turn=turn,
                  run=graph.run.request.run_ref)


def _rank(graph, rows, previous=None):
    intent, plan = source(POS)[:2]
    output = graph.rank(rows, {"a": plan.steps[0]}, {"dock": TARGET}, previous)
    assert output["pool"] == build_pool(graph.run.request, rows).model_dump(mode="json")
    assert output["usage"]["attempts"] == len(rows)
    pool = _load(EvidencePool, output["pool"])
    scored, = grade(intent, plan, pool, output["rankings"], graph.run.request)
    return output["rankings"], scored


@pytest.mark.parametrize("invalid", [
    {"snapshot": "other"}, {"version": "old"}, {"item_name": ""},
    {"item_name": "D10"}, {"title": "已作废"}, {"snapshot": "v3 "},
])
@pytest.mark.parametrize("valid", [True, False])
@pytest.mark.parametrize("positive", [True, False])
def test_manual_scope_rank_slot(slot, invalid, valid, positive):
    graph, seen = slot
    older, current = (NEG, POS) if positive else (POS, NEG)
    docs = [local(123, older, **{"item_name": "D1", **invalid})]
    if valid:
        docs.append(local(124, current, rank=2, item_name="D1", snapshot=graph.run.request.snapshot))
    rankings, scored = _rank(graph, [_row(graph, *docs)])
    assert seen == ([["124"]] if valid else [])
    if valid:
        fused, = rankings["a"]["fused"]
        assert fused["contributions"]["embedding"]["rank"] == 2
        assert scored.status == ("supports" if positive else "refutes")
        assert [x.chunk_id for x in scored.citations] == ["124"]
    else:
        assert not rankings and scored.status == "missing" and not scored.citations


@pytest.mark.parametrize("delta", [{"version": "unbound"}, {"snapshot": "other"}])
def test_manual_scope_rank_same_id(slot, delta):
    graph, seen = slot
    rows = [_row(graph, local(123, NEG, item_name="D1", **delta))]
    before, g = _rank(graph, rows)
    assert not seen and not before and g.status == "missing"
    rows.append(_row(graph, local(123, POS, item_name="D1", rank=3), turn=2))
    after, g = _rank(graph, rows, before)
    assert seen == [["123"]] and g.status == "supports"
    assert list(after["a"]["fused"][0]["contributions"]) == ["hyde"]
    rows.append(_row(graph, local(123, NEG, item_name="D1", **delta), turn=3))
    replay, g = _rank(graph, rows, after)
    assert seen == [["123"]] and replay == after and g.status == "supports"


@pytest.mark.parametrize("reverse", [True, False])
def test_manual_scope_rank_per_hit(slot, reverse):
    graph, seen = slot
    shared = local(111, POS, item_name="D1")
    right = local(222, POS.replace("D1", "D2"), item_name="D2", rank=2)
    rows = [_row(graph, shared), _row(graph, shared, right, task="b")]
    steps = {"a": Step(key="a", goal="dock"), "b": Step(key="b", goal="second")}
    goals = {"dock": TARGET, "second": TARGET.model_copy(update={"item": "D2", "key": "second"})}
    state = graph.rank(rows[::-1] if reverse else rows, steps, goals)
    assert seen == [["111"], ["222"]]
    assert len(state["pool"]["hits"]) == 3 and len(state["pool"]["evidence"]) == 2
    assert state["rankings"]["a"]["selected"] != state["rankings"]["b"]["selected"]


@pytest.mark.parametrize("changed", [{"item_name": "D2"}, {"content": NEG}, {"title": "已作废"}])
def test_manual_scope_rank_invalidate(slot, changed):
    graph, seen = slot
    old = local(123, POS, item_name="D1")
    rows = [_row(graph, old, local(124, POS, item_name="D1", rank=2))]
    initial, g = _rank(graph, rows)
    assert seen == [["123"]] and g.status == "supports"
    rows.append(_row(graph, old.model_copy(update=changed), turn=2))
    final, g = _rank(graph, rows, initial)
    assert seen == [["123"], ["124"]] and initial != final
    if "title" in changed:
        assert g.status == "supports"
    else:
        assert g.unavailable and not g.citations


def test_manual_scope_rank_dissent(slot):
    graph, seen = slot
    rows = [_row(graph, local(123, POS, item_name="D1"), local(124, NEG, item_name="D1", rank=2))]
    _, g = _rank(graph, rows)
    assert seen == [["123"]] and g.status == "missing" and not g.citations


def test_manual_scope_rank_shadow(slot):
    graph, seen = slot
    graph.run.request = graph.run.request.model_copy(update={"snapshot": ""})
    _, g = _rank(graph, [_row(graph, local(123, POS, item_name="D1"))])
    assert seen == [["123"]] and g.status == "missing" and not g.citations


@pytest.mark.parametrize("layout", ["same", "later", "other_task", "unrelated"])
def test_manual_scope_rank_blank_owner(slot, layout):
    """TEST-239 / SC-239 同键其他命中可补充原片信息，不能把空归属的票算给当前任务。"""
    graph, seen = slot
    blank = local(101, "D1 HDMI。", rank=1, item_name="")
    valid = local(102, POS, rank=2, item_name="D1")
    bound = blank.model_copy(update={"item_name": "D1", "rank": 3})
    if layout == "same":
        rows = [_row(graph, blank, valid, bound)]
    elif layout == "later":
        rows = [_row(graph, blank), _row(graph, valid, bound, turn=2)]
    elif layout == "unrelated":
        rows = [_row(graph, blank, valid), _row(graph, bound.model_copy(update={"rank": 1}), turn=2)]
    else:
        rows = [_row(graph, blank, valid), _row(graph, bound, task="b")]
        steps = {key: Step(key=key, goal="dock") for key in ("a", "b")}
        state = graph.rank(rows, steps, {"dock": TARGET})
        assert seen == [["102"], ["101"]] and len(state["pool"]["hits"]) == 3
        return
    rankings, g = _rank(graph, rows)
    if layout == "unrelated":
        # HyDE 独立命中的原片仍可候选，只能有一个渠道贡献。
        assert all(len(hit["contributions"]) == 1 for hit in rankings["a"]["fused"])
    else:
        assert seen == [["102"]] and g.status == "supports"


@pytest.mark.parametrize("owner", ["", None, "A1"])
def test_manual_scope_rank_service(slot, monkeypatch, owner):
    """TEST-239 / SC-239 两个同目标任务中，未选中命中不能借出归属制造肯定。"""
    import json

    from knowledge.processor.query_process.agent.service import DecisionService
    from knowledge.test.query.agent_samples import SamplePlanner
    from knowledge.test.query.decision_samples import chapters, resolve_decision

    class Planner(SamplePlanner):
        def invoke(self, messages):
            data = super().invoke(messages)
            plan = json.loads(data.content)
            plan["steps"].append({"goal": "g1", "key": "t2", "tool": "hyde"})
            data.content = json.dumps(plan)
            return data

    graph, _ = slot
    first = local(101, chapters("A1", "embedding")[0], item_name=owner or "")
    other = local(103, chapters("B2", "embedding")[0], item_name="B2")
    same = first.model_copy(update={"item_name": "A1", "rank": 2})
    rows = {"t0": [first] if owner is not None else [], "t1": [other],
            "t2": [local(102, "A1 HDMI。", item_name="A1"), same]}

    def perform(step, goal, turn):
        return result(step.tool, *rows[step.key], task=step.key, turn=turn,
                      attempt=f"{step.tool}-{turn}", run=graph.run.request.run_ref)

    monkeypatch.setattr(graph.run, "perform", perform)
    service = DecisionService(graph.run, Planner(), rounds=0, collect_origins=True)
    answer = service.respond(resolve_decision("对比 A1 和 B2 的接口"))
    expected = {"103", "101"} if owner else {"103"}
    assert answer.code == ("facts" if owner else "unknown") and answer.eligible is bool(owner)
    assert {c.chunk_id for c in answer.citations} == expected
    assert {origin.chunk_id for origin in answer.citation_origins} == expected
    assert all([(h.channel, h.round) for h in o.hits] == [("embedding", 1)] for o in answer.citation_origins)
