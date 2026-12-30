"""合成 25 题调参，裁判缺失不能在排序时悄悄缩小分母。"""
from types import SimpleNamespace

import pytest

from knowledge.evaluation.recall_optimizer import RecallOptimizer
from knowledge.evaluation.retrieval_evaluator import RetrievalEvaluator


METRIC = "faithfulness"


def _report(score=0.92, *, n=25, valid=None, metric=METRIC):
    records = [dict(query_id=i, retrieved_contexts=[], action="answer", error=None, ranking="unverified")
               for i in range(n)]
    scores = [{metric: score} if valid is None or i < valid else {} for i in range(n)]
    rows, summary, coverage = RetrievalEvaluator._aggregate(records, scores)
    return dict(group="trial", dataset_sha256="a" * 64, snapshot="synthetic", num_queries=n,
                per_query=rows, summary=summary, coverage=coverage)


def _run(monkeypatch, reports, metric=METRIC):
    outputs, calls = [], []
    runner = RecallOptimizer(SimpleNamespace(eval_target_metric=metric, eval_optimization_method="grid"))

    def evaluate(evaluator, path):
        assert evaluator.group == "trial" and evaluator.overrides["use_search_limits"] is True
        assert path == "unused"
        calls.append(evaluator.overrides["rrf_k"])
        return reports[len(calls) - 1]

    monkeypatch.setattr(RetrievalEvaluator, "evaluate", evaluate)
    monkeypatch.setattr(runner, "_generate_trials", lambda: [{"rrf_k": i + 1} for i in range(len(reports))])
    monkeypatch.setattr(runner, "_save_report", outputs.append)
    monkeypatch.setattr(runner, "_print_result", outputs.append)
    return runner, calls, outputs


@pytest.mark.parametrize("valid", [0, 1, 5, 24])
def test_trial_partial_denominator(isolated, monkeypatch, valid):
    """TEST-251 / SC-251 不完整的 0.93 不能击败完整的 0.92，失败后停止且不发赢家。"""
    bad = _report(0.93, valid=valid)
    assert bad["summary"][METRIC] == (0.93 if valid else None)
    assert bad["coverage"][METRIC] == {"valid": valid, "expected": 25}
    runner, calls, outputs = _run(monkeypatch, [_report(), bad, _report(1)])
    with pytest.raises(ValueError, match="不能排名"):
        runner.optimize("unused")
    assert calls == [1, 2] and outputs == []


@pytest.mark.parametrize("metric", [METRIC, "context_precision", "context_recall"])
def test_trial_complete_with_other_missing(isolated, monkeypatch, metric):
    """TEST-251 / SC-251 允许合法的零分和其他指标缺失，不要求未评的检索 ID 排名。"""
    reports = [_report(x, metric=metric) for x in (0, 0.92, 1, 1)]
    runner, calls, outputs = _run(monkeypatch, reports, metric)
    result = runner.optimize("unused")
    assert outputs == [result, result] and calls == [1, 2, 3, 4]
    assert result["best_params"] == {"rrf_k": 3} and result["best_score"] == 1
    assert [row["trial"] for row in result["all_trials"]] == [3, 4, 2, 1]
    assert [row["score"] for row in result["all_trials"]] == [1, 1, 0.92, 0]


@pytest.mark.parametrize("mutate", [
    lambda r: r.update(num_queries=False),
    lambda r: r.update(num_queries=24),
    lambda r: r.update(per_query=None),
    lambda r: r.update(summary=None),
    lambda r: r.update(coverage=None),
    lambda r: r["per_query"].pop(),
    lambda r: r["per_query"].__setitem__(1, None),
    lambda r: r["per_query"][1].update(query_id="0"),
    lambda r: r["per_query"][1].update(query_id=True),
    lambda r: r["per_query"][1].pop("query_id"),
    lambda r: r["per_query"][1].update(action="failed"),
    lambda r: r["per_query"][1].update(error="pipeline_error"),
    lambda r: r["per_query"][1].update(missing={METRIC: "missing_score"}),
    lambda r: r["per_query"][1].update(missing=None),
    lambda r: r["per_query"][1].update(scores=None),
    lambda r: r["per_query"][1]["scores"].pop(METRIC),
    lambda r: r["per_query"][1]["scores"].update(faithfulness=0.7),
    lambda r: r["coverage"][METRIC].update(valid=25.0),
    lambda r: r["coverage"][METRIC].update(expected=26),
    lambda r: r["coverage"].pop(METRIC),
    lambda r: r["summary"].update(faithfulness=0.99),
    lambda r: r.update(snapshot=" "),
    lambda r: r.update(snapshot=" index"),
    lambda r: r.update(snapshot="index "),
    lambda r: r.update(dataset_sha256="not-a-fingerprint"),
    lambda r: r.update(group="baseline"),
])
def test_trial_bad_report(isolated, monkeypatch, mutate):
    """TEST-251 / SC-251 逐题与摘要、计数、数据身份必须相互一致。"""
    report = _report()
    mutate(report)
    runner, _, _ = _run(monkeypatch, [report])
    with pytest.raises(ValueError, match="不能排名"):
        runner._evaluate_params({"rrf_k": 30}, "unused")


@pytest.mark.parametrize("value", [True, False, -1, 1.01, 10**400, float("inf"), float("nan"), "1", None])
@pytest.mark.parametrize("location", ["summary", "scores"])
def test_trial_invalid_scores(isolated, monkeypatch, location, value):
    """TEST-251 / SC-251 逐题或均值均需合法。特别防止 True 和 1 比较相等。"""
    report = _report(int(bool(value)))
    parent = report["summary"] if location == "summary" else report["per_query"][0]["scores"]
    parent[METRIC] = value
    runner, _, _ = _run(monkeypatch, [report])
    with pytest.raises(ValueError, match="不能排名"):
        runner._evaluate_params({"rrf_k": 30}, "unused")


@pytest.mark.parametrize("change", ["snapshot", "dataset", "row", "size"])
def test_trial_identity_drift(isolated, monkeypatch, change):
    """TEST-251 / SC-251 跨组不能更换索引、题集、题号或应评数。"""
    other = _report(n=24 if change == "size" else 25)
    if change == "snapshot":
        other["snapshot"] = "synthetic-2"
    elif change == "dataset":
        other["dataset_sha256"] = "b" * 64
    elif change == "row":
        other["per_query"][1]["query_id"] = 101
    runner, calls, outputs = _run(monkeypatch, [_report(), other])
    with pytest.raises(ValueError, match="不能排名"):
        runner.optimize("unused")
    assert calls == [1, 2] and not outputs


@pytest.mark.parametrize("metric", ["", "answer_relevancy", "unknown"])
def test_trial_unsupported(isolated, monkeypatch, metric):
    """TEST-251 / SC-251 不支持的目标在调用评估前拒绝，不产生裁判开销。"""
    runner, calls, outputs = _run(monkeypatch, [_report()], metric)
    with pytest.raises(ValueError, match="不能排名"):
        runner.optimize("unused")
    assert not calls and not outputs


def test_trial_empty_search(isolated, monkeypatch):
    """TEST-251 / SC-251 无试验不能输出负一分或空的最优参数。"""
    runner, calls, outputs = _run(monkeypatch, [])
    with pytest.raises(ValueError, match="不能排名"):
        runner.optimize("unused")
    assert not calls and not outputs


def test_trial_complete_rounding(isolated, monkeypatch):
    """TEST-251 / SC-251 保留评测器的四位小数均值，支持合法的非整除分母。"""
    report = _report(0, n=3)
    report["per_query"][1]["scores"][METRIC] = 1.0
    report["summary"][METRIC] = 0.3333
    runner, _, _ = _run(monkeypatch, [report])
    assert runner.optimize("unused")["best_score"] == 0.3333


def test_trial_target_frozen(isolated, monkeypatch):
    """TEST-251 / SC-251 同一批次的评价过程不能替换本批目标。"""
    reports = [_report(0.5), _report(0.7)]
    for report in reports:
        report["summary"]["context_precision"] = 1
        report["coverage"]["context_precision"]["valid"] = 25
        for row in report["per_query"]:
            row["scores"]["context_precision"] = 1
            del row["missing"]["context_precision"]
    runner, calls, _ = _run(monkeypatch, reports)
    evaluate = RetrievalEvaluator.evaluate

    def change_target(evaluator, path):
        runner.config.eval_target_metric = "context_precision"
        return evaluate(evaluator, path)

    monkeypatch.setattr(RetrievalEvaluator, "evaluate", change_target)
    result = runner.optimize("unused")
    assert calls == [1, 2] and result["target_metric"] == METRIC and result["best_score"] == 0.7


@pytest.mark.parametrize("field,value", [
    ("error", None), ("action", None), ("action", "cancelled"), ("action", "pending"),
])
def test_trial_incomplete_terminal(isolated, monkeypatch, field, value):
    """TEST-251 / SC-251 未提供终态和错误信息时不能从单个分数推断一次成功交付。"""
    report = _report()
    if value is None:
        del report["per_query"][0][field]
    else:
        report["per_query"][0][field] = value
    runner, _, _ = _run(monkeypatch, [report])
    with pytest.raises(ValueError, match="不能排名"):
        runner._evaluate_params({"rrf_k": 30}, "unused")


@pytest.mark.parametrize("action", ["clarification", "insufficient"])
def test_trial_rated_terminal(isolated, monkeypatch, action):
    """TEST-251 / SC-251 已有合法评分的澄清和缺证仍作为完整应评题计入。"""
    report = _report()
    report["per_query"][0]["action"] = action
    runner, _, _ = _run(monkeypatch, [report])
    assert runner._evaluate_params({"rrf_k": 30}, "unused") == 0.92


def test_trial_real_batch_aborts_before_saving(replay, monkeypatch, tmp_path):
    """TEST-251 / SC-251 真实评测和查询图只替换下游客户端。第二组少一题即停止，磁盘不产出赢家。"""
    import json
    from knowledge.evaluation.config import EvalConfig
    from knowledge.evaluation import recall_optimizer

    monkeypatch.setenv("EVAL_ISOLATED", "1")
    monkeypatch.setenv("EVAL_INDEX_SNAPSHOT", "isolated")
    monkeypatch.setattr(recall_optimizer, "SEARCH_SPACE", {"rrf_k": [30, 60, 100]})
    data = tmp_path / "synthetic.json"
    data.write_text(json.dumps([{"query_id": i, "query": "D"} for i in range(2)]), encoding="utf-8")
    seen = []

    def judge(evaluator, records):
        seen.append(evaluator.overrides["rrf_k"])
        assert [row["query_id"] for row in records] == [0, 1]
        assert all(row["retrieved_contexts"] and not row["error"] for row in records)
        return ([{METRIC: 0.92}] * 2 if len(seen) == 1 else [{METRIC: 0.93}, {}])

    monkeypatch.setattr(RetrievalEvaluator, "_run_ragas_evaluate", judge)
    folder = tmp_path / "reports"
    runner = RecallOptimizer(EvalConfig(eval_reports_dir=str(folder), eval_optimization_method="grid",
                                       eval_target_metric=METRIC))
    with pytest.raises(ValueError, match="不能排名"):
        runner.optimize(str(data))
    assert seen == [30, 60] and len(replay.prompts) == 4 and not replay.writes
    assert not folder.exists()
