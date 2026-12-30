"""本次查询可见原片的最小来源投影。"""
import json
from copy import deepcopy
from dataclasses import replace

import pytest

from knowledge.processor.query_process.agent.graph import _load
from knowledge.processor.query_process.agent.service import DecisionService
from knowledge.processor.query_process.retrieval.contracts import ToolResult
from knowledge.processor.query_process.retrieval.evidence import build_pool
from knowledge.test.query.agent_samples import SamplePlanner
from knowledge.test.query.decision_samples import DecisionLab, resolve_decision
from knowledge.test.query.memory_samples import preview_chapters, resolve_preview
from knowledge.test.query.test_agent_tools import run


QUESTION = "H1 通过 D2 同时连接 S5 和 S6，1080p 75Hz 可行吗？"


@pytest.fixture
def lab(isolated, monkeypatch):
    sample = DecisionLab(preview_chapters)
    sample.install(monkeypatch)
    return sample


def test_citation_origin_trace_three_rounds(lab):
    """TEST-199 / SC-199 由本次实际命中绑定原片，不按检索总轮数或正文顺序推测。"""
    intent = resolve_preview(QUESTION)
    base = DecisionService(run(), SamplePlanner()).respond(intent)
    assert base.code == "yes" and base.rounds == 2 and len(base.citations) == 4
    assert base.citation_origins == ()
    service = DecisionService(run(), SamplePlanner(), collect_origins=True)
    answer = service.respond(intent)
    assert answer.text == base.text and answer.attempts == base.attempts
    rows = {o.item: o.model_dump(mode="json") for o in answer.citation_origins}
    assert len(rows) == len(answer.citation_origins) == 4
    for item, channel, turn in [
        ("H1", "embedding", 1), ("D2", "embedding", 1), ("S5", "hyde", 2), ("S6", "kg", 3),
    ]:
        sentence, = lab.catalog(item, channel)
        cid = str(lab.entry(item, sentence)["chunk_id"])
        assert rows[item] == {"item": item, "chunk_id": cid, "hits": [{"channel": channel, "round": turn}]}
        assert f"〔{item} · 原片 {cid}〕" in answer.text


@pytest.mark.parametrize("switch", [False, None, 1, "true"])
def test_explicit_opt_in_only(lab, switch):
    out = DecisionService(run(), SamplePlanner(), collect_origins=switch).respond(resolve_decision("A1 有哪些接口？"))
    assert out.code == "facts" and out.citations and out.citation_origins == ()


@pytest.mark.parametrize("question,allowance", [
    ("你好", 4096), ("B系列", 4096), ("C1 有哪些接口？", 4096), ("T1 有哪些接口？", 4096),
    (QUESTION, 1), (QUESTION, 900),
])
def test_no_reviewed_reference_no_origin(lab, question, allowance):
    service = DecisionService(run(), SamplePlanner(), allowance=allowance, collect_origins=True)
    out = service.respond(resolve_preview(question))
    assert not out.citations and out.citation_origins == ()


@pytest.mark.parametrize("cid", [-(2 ** 63), 2 ** 63 - 1, 0])
def test_duplicate_hits_and_exact_signed_id(lab, monkeypatch, cid):
    entry = lab.entry
    monkeypatch.setattr(lab, "entry", lambda item, text: dict(entry(item, text), chunk_id=cid))
    monkeypatch.setattr(lab, "catalog", lambda item, tool: preview_chapters(item, tool) * 2)
    result = DecisionService(run(), SamplePlanner(), collect_origins=True).respond(resolve_decision("A1 有哪些接口？"))
    assert result.code == "facts"
    origin, = result.citation_origins
    assert origin.model_dump(mode="json") == {
        "item": "A1", "chunk_id": str(cid), "hits": [{"channel": "embedding", "round": 1}],
    }


@pytest.mark.parametrize("first_owner", ["D4", ""])
def test_same_source_distinct_rounds_require_actual_owner(lab, monkeypatch, first_owner):
    service = DecisionService(run(), SamplePlanner(), collect_origins=True)
    intent = resolve_decision("H1 通过 D4 同时连接 S1 和 S2，1080p 75Hz 可行吗？")
    outcome = service.controller.invoke(intent)
    state = outcome.state
    # 回放同一片被两个渠道找到的结算状态。缺失归属的那次不能借用后续补齐的型号。
    second, = state["increments"]
    extra, = deepcopy(second["rows"]["t1"]["candidates"])
    extra.update(rank=2, item_name=first_owner)
    state["rows"]["t1"]["candidates"].append(extra)
    rows = [_load(ToolResult, row) for part in (state, second) for row in part["rows"].values()]
    state["pool"] = build_pool(service.run.request, rows).model_dump(mode="json")
    monkeypatch.setattr(service.controller, "invoke", lambda _: outcome)
    answer = service.respond(intent)
    assert answer.code == "no" and len(answer.citation_origins) == 4
    dock, = [origin for origin in answer.citation_origins if origin.item == "D4"]
    expected = [{"channel": "hyde", "round": 2}]
    if first_owner:
        expected.insert(0, {"channel": "embedding", "round": 1})
    assert dock.model_dump(mode="json")["hits"] == expected


def test_only_selected_channels_each_once(lab):
    class Planner(SamplePlanner):
        def invoke(self, messages):
            response = super().invoke(messages)
            plan = json.loads(response.content)
            plan["steps"].extend([{"goal": "g2", "key": "a", "tool": "kg"},
                                  {"goal": "g2", "key": "b", "tool": "hyde"}])
            response.content = json.dumps(plan)
            return response

    service = DecisionService(run(), Planner(), collect_origins=True)
    out = service.respond(resolve_decision("H1 通过 D2 同时连接 S1 和 S2，1080p 75Hz 可行吗？"))
    assert out.code == "yes" and out.attempts == 6
    assert len(out.citation_origins) == 4
    dock, = [origin for origin in out.citation_origins if origin.item == "D2"]
    assert dock.model_dump(mode="json")["hits"] == [
        {"channel": channel, "round": 1} for channel in ("embedding", "hyde", "kg")
    ]
    assert all(len(o.hits) == 1 for o in out.citation_origins if o != dock)


def test_partial_context_only_retained_references(lab):
    service = DecisionService(run(), SamplePlanner(), allowance=900, collect_origins=True)
    # 只有独立反证的否决可以省略其他目标。肯定结论在同一预算下必须保守退出。
    answer = service.respond(resolve_preview(QUESTION.replace("D2", "D1")))
    assert answer.code == "no"
    assert 0 < len(answer.citations) < 4
    assert {c.chunk_id for c in answer.citations} == {o.chunk_id for o in answer.citation_origins}


@pytest.mark.parametrize("failure", [
    "hit", "digest", "scope", "snapshot", "owner", "plan", "success", "receipt",
    "raw_content", "position", "selected", "incomplete", "increments", "task", "late_round",
    "target", "unknown_selected", "wrong_grant",
])
def test_invalid_binding_hides_whole_group(lab, monkeypatch, failure):
    service = DecisionService(run(), SamplePlanner(), collect_origins=True)
    intent = resolve_preview(QUESTION)
    outcome = service.controller.invoke(intent)
    assert outcome.stop == "yes"
    state = outcome.state
    last = state["increments"][-1]
    hit = next(h for h in state["pool"]["hits"] if h["round"] == 3)
    row = last["rows"][hit["task"]]
    if failure == "hit":
        hit["channel"] = "web"
    elif failure == "digest":
        hit["digest"] = "bad"
    elif failure == "scope":
        state["pool"]["run_ref"] = "other"
    elif failure == "snapshot":
        state["pool"]["evidence"][hit["key"]]["snapshot"] = "old"
    elif failure == "owner":
        row["candidates"][0]["item_name"] = "S1"
    elif failure == "plan":
        last["plan"]["steps"][0]["goal"] = "g1"
    elif failure == "success":
        row["attempt"]["status"] = "timeout"
    elif failure == "receipt":
        outcome = replace(outcome, attempts=outcome.attempts[:-1])
    elif failure == "raw_content":
        row["candidates"][0]["content"] = "unrelated"
    elif failure == "position":
        grade = outcome.grades[-1]
        clip, = grade.citations
        bad = grade.model_copy(update={"citations": (clip.model_copy(update={"start": 1}),)})
        outcome = replace(outcome, grades=(*outcome.grades[:-1], bad))
    elif failure == "selected":
        state["rankings"][hit["task"]]["selected"] = []
    elif failure == "incomplete":
        del state["pool"]["hits"]
    elif failure == "increments":
        state["increments"] = []
    elif failure == "task":
        row["attempt"]["task"] = "t0"
    elif failure == "late_round":
        outcome = replace(outcome, rounds=1)
    elif failure == "target":
        grade = outcome.grades[-1]
        bad = grade.model_copy(update={"goal": grade.goal.model_copy(update={"item": "S9"})})
        outcome = replace(outcome, grades=(*outcome.grades[:-1], bad))
    elif failure == "unknown_selected":
        state["rankings"][hit["task"]]["selected"].append("unknown")
    elif failure == "wrong_grant":
        row["attempt"]["attempt"] = hit["attempt"] = "foreign"
        receipt = outcome.attempts[-1].model_copy(update={"attempt": "foreign"})
        outcome = replace(outcome, attempts=(*outcome.attempts[:-1], receipt))
    monkeypatch.setattr(service.controller, "invoke", lambda _: outcome)
    answer = service.respond(intent)
    assert answer.code == "yes" and len(answer.citations) == 4
    assert answer.citation_origins == ()
