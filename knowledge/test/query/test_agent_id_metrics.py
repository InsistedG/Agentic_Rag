"""SC-127 合成 ID 评分，基础环境不导入 RAGAS。"""
import json

import pytest

from knowledge.evaluation.agent_id_metrics import IdCase, evaluate_ids, normalize_ids


A = "9007199254740993"
B = "9007199254740992"
C = "9223372036854775807"


def test_agent_id_metrics_lossless():
    """TEST-127 / SC-127 逐字保持十进制 ID，不能将前导零和相邻大整数合并。"""
    values = [A, int(B), C, "0041", "41"]
    actual = normalize_ids(json.loads(json.dumps(values)))
    assert actual == [A, B, C, "0041", "41"]


@pytest.mark.parametrize("bad", [True, False, None, float(A), 1.0, -1, 2**63, "", "-1", "+1",
                                 " 1", "1 ", "１", "1e10", "9223372036854775808", {}, ["41"]])
def test_agent_id_metrics_invalid(bad):
    """TEST-127 / SC-127 不将浮点数、布尔或不可信的片段标识强转为 ID。"""
    with pytest.raises(ValueError, match="^invalid_ids$"):
        normalize_ids([A, bad])


@pytest.mark.parametrize("bad", [A, {A: B}, {A}, None])
def test_agent_id_metrics_invalid_sequence(bad):
    """TEST-127 / SC-127 输入必须是显式 ID 序列。"""
    with pytest.raises(ValueError, match="^invalid_ids$"):
        normalize_ids(bad)


@pytest.mark.parametrize("ids,gold,expected", [
    ([A, A, B], [A, A, B], (1., 1.)),
    ([A, A, C], [A], (.5, 1.)),
    ([A, C], [A, B], (.5, .5)),
    ([A], [B], (0., 0.)),
    (["0041"], ["41"], (0., 0.)),
    ([C, B, A], [A, B], (2 / 3, 1.)),
])
def test_agent_id_metrics_sets(ids, gold, expected):
    """TEST-127 / SC-127 去重集合评测，不评价排名或语义。"""
    report = evaluate_ids([IdCase(ids, gold, gold)])
    row = report["rows"][0]
    assert (row["precision"], row["recall"]) == expected
    assert report["semantic"] == {"faithfulness": None, "context_precision": None,
                                  "context_recall": None}
    assert report["expected"] == 1 and report["counts"] == {"scored": 1}
    assert A not in json.dumps(report, allow_nan=False)


def test_agent_id_metrics_denominator():
    """TEST-127 / SC-127 有有效金标时空召回和执行故障记零。"""
    report = evaluate_ids([IdCase([A], [A], [A]), IdCase([], [A], [A]),
                           IdCase([A], [A], [A], failed=True)])
    assert report["expected"] == 3
    assert report["counts"] == {"scored": 1, "empty": 1, "pipeline_error": 1}
    assert report["precision"] == report["recall"] == {
        "valid": 3, "mean": 1 / 3, "fixed_mean": 1 / 3}
    assert [r["index"] for r in report["rows"]] == [0, 1, 2]


@pytest.mark.parametrize("case,status", [
    (IdCase([A], [], []), "no_gold"), (IdCase([], None), "no_gold"),
    (IdCase([A], [True], [A]), "invalid_gold"),
    (IdCase([A], [A]), "unverified"),
    (IdCase([A], [A], [B]), "unverified"),
    (IdCase([A], [A], [float(A)]), "unverified"),
    (IdCase(["0041"], ["0041"], ["41"]), "unverified"),
    (IdCase([float(A)], [A], [A]), "invalid_ids"),
    (IdCase([A], [A], [A], failed=1), "invalid_case"),
    (None, "invalid_case"),
])
def test_agent_id_metrics_unverified(case, status):
    """TEST-127 / SC-127 无有效映射不调用评分器，不计为零，不丢行。"""
    report = evaluate_ids([case], scorer=lambda *_: pytest.fail("unexpected score"))
    assert report["counts"] == {status: 1} and report["expected"] == 1
    assert report["precision"] == report["recall"] == {
        "valid": 0, "mean": None, "fixed_mean": None}


def test_agent_id_metrics_empty():
    """TEST-127 / SC-127 没有输入不得报告满分或零分。"""
    report = evaluate_ids([])
    assert report["expected"] == 0 and report["rows"] == []
    assert report["precision"]["fixed_mean"] is report["recall"]["mean"] is None


def test_agent_id_metrics_judge_error():
    """TEST-127 / SC-127 评分失败不能影响后一题，也不能泄露异常正文。"""
    calls = []

    def scorer(ids, gold):
        calls.append((ids, gold))
        if len(calls) == 1:
            raise TimeoutError("SYNTHETIC_PRIVATE")
        return .5, 1.

    rows = [IdCase([int(A)], [A], [A]), IdCase([B, A], [B], [B])]
    report = evaluate_ids(rows, scorer=scorer)
    assert calls == [([A], [A]), ([B, A], [B])]
    assert report["expected"] == 2 and report["counts"] == {"judge_failed": 1, "scored": 1}
    assert report["precision"] == {"valid": 1, "mean": .5, "fixed_mean": None}
    assert report["recall"] == {"valid": 1, "mean": 1., "fixed_mean": None}
    assert "SYNTHETIC_PRIVATE" not in json.dumps(report, allow_nan=False)


@pytest.mark.parametrize("result", [None, 1, (), (.5,), (.5, 1., .2), {"p": 1., "r": 1.}])
def test_agent_id_metrics_bad_shape(result):
    """TEST-127 / SC-127 异常返回结构不能将整批评测中止或发生错位。"""
    report = evaluate_ids([IdCase([A], [A], [A])], scorer=lambda *_: result)
    assert report["counts"] == {"judge_failed": 1}
    assert report["precision"]["valid"] == report["recall"]["valid"] == 0


@pytest.mark.parametrize("value", [None, float("nan"), float("inf"), -1., 1.1,
                                   pytest.param(10**1000, id="overflow"), "SYNTHETIC_PRIVATE", True])
def test_agent_id_metrics_partial(value):
    """TEST-127 / SC-127 两项独立计有效数，异常和空项不得被当作有效的零。"""
    report = evaluate_ids([IdCase([A], [A], [A])], scorer=lambda *_: (value, 1.))
    assert report["expected"] == 1 and report["counts"] == {"missing_score": 1}
    assert report["precision"] == {"valid": 0, "mean": None, "fixed_mean": None}
    assert report["recall"] == {"valid": 1, "mean": 1., "fixed_mean": 1.}
    assert "SYNTHETIC_PRIVATE" not in json.dumps(report, allow_nan=False)
