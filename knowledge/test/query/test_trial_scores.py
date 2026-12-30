"""TEST-250 / SC-250 单题裁判失效不丢弃整批，每个指标单独保留应评分母。"""
import json

import pytest

from knowledge.evaluation.retrieval_evaluator import RetrievalEvaluator


def records(n):
    return [dict(query_id=i, action="answer", error=None, retrieved_contexts=["PRIVATE"])
            for i in range(n)]


@pytest.mark.parametrize("bad", [
    True, False, -0.01, 1.0001, -1, 2, float("inf"), float("-inf"), float("nan"),
    10**400, -(10**400), "0.91", None, {}, [],
])
def test_trial_scores_invalid_value(bad):
    scores = [dict(faithfulness=bad, context_precision=1, context_recall=0),
              dict(faithfulness=0.5, context_precision=0.0, context_recall=1.0)]
    rows, summary, coverage = RetrievalEvaluator._aggregate(records(2), scores)
    assert rows[0]["missing"] == {"faithfulness": "missing_score"}
    assert rows[0]["scores"]["faithfulness"] is None
    assert rows[1]["missing"] == {}
    assert coverage["faithfulness"] == {"valid": 1, "expected": 2}
    assert coverage["context_precision"] == coverage["context_recall"] == {"valid": 2, "expected": 2}
    assert summary == {"faithfulness": 0.5, "context_precision": 0.5, "context_recall": 0.5}
    assert "PRIVATE" not in json.dumps(rows, allow_nan=False)


@pytest.mark.parametrize("bad", [None, [], "PRIVATE", 1, True, {}, {"other": "PRIVATE"}])
def test_trial_scores_bad_row_does_not_shift_next_score(bad):
    rows, summary, coverage = RetrievalEvaluator._aggregate(records(3), [
        {"faithfulness": 0}, bad, {"faithfulness": 1},
    ])
    assert [r["scores"]["faithfulness"] for r in rows] == [0, None, 1]
    assert rows[1]["missing"] == dict.fromkeys(summary, "judge_failed")
    assert coverage["faithfulness"] == {"valid": 2, "expected": 3}
    assert summary["faithfulness"] == 0.5
    assert "PRIVATE" not in json.dumps(rows)


@pytest.mark.parametrize("scores", [None, False, {}, "xx", {0: {}, 1: {}}, [{"faithfulness": 1}],
                                     [{"faithfulness": 1}] * 3])
def test_trial_scores_ambiguous_alignment(scores):
    rows, summary, coverage = RetrievalEvaluator._aggregate(records(2), scores)
    assert len(rows) == 2 and all(r["missing"] == dict.fromkeys(summary, "judge_failed") for r in rows)
    assert list(summary.values()) == [None, None, None]
    assert all(c == {"valid": 0, "expected": 2} for c in coverage.values())


def test_trial_scores_fixed_denominator():
    data = records(25)
    data[0]["error"] = "pipeline_error"
    data[1].update(action="failed")
    scores = [{"faithfulness": 1}, {"faithfulness": 1}, {"faithfulness": 0.93}] + [{}] * 22
    rows, summary, coverage = RetrievalEvaluator._aggregate(data, scores)
    assert len(rows) == 25
    assert [r["missing"]["faithfulness"] for r in rows[:2]] == ["pipeline_error"] * 2
    assert rows[2]["scores"]["faithfulness"] == summary["faithfulness"] == 0.93
    assert coverage["faithfulness"] == {"valid": 1, "expected": 25}
    assert coverage["context_recall"] == {"valid": 0, "expected": 25}
    assert summary["context_recall"] is None
