"""TEST-348 / SC-348 保守识别。TEST-349 / SC-349 按目标隔离候选。"""
from dataclasses import replace

import pytest

from knowledge.processor.query_process.agent import grading
from knowledge.processor.query_process.agent.graph import AgentGraph, RerankNode, _load
from knowledge.processor.query_process.agent.planning import Step
from knowledge.processor.query_process.agent.routing import DISPLAY_ATTRIBUTES
from knowledge.processor.query_process.retrieval.contracts import EvidencePool
from knowledge.test.query.test_agent_tools import run
from knowledge.test.query.test_evidence_pool import local
from knowledge.test.query.test_grading import NEG, POS, TARGET
from knowledge.test.query.test_manual_scope_rank import _rank, _row


OTHER = POS.replace("75Hz", "60Hz")


@pytest.mark.parametrize("attribute", DISPLAY_ATTRIBUTES)
@pytest.mark.parametrize("mode", ["1080p 60Hz", "720p 75Hz", "1440p 120Hz"])
@pytest.mark.parametrize("verb", ["支持", "不支持"])
def test_explicit_other_mode(attribute, mode, verb):
    goal = TARGET.model_copy(update={"item": "ZZ-09", "attribute": attribute})
    text = f"ZZ-09 在 {mode} 下{verb} {attribute}。"
    assert hasattr(grading, "other_display_mode"), "缺失独立模式适用性判定"
    assert grading.other_display_mode(goal, text)
    assert not grading.other_display_mode(goal.model_copy(update={"condition": mode}), text)


@pytest.mark.parametrize("text", [POS, NEG, OTHER + NEG, NEG + OTHER, OTHER + "该声明已撤销。",
                                  "示例：" + OTHER, OTHER + "\n", OTHER[:-1], OTHER[:-1] + "？",
                                  OTHER.replace("D1", "D10"), OTHER.replace("同时", "单独"),
                                  OTHER.replace("60", "60-75"), OTHER.replace("60", "060"),
                                  OTHER.replace("60Hz", "60赫兹"), OTHER.replace("60", "６０"),
                                  OTHER.replace("60", "6 0"), OTHER.replace("1080p ", ""),
                                  OTHER.replace("1080p", "1080i"), OTHER.replace("支持", "可能支持"),
                                  OTHER.replace("在", "最高可在"), OTHER.replace("60Hz", "60Hz 及以上")])
def test_do_not_drop_unknown_or_same(text):
    assert not grading.other_display_mode(TARGET, text)


@pytest.mark.parametrize("delta", [{"condition": ""}, {"condition": "1080p@75Hz"},
                                   {"condition": "4K"}, {"attribute": "接口"}, {"attribute": "供电"}])
def test_unrelated_goal(delta):
    goal = TARGET.model_copy(update=delta)
    assert not grading.other_display_mode(goal, OTHER.replace(TARGET.attribute, goal.attribute))


def _graph(monkeypatch, **kw):
    graph = AgentGraph(run(), **kw)
    registry = graph.run.authority.registry
    registry.config = replace(registry.config, rrf_max_results=1)
    calls = []

    def record(self, question, docs):
        calls.append((question, [doc["chunk_id"] for doc in docs]))
        return docs, ""

    monkeypatch.setattr(RerankNode, "rank_task", record)
    return graph, calls


def _doc(key, text, rank=1):
    return local(key, text, rank=rank, item_name="D1", snapshot="v3")


@pytest.mark.parametrize("enabled", [None, False, True])
@pytest.mark.parametrize("text", [NEG, POS])
def test_keep_only_applicable_slot(isolated, monkeypatch, enabled, text):
    options = {} if enabled is None else {"filter_display_modes": enabled}
    graph, calls = _graph(monkeypatch, **options)
    before = [_row(graph, _doc(123, OTHER), _doc(456, text, 2))]
    table, fact = _rank(graph, before)
    assert calls[0][1] == (["456"] if enabled else ["123"])
    assert table["a"]["fused"][0]["contributions"]["embedding"]["rank"] == (2 if enabled else 1)
    expected = "refutes" if text == NEG else "supports"
    assert fact.status == (expected if enabled else "missing")


@pytest.mark.parametrize("bad", [None, 1, 0, "false", [], {}])
def test_strict_flag(isolated, bad):
    with pytest.raises(ValueError, match="invalid_display_filter"):
        AgentGraph(run(), filter_display_modes=bad)


def test_empty_then_retrieve_then_conflict(isolated, monkeypatch):
    graph, calls = _graph(monkeypatch, filter_display_modes=True)
    rows = [_row(graph, _doc(123, OTHER))]
    first, fact = _rank(graph, rows)
    assert not calls and not first and fact.status == "missing"
    rows.append(_row(graph, _doc(124, NEG), turn=2))
    second, fact = _rank(graph, rows, first)
    assert len(calls) == 1 and calls[0][1] == ["124"] and fact.status == "refutes"
    assert list(second["a"]["fused"][0]["contributions"]) == ["hyde"]
    rows.append(_row(graph, _doc(124, OTHER), turn=3))
    last, fact = _rank(graph, rows, second)
    assert not last and fact.unavailable and not fact.citations and len(calls) == 1


@pytest.mark.parametrize("reverse", [False, True])
def test_shared_doc_per_goal_and_round(isolated, monkeypatch, reverse):
    graph, calls = _graph(monkeypatch, filter_display_modes=True)
    first, second = _doc(123, OTHER), _doc(124, NEG, 2)
    rows = [_row(graph, first, second, task=task) for task in ("a", "b")]
    steps = {"a": Step(key="a", goal="dock"), "b": Step(key="b", goal="other")}
    goals = {"dock": TARGET, "other": TARGET.model_copy(update={"key": "other", "condition": "1080p 60Hz"})}
    state = graph.rank(rows[::-1] if reverse else rows, steps, goals)
    assert [ids for _, ids in calls] == [["124"], ["123"]]
    assert len(state["pool"]["hits"]) == 4 and len(state["pool"]["evidence"]) == 2
    replay = graph.rank(rows, steps, goals, state["rankings"])
    assert replay == state and len(calls) == 2
    pool = _load(EvidencePool, state["pool"])
    assert [pool.evidence[table["selected"][0]].content for table in state["rankings"].values()] == [NEG, OTHER]
