"""仅用于已核对映射的合成原片 ID，独立于语义评测与在线查询。"""
from collections import Counter
from dataclasses import dataclass


@dataclass(frozen=True)
class IdCase:
    """mapped 由调用方从已核准的同题、同快照映射取得，未确认时必须留空。"""
    retrieved: list | tuple
    gold: list | tuple | None
    mapped: list | tuple | None = None
    failed: bool = False


def normalize_ids(values):
    """接受与项目相同的非负 Int64 范围，十进制字符串保留原始拼写。"""
    if type(values) not in (list, tuple):
        raise ValueError("invalid_ids")
    result = []
    for value in values:
        if type(value) is int and 0 <= value < 2**63:
            value = str(value)
        if type(value) is not str or not value.isascii() or not value.isdecimal():
            raise ValueError("invalid_ids")
        digits = value.lstrip("0") or "0"
        if len(digits) > 19 or int(digits) >= 2**63:
            raise ValueError("invalid_ids")
        result.append(value)
    return result


def _value(score):
    # 区间同时排除 NaN、无穷值及超大整数，禁止把布尔和文本转为分数。
    return float(score) if type(score) in (int, float) and 0 <= score <= 1 else None


def _score(case, scorer):
    if not isinstance(case, IdCase) or type(case.failed) is not bool:
        return "invalid_case", None, None
    if case.gold is None:
        return "no_gold", None, None
    try:
        gold = normalize_ids(case.gold)
    except ValueError:
        return "invalid_gold", None, None
    if not gold:
        return "no_gold", None, None
    try:
        if set(normalize_ids(case.mapped)) != set(gold):
            return "unverified", None, None
    except ValueError:
        return "unverified", None, None

    if case.failed:
        return "pipeline_error", 0., 0.
    try:
        ids = normalize_ids(case.retrieved)
    except ValueError:
        return "invalid_ids", None, None
    if not ids:
        return "empty", 0., 0.
    if scorer is not None:
        try:
            result = scorer(ids, gold)
        except Exception:
            return "judge_failed", None, None
        if type(result) not in (list, tuple) or len(result) != 2:
            return "judge_failed", None, None
        precision, recall = map(_value, result)
        if precision is None or recall is None:
            return "missing_score", precision, recall
    else:
        found, required = set(ids), set(gold)
        hits = len(found & required)
        precision, recall = hits / len(found), hits / len(required)
    return "scored", precision, recall


def evaluate_ids(rows, *, scorer=None):
    """按输入序号对齐。仅在隔离进程注入 SDK 评分器，不导入模型或输出原片 ID。"""
    results = []
    for index, case in enumerate(rows):
        status, precision, recall = _score(case, scorer)
        results.append(dict(index=index, status=status, precision=precision, recall=recall))

    def summary(name):
        valid = [r[name] for r in results if r[name] is not None]
        mean = sum(valid) / len(valid) if valid else None
        return {"valid": len(valid), "mean": mean,
                "fixed_mean": mean if len(valid) == len(results) else None}

    return {
        "expected": len(results), "rows": results,
        "counts": dict(Counter(r["status"] for r in results)),
        "precision": summary("precision"), "recall": summary("recall"),
        "semantic": {"faithfulness": None, "context_precision": None, "context_recall": None},
    }
