"""TEST-279 / SC-279 真实控制器到工作台。仅在测试中替换重排分数。"""
from dataclasses import replace
import json

import pytest

from knowledge.processor.query_process.agent.controller import Controller
from knowledge.processor.query_process.nodes.rerank import RerankNode
from knowledge.test.query.bge_bindings import hyde_text
from knowledge.test.query.bge_cases import EXPECTED, cases, gold
from knowledge.test.query.test_bge_replay import inputs


@pytest.fixture
def sample(inputs):
    docs, queries, model = inputs
    queries[hyde_text()] = {"dense": [0., 1.], "sparse": {4: 1.}}
    return docs, queries


def test_bge_delivery(sample):
    from knowledge.test.query.bge_delivery import deliver
    from knowledge.tools import embedding_utils, milvus_utils, llm_utils

    before = (Controller.invoke, RerankNode.rank_task, embedding_utils.generate_hybrid_embeddings,
              milvus_utils.get_milvus_client, llm_utils.get_llm_client)
    data = deliver(*sample)
    assert before == (Controller.invoke, RerankNode.rank_task, embedding_utils.generate_hybrid_embeddings,
                      milvus_utils.get_milvus_client, llm_utils.get_llm_client)
    assert data == json.loads(json.dumps(data, allow_nan=False))
    assert set(data) == {"sync", "sse"} and data["sync"] == data["sse"]
    for output in data.values():
        assert {k: row["outcome"] for k, row in output.items()} == EXPECTED
        for case, intent in cases().items():
            row = output[case]
            assert row["stop"] == ("no_progress" if case == "D3" else EXPECTED[case])
            assert row["rounds"] == int(case == "D3")
            assert row["attempts"] == row["reranks"] == len(intent.goals) + int(case == "D3")
            assert set(row["selected"]) == set(intent.items)
            for item in intent.items:
                assert set(gold()[item]) <= set(row["selected"][item])
            assert len(row["origins"]) == sum(len(gold()[item]) for item in intent.items)
            assert "session_id" not in row and "task_id" not in row


@pytest.mark.parametrize("failure", ["hyde", "warning", "stop", "rounds", "lost", "foreign",
                                     "ranking", "drop_id", "drift", "no_trace"])
def test_bge_delivery_receipts(sample, monkeypatch, failure):
    """最终仍能发布 unknown 的补查故障也必须判为实验失败。"""
    from knowledge.test.query import bge_delivery

    invoke = Controller.invoke

    def corrupt(self, intent):
        result = invoke(self, intent)
        if "D3" not in intent.items:
            return result
        events = list(result.attempts)
        first = next(iter(result.state["rows"].values()))
        if failure == "hyde":
            events[-1] = events[-1].model_copy(update={"status": "error", "reason": "tool_error"})
        elif failure == "warning":
            events[0] = events[0].model_copy(update={"warnings": {"invalid": 1}})
        elif failure == "stop":
            return replace(result, stop="blocked")
        elif failure == "rounds":
            return replace(result, rounds=0)
        elif failure == "lost":
            events.pop()
        elif failure == "foreign":
            events[0] = events[0].model_copy(update={"run_ref": "foreign"})
        elif failure == "ranking":
            next(iter(result.state["rankings"].values()))["reason"] = "rerank_failed"
        elif failure == "drop_id":
            next(iter(result.state["rankings"].values()))["selected"].pop()
        elif failure == "drift":
            first["candidates"][-1]["content"] = "未经授权的替换"
        elif failure == "no_trace":
            result.state["increments"].clear()
        return replace(result, attempts=tuple(events))

    monkeypatch.setattr(Controller, "invoke", corrupt)
    with pytest.raises(ValueError):
        bge_delivery.deliver(*sample)


@pytest.mark.parametrize("fault", ["reason", "infinite", "duplicate", "text", "order", "score", "bypass"])
def test_bge_delivery_early_rerank(sample, monkeypatch, fault):
    """首轮 D3 的重排结果会在补查后重算，仍需拦住首轮降级。"""
    from knowledge.test.query.bge_delivery import deliver

    original = RerankNode.rank_task
    calls = []

    def damaged(self, question, rows):
        if fault == "bypass" and question.startswith("D3 ") and not calls:
            calls.append(question)
            return [dict(row, score=.9) for row in rows[:3]], ""
        ranked, reason = original(self, question, rows)
        if question.startswith("D3 ") and not calls:
            calls.append(question)
            if fault == "reason":
                reason = "rerank_failed"
            elif fault == "infinite":
                ranked[0]["score"] = float("inf")
            elif fault == "duplicate":
                ranked.append(ranked[0])
            elif fault == "text":
                ranked[0]["content"] = "错误原句"
            elif fault == "order":
                ranked.reverse()
            elif fault == "score":
                ranked[0]["score"] += 1
        return ranked, reason

    monkeypatch.setattr(RerankNode, "rank_task", damaged)
    with pytest.raises(ValueError):
        deliver(*sample)
    assert len(calls) == 1
