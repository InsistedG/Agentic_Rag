"""TEST-299 / SC-299 表格异议必须经真实 Controller 和两种工作台传输核对。"""
from dataclasses import replace
import json

import pytest

from knowledge.processor.query_process.agent.controller import Controller
from knowledge.processor.query_process.nodes.rerank import RerankNode
from knowledge.test.query import bge_delivery
from knowledge.test.query.bge_cases import cases, gold
from knowledge.test.query.bge_tables import table_corpus
from knowledge.test.query.test_bge_replay import inputs


@pytest.fixture
def sample(inputs):
    base, queries, model = inputs
    docs = table_corpus()
    for doc, row in zip(docs, base, strict=True):
        doc.update(dense_vector=row["dense_vector"], sparse_vector=row["sparse_vector"])
    for q in list(queries):
        item = q.split()[0]
        if item in ("A1", "B2", "D1", "D2", "D3"):
            statement = "提供接口说明。" if item in ("A1", "B2") else "配有 HDMI 和 VGA 接口。"
            queries[f"{q} {item} {statement}"] = {"dense": [0., 1.], "sparse": {4: 1.}}
    assert len(queries) == 14

    def prepare(*, keep=True, lose=None):
        scores = {}
        for i, doc in enumerate(docs):
            value = [.01, .96, .02, .94, .97][i % 5]
            if "file_title" in doc:
                value = .99 if keep else .001
            if doc["item_name"] == lose and i % 5 == 1:
                value = .001
            scores[doc["content"]] = value
        model.compute_score = lambda pairs: [scores[t] for _, t in pairs]
        return docs, queries
    return prepare


@pytest.mark.parametrize("keep", [True, False])
def test_table_delivery_both_modes(sample, keep):
    data = bge_delivery.deliver(*sample(keep=keep), tables=True)
    assert data == json.loads(json.dumps(data, allow_nan=False))
    assert data["sync"] == data["sse"]
    rows = data["sync"]
    assert rows.keys() == cases().keys()
    assert sum(r["attempts"] for r in rows.values()) == 23
    assert sum(r["reranks"] for r in rows.values()) == 23
    assert sum(len(r["origins"]) for r in rows.values()) == 14
    tables = {d["item_name"]: d["chunk_id"] for d in table_corpus() if "file_title" in d}
    for case, row in rows.items():
        assert row["rounds"] == int(case != "D5")
        assert row["outcome"] == ("conflict" if case == "D5" else "unknown")
        assert row["stop"] == ("conflict" if case == "D5" else "no_progress")
        assert len(row["origins"]) == (5 if case == "D5" else 0 if case == "compare" else 3)
        assert all(hit["chunk_id"] not in tables.values() for hit in row["origins"])
        assert set(row["table_ranks"]) == tables.keys() & set(cases()[case].items)
        for item, history in row["table_ranks"].items():
            assert len(history) == 1 + row["rounds"]
            for turn, rank in enumerate(history, 1):
                assert rank["round"] == turn and rank["chunk_id"] == tables[item]
                assert 1 <= rank["fused"] <= 5
                assert rank["reranked"] == (1 if keep else 5)
                assert rank["selected"] == (1 if keep else None)
                assert rank["kept"] == (4 if keep and item.startswith("D") else 3)
            if item in ("D1", "D2"):
                assert set(gold()[item]) <= set(row["selected"][item])


@pytest.mark.parametrize("item", ["D1", "D2"])
def test_table_direction_must_remain_selected(sample, item):
    with pytest.raises(ValueError, match="direction_missing"):
        bge_delivery.deliver(*sample(lose=item), tables=True)


@pytest.mark.parametrize("turn", [1, 2])
@pytest.mark.parametrize("fault", ["foreign", "duplicate", "removed", "channel"])
def test_table_receipt_without_citations(sample, monkeypatch, turn, fault):
    invoke = Controller.invoke
    changed = []

    def corrupt(self, intent):
        result = invoke(self, intent)
        if "A1" not in intent.items:
            return result
        changed.append(turn)
        events = list(result.attempts)
        index = next(i for i, a in enumerate(events) if a.round == turn)
        if fault == "removed":
            events.pop(index)
        elif fault == "duplicate":
            events[index] = events[index + 1]
        else:
            update = {"run_ref": "foreign"} if fault == "foreign" else {"channel": "kg"}
            events[index] = events[index].model_copy(update=update)
        return replace(result, attempts=tuple(events))

    monkeypatch.setattr(Controller, "invoke", corrupt)
    with pytest.raises(ValueError):
        bge_delivery.deliver(*sample(), tables=True)
    assert changed == [turn]


@pytest.mark.parametrize("turn", [1, 2])
@pytest.mark.parametrize("fault", ["short", "bool", "lost_direction", "padding"])
def test_table_hidden_rank_drift(sample, monkeypatch, turn, fault):
    rank = RerankNode.rank_task
    hits = []

    def corrupt(self, question, rows):
        kept, reason = rank(self, question, rows)
        if question.startswith("D1 "):
            hits.append(question)
            if len(hits) == turn:
                if fault == "short":
                    kept = kept[:3]
                elif fault == "padding":
                    kept = kept + [dict(next(r for r in rows if r not in kept and
                                             r["chunk_id"].endswith("31")), score=.01)]
                elif fault == "lost_direction":
                    kept = [r for r in kept if r["chunk_id"] not in gold()["D1"]]
                else:
                    kept[0]["score"] = True
        return kept, reason

    monkeypatch.setattr(RerankNode, "rank_task", corrupt)
    with pytest.raises(ValueError):
        bge_delivery.deliver(*sample(), tables=True)
    assert len(hits) >= turn


@pytest.mark.parametrize("field", ["selected", "fused", "reason"])
def test_table_first_round_actual_grade(sample, monkeypatch, field):
    """模型返回正确也不代表控制器首轮拿到了那份排序。补查可能掩盖状态损坏。"""
    from knowledge.processor.query_process.agent.graph import AgentGraph

    rank = AgentGraph.rank
    changed = []

    def corrupt(self, rows, steps, goals, previous=None):
        result = rank(self, rows, steps, goals, previous)
        if not previous:
            for key, step in steps.items():
                if goals[step.goal].item == "D1":
                    target = result["rankings"][key]
                    changed.append(field)
                    if field == "reason":
                        target[field] = "rerank_failed"
                    elif field == "fused":
                        target[field].reverse()
                    else:
                        target[field].pop()
        return result

    monkeypatch.setattr(AgentGraph, "rank", corrupt)
    with pytest.raises(ValueError):
        bge_delivery.deliver(*sample(), tables=True)
    assert changed == [field]
