"""TEST-255 / SC-255 以实际提交的四项输入核对每一题，不重排裁判结果。"""
from copy import deepcopy
import json

import pytest

from knowledge.evaluation.retrieval_evaluator import RetrievalEvaluator


ECHO = ("user_input", "retrieved_contexts", "response", "reference")
METRICS = ("faithfulness", "context_precision", "context_recall")


@pytest.fixture
def pair(isolated):
    records = [
        dict(query_id=i, user_input=f"PRIVATE-Q{i}", response=f"PRIVATE-A{i}",
             reference=f"PRIVATE-R{i}", retrieved_contexts=[f"PRIVATE-{i}-a", f"PRIVATE-{i}-b"])
        for i in range(2)
    ]
    scores = []
    for record, value in zip(records, (0.25, 0.75), strict=True):
        echo = {key: deepcopy(record[key]) for key in ECHO}
        scores.append({**echo, **dict.fromkeys(METRICS, value)})
    return records, scores


def _check(pair, expected):
    rows, summary, coverage = RetrievalEvaluator._aggregate(*pair)
    assert [row["query_id"] for row in rows] == [0, 1]
    assert "PRIVATE" not in json.dumps((rows, summary, coverage), allow_nan=False)
    valid = []
    for row, value in zip(rows, expected, strict=True):
        if isinstance(value, str):
            assert row["missing"] == dict.fromkeys(METRICS, value)
            assert row["scores"] == dict.fromkeys(METRICS)
        else:
            assert row["scores"] == dict.fromkeys(METRICS, value) and not row["missing"]
            valid.append(value)
    assert summary == dict.fromkeys(METRICS, sum(valid) / len(valid) if valid else None)
    assert coverage == dict.fromkeys(METRICS, {"valid": len(valid), "expected": 2})
    return rows


@pytest.mark.parametrize("field", ECHO)
@pytest.mark.parametrize("change", ["delete", "wrong_row", "empty"])
def test_judge_alignment_each_column(pair, field, change):
    _, scores = pair
    if change == "delete":
        del scores[1][field]
    elif change == "wrong_row":
        scores[1][field] = scores[0][field]
    else:
        scores[1][field] = None
    _check(pair, (0.25, "judge_failed"))


@pytest.mark.parametrize("field", ECHO)
def test_judge_alignment_partial_echo_is_not_score_only(pair, field):
    """即便首行没有回显，只要后续一行带任一回显列，整批都需核对。"""
    _, scores = pair
    scores[0] = dict.fromkeys(METRICS, 0.25)
    scores[1] = {field: scores[1][field], **dict.fromkeys(METRICS, 0.75)}
    _check(pair, ("judge_failed", "judge_failed"))


@pytest.mark.parametrize("index", [0, 1])
def test_judge_alignment_mixed_rows(pair, index):
    _, scores = pair
    scores[index] = {key: scores[index][key] for key in METRICS}
    expected = [0.25, 0.75]
    expected[index] = "judge_failed"
    _check(pair, expected)


@pytest.mark.parametrize("order,expected", [
    ([0, 1], (0.25, 0.75)),
    ([1, 0], ("judge_failed", "judge_failed")),
    ([0, 0], (0.25, "judge_failed")),
    ([1, 1], ("judge_failed", 0.75)),
    ([0], ("judge_failed", "judge_failed")),
    ([0, 1, 1], ("judge_failed", "judge_failed")),
])
def test_judge_alignment_position_and_size(pair, order, expected):
    records, scores = pair
    _check((records, [scores[i] for i in order]), expected)


def test_judge_alignment_context_order(pair):
    _, scores = pair
    scores[0]["retrieved_contexts"].reverse()
    _check(pair, ("judge_failed", 0.75))


@pytest.mark.parametrize("contexts,expected", [
    ([""], 0.25), ([], "judge_failed"), (["", ""], "judge_failed"),
])
def test_judge_alignment_empty_projection(pair, contexts, expected):
    records, scores = pair
    records[0].update(retrieved_contexts=[], response=None, reference=None)
    scores[0].update(retrieved_contexts=contexts, response="", reference="")
    rows = _check(pair, (expected, 0.75))
    assert rows[0]["num_retrieved"] == 0


@pytest.mark.parametrize("use_echo", [True, False])
def test_judge_alignment_pipeline_failure_first(pair, use_echo):
    records, scores = pair
    records[0].update(error="retrieval_failed")
    records[1].update(action="failed")
    scores.reverse()
    if not use_echo:
        scores.clear()
    _check(pair, ("pipeline_error", "pipeline_error"))


def test_judge_alignment_only_scores(pair):
    records, _ = pair
    scores = [dict.fromkeys(METRICS, value) for value in (0, 1)]
    _check((records, scores), (0, 1))


def test_judge_alignment_valid_echo_retains_metric_reasons(pair):
    _, scores = pair
    scores[1]["faithfulness"] = False
    del scores[1]["context_precision"]
    rows, summary, coverage = RetrievalEvaluator._aggregate(*pair)
    assert rows[1]["missing"] == {"faithfulness": "missing_score", "context_precision": "judge_failed"}
    assert coverage["context_recall"] == {"valid": 2, "expected": 2}
    assert summary == {"faithfulness": 0.25, "context_precision": 0.25, "context_recall": 0.5}
