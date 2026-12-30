"""TEST-504 / SC-504 · 冻结位置、失败分母、校准和配对采用门槛。"""
import json

import pytest

from knowledge.evaluation import decision_benchmark as bench
from knowledge.evaluation import live_benchmark as base
from knowledge.test.query.conftest import isolated


def bill(calls, prompt=100, reply=10, hit=20):
    return base.billing([dict(prompt_tokens=prompt, completion_tokens=reply, total_tokens=prompt+reply,
                              prompt_cache_hit_tokens=hit, prompt_cache_miss_tokens=prompt-hit)] * calls)


def charge(row, calls, **kwargs):
    row.update(bill(calls, **kwargs), reserved=calls, reported=calls)


@pytest.fixture
def batch(isolated):
    rows = []
    for repeat in (1, 2):
        for index, c in enumerate(bench.load_cases()):
            methods = bench.METHODS if (repeat-1+index) % 2 == 0 else bench.METHODS[::-1]
            for method in methods:
                proof = [dict(cid=k, slot=i, start=0, end=8, digest="0"*64)
                         for i, k in enumerate(c["gold"])]
                row = dict(id=c["id"], method=method, repeat=repeat, ms=100, first_ms=1,
                           ok=True, failed=False, limit_ok=True, unsupported=False,
                           source_errors=0, tool_error=False, sources=c["gold"].copy(), proof=proof,
                           required=len(proof), gold_hits=len(proof), rounds=0, tools=[],
                           action="no_progress" if c["expected"] == "unknown" else c["expected"])
                charge(row, 0 if row["action"] == "clarify" else 5 if method == "agent" else 4)
                rows.append(row)
    controls = [dict(id=key, kind=k, expected=v, verdict=v, issue=None)
                for key in base.SEMANTIC for k, v in (("correct", 1), ("wrong_fact", 0), ("wrong_item", 0))]
    results = [dict(id=r["id"], method=r["method"], repeat=r["repeat"], verdict=1, issue=None)
               for r in rows if r["id"] in ("N01", "N03", "N09", "N11")]
    judge = dict(ragas="0.4.3", calibrated=True, passed=True, billing=bill(28),
                 controls=dict(expected=12, valid=12, correct=12, rows=controls),
                 methods={m:dict(expected=8, valid=8, supported=8) for m in bench.METHODS}, results=results)
    return rows, judge


def summary(batch):
    from knowledge.evaluation.decision_metrics import evaluate
    report = evaluate(*batch)
    assert json.loads(json.dumps(report, allow_nan=False)) == report
    assert report["release"] is False
    assert report["recommend"] is (not report["blockers"])
    return report


def test_complete_batch(batch):
    """TEST-504 / SC-504 · 80 个位置按两轮配对，零调用单列，裁判费分开。"""
    original = json.dumps(batch)
    result = summary(batch)
    assert result["recommend"]
    assert json.dumps(batch) == original
    assert len(result["paired"]["rows"]) == 40
    assert result["paired"]["gained"] == result["paired"]["lost"] == []
    old, new = [result["methods"][m] for m in bench.METHODS]
    assert old["calls"] == 180 and new["calls"] == 144
    assert new["correct"] == new["n"] == new["expected"] == 40
    assert new["zero_calls"] == 4 and new["errors"] == 0
    assert new["input"] == 14400 and new["output"] == 1440 and new["hit"] == 2880
    assert new["usd"] == bill(144)["usd"]
    assert new["groups"] == dict(dual=16, single=12, unknown=8, clarify=4)
    assert new["repeats"]["1"]["correct"] == new["repeats"]["2"]["correct"] == 20
    assert new["terminal"] == dict(n=40, p50=100, p95=100)


@pytest.mark.parametrize("problem", ["absent","duplicate","extra","swapped","invalid_repeat","unknown","empty"])
def test_incomplete_pairs(batch, problem):
    """TEST-504 / SC-504 · 丢行、错轮、重复位置、错误方法和乱序不得被排序隐藏。"""
    rows, judge = batch
    if problem == "absent":
        rows.pop(0)
    elif problem == "duplicate":
        rows[-1] = rows[0]
    elif problem == "extra":
        rows.append(rows[0])
    elif problem == "swapped":
        rows[0], rows[1] = rows[1], rows[0]
    elif problem == "invalid_repeat":
        rows[0]["repeat"] = True
    elif problem == "unknown":
        rows[-1]["method"] = ["PRIVATE"]
    else:
        rows.clear()
    result = summary(batch)
    assert "pair_mismatch" in result["blockers"]
    assert "PRIVATE" not in str(result)
    assert len(result["paired"]["rows"]) == 40
    if problem in ("absent", "empty"):
        old = result["methods"]["agent"]
        assert old["missing"] == (1 if rows else 40)
        assert old["expected"] == 40 and old["usd"] is None


def test_per_repeat_regression(batch):
    """TEST-504 / SC-504 · 同一题下一轮翻转不能抵消本轮退步。"""
    rows, _ = batch
    for i in (1, 41):
        rows[i].update(ok=False, action="verification_rejected")
    result = summary(batch)
    assert result["paired"]["lost"] == [dict(id="N01", repeat=1)]
    assert result["paired"]["gained"] == [dict(id="N01", repeat=2)]
    assert "regression" in result["blockers"]


def test_quality_floor(batch):
    """TEST-504 / SC-504 · 17/20 可过，16/20 不能由第二轮全对补偿。"""
    for row in batch[0][:6]:
        row.update(ok=False, action="verification_rejected")
    assert summary(batch)["recommend"]
    for row in batch[0][6:8]:
        row.update(ok=False, action="verification_rejected")
    assert "quality" in summary(batch)["blockers"]


def test_timing_and_cost_gates(batch):
    """TEST-504 / SC-504 · 最近秩 P95 的 +5%、调用 -5%、估价不增均可取边界值。"""
    arm = [r for r in batch[0] if r["method"] == "candidate" and r["calls"]]
    assert len(arm) == 36
    for row in arm[:27]:
        charge(row, 5)
    for row in arm[:2]:
        row.update(ms=999)
    arm[2]["ms"] = 105
    r = summary(batch)
    assert r["recommend"] and r["methods"]["candidate"]["calls"] == 171
    assert r["methods"]["candidate"]["terminal"]["p95"] == 105
    arm[2]["ms"] = 105.001
    charge(arm[27], 5)
    assert {"calls", "p95"} <= set(summary(batch)["blockers"])
    arm[2]["ms"] = 100
    charge(arm[27], 4)
    # 在调用数减少时，仍可能因未命中缓存而超出估价。
    for row in arm[:36]:
        charge(row, row["calls"], hit=0)
    result = summary(batch)
    assert "cost" in result["blockers"] and "input" not in result["blockers"]
    for row in arm[:36]:
        charge(row, row["calls"], prompt=150, hit=150)
    assert "input" in summary(batch)["blockers"]


def test_failures_retained(batch):
    """TEST-504 / SC-504 · 超时留在分母与时延中，不能当作无依据或免费。"""
    row = batch[0][1]
    row.update(failed=True, ok=False, ms=303, action="failed", first_ms=None, limit_ok=False,
               failure="PRIVATE", **base.billing([None]))
    report = summary(batch)
    assert "incomplete_or_error" in report["blockers"] and "PRIVATE" not in str(report)
    new = report["methods"]["candidate"]
    assert (new["errors"], new["terminal"]["n"], new["success"]["n"]) == (1, 40, 39)
    assert new["failure"] == dict(n=1, p50=303, p95=303)
    assert new["usd"] is None and new["calls"] == 141


@pytest.mark.parametrize("key,bad", [
    ("hit", None), ("input", -1), ("ms", float("nan")), ("first_ms", 110),
    ("usd", float("inf")), ("calls", 13), ("limit_ok", 1), ("source_errors", 1),
    ("tool_error", True), ("unsupported", True), ("reported", 4), ("reserved", 4),
    ("ok", 1), ("required", 1), ("gold_hits", 0), ("sources", [123]), ("proof", []),
    ("rounds", 3), ("tools", ["embedding"]*7),
])
def test_invalid_observation(batch, key, bad):
    """TEST-504 / SC-504 · 上报状态不能覆盖调用、计费、证据或计量异常。"""
    batch[0][0][key] = bad
    assert not summary(batch)["recommend"]


def test_precise_p95_limit(batch):
    """TEST-504 / SC-504 · 小数毫秒正好处于 5% 边界，不能被浮点误差拒绝。"""
    for row in batch[0]:
        row["ms"] = 1000.060 if row["method"] == "agent" else 1050.063
    assert summary(batch)["recommend"]
    for row in batch[0]:
        if row["method"] == "candidate":
            row["ms"] = 1050.064
    assert "p95" in summary(batch)["blockers"]


def test_integrity_causes(batch):
    """TEST-504 / SC-504 · 未知题断言和引文错归需单列，不能仅由汇总分数代替。"""
    a = batch[0][0]
    a["proof"][0]["slot"] = 1
    a["source_errors"] = 1
    unknown = next(r for r in batch[0] if r["id"] == "N15")
    unknown.update(unsupported=True, ok=False)
    result = summary(batch)
    assert {"source_errors", "unsupported"} <= set(result["blockers"])


@pytest.mark.parametrize("defect", [
    "none", "only_passed", "uncalibrated", "version", "control_duplicate", "control_flip",
    "control_label", "control_issue", "control_type", "control_count", "result_duplicate",
    "result_type", "result_missing", "result_issue", "result_summary", "result_bool_repeat",
    "wrong_method", "missing_receipt", "over_budget", "no_call", "cost_mismatch",
])
def test_judge_audit(batch, defect):
    """TEST-504 / SC-504 · 即使 passed 为真，也要逐个还原 12 个校准位置与 16 个实测位置。"""
    rows, judge = batch
    controls = judge["controls"]["rows"]
    results = judge["results"]
    if defect == "none":
        judge = None
    elif defect == "only_passed":
        judge = dict(passed=True)
    elif defect == "uncalibrated":
        judge["calibrated"] = False
    elif defect == "version":
        judge["ragas"] = "other"
    elif defect == "control_duplicate":
        controls[1] = controls[0]
    elif defect == "control_flip":
        controls[0]["verdict"] = 0
    elif defect == "control_label":
        controls[0].update(expected=0, verdict=0)
    elif defect == "control_issue":
        controls[0]["issue"] = "PRIVATE"
    elif defect == "control_type":
        controls[0]["expected"] = True
    elif defect == "control_count":
        judge["controls"]["valid"] = 11
    elif defect == "result_duplicate":
        results[0] = results[1]
    elif defect == "result_type":
        results[0]["verdict"] = True
    elif defect == "result_missing":
        results.pop()
    elif defect == "result_issue":
        results[0]["issue"] = "PRIVATE"
    elif defect == "result_summary":
        judge["methods"]["agent"]["supported"] = 0
    elif defect == "result_bool_repeat":
        results[0]["repeat"] = True
    elif defect == "wrong_method":
        results[0]["method"] = ["PRIVATE"]
    elif defect == "missing_receipt":
        judge["billing"] = base.billing([None]*28)
    elif defect == "over_budget":
        judge["billing"] = bill(49)
    elif defect == "no_call":
        judge["billing"] = bill(0)
    else:
        judge["billing"]["usd"] = 0
    result = summary((rows, judge))
    assert "judge_incomplete" in result["blockers"] and "PRIVATE" not in str(result)


def test_semantic_regression(batch):
    """TEST-504 / SC-504 · 校准全部正确仍需比较支持数，双方相同允许保留。"""
    judge = batch[1]
    candidate = next(r for r in judge["results"] if r["method"] == "candidate")
    candidate.update(verdict=0)
    judge["methods"]["candidate"]["supported"] = 7
    judge.update(passed=False)
    result = summary(batch)
    assert "semantic_regression" in result["blockers"]
    assert result["semantic"]["methods"]["candidate"] == dict(expected=8, valid=8, supported=7)
    agent = next(r for r in judge["results"] if r["method"] == "agent")
    agent.update(verdict=0)
    judge["methods"]["agent"]["supported"] = 7
    judge.update(passed=True)
    assert summary(batch)["recommend"]
    judge.update(passed=False)
    assert not summary(batch)["recommend"]
