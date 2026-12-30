"""Phase 11 只读离线对照。固定题目和重复位置，绝不输出题面、异常正文或生产许可。"""
from collections import Counter
from decimal import Decimal
import re

from . import live_benchmark as base
from .decision_benchmark import METHODS, load_cases


def _int(value, limit=2**63-1):
    return type(value) is int and 0 <= value <= limit


def _evidence(row, case):
    """只做已回查结果的结构复核，无法由摘要还原极性及手册原文。"""
    sources, proof, gold = row.get("sources"), row.get("proof"), case["gold"]
    hits = row.get("gold_hits")
    if (not isinstance(sources, list) or not isinstance(proof, list)
            or len(proof) != len(sources) or len(proof) > 6
            or type(row.get("required")) is not int or row["required"] != len(gold)
            or not _int(hits, len(gold))):
        return False
    slots = Counter()
    matched = set()
    for cid, ref in zip(sources, proof):
        if not isinstance(ref, dict):
            return False
        slot, start, end = ref.get("slot"), ref.get("start"), ref.get("end")
        if (not _int(slot, len(case["items"])-1) or not _int(start) or not _int(end) or start >= end
                or not isinstance(cid, str) or not re.fullmatch("[0-9]+", cid) or ref.get("cid") != cid
                or not isinstance(ref.get("digest"), str) or not re.fullmatch("[a-f0-9]{64}", ref["digest"])):
            return False
        slots[slot] += 1
        if slots[slot] > 3:
            return False
        if gold and cid == gold[slot]:
            matched.add(slot)
    if hits > len(matched):
        return False
    expected, action = case["expected"], row.get("action")
    if not isinstance(action, str) or not action or action == "failed":
        return False
    if expected == "unknown":
        return not sources and (not row["ok"] or action in (
            "empty", "no_progress", "exhausted", "insufficient", "budget", "unknown"))
    if expected == "clarify":
        return not row["ok"] or (not sources and action == "clarify")
    return not row["ok"] or (hits == len(gold) and action == expected)


def _complete(row, case):
    return (base._complete(row) and row.get("unsupported") is False
            and _int(row.get("source_errors"), 0) and _int(row.get("hit"))
            and _int(row.get("reserved")) and _int(row.get("reported"))
            and _int(row.get("rounds"), 2) and isinstance(row.get("tools"), list)
            and len(row["tools"]) <= 6 and base._number(row.get("first_ms"))
            and (row["calls"] > 0 or row.get("action") == "clarify")
            and _evidence(row, case))


def _usage(rows, expected):
    totals = {}
    for key in ("calls", "input", "output", "hit"):
        values = [r.get(key) for r in rows]
        totals[key] = sum(values) if len(rows) == expected and all(map(_int, values)) else None
    # 用合计 Token 算一次固定单价，避免同价的两组因浮点累加顺序不同落到门槛两侧。
    totals["usd"] = None
    if len(rows) == expected and all("hit" in r and base._metered(r, 12) for r in rows):
        totals["usd"] = base._off_peak_usd(totals["input"], totals["output"], totals["hit"])
    return totals


def _summary(slots):
    rows = [r for _, r in slots if r is not None]
    success = [r for r in rows if r.get("failed") is False]
    failed = [r for r in rows if r.get("failed") is True]
    groups = dict(dual=0, single=0, unknown=0, clarify=0)
    incomplete = 0
    for case, row in slots:
        if row is None or not _complete(row, case):
            incomplete += 1
        elif row["ok"]:
            group = case["expected"] if not case["gold"] else "dual" if len(case["gold"]) == 2 else "single"
            groups[group] += 1
    return dict(n=len(rows), expected=len(slots), missing=len(slots)-len(rows), incomplete=incomplete,
                correct=sum(groups.values()), groups=groups, errors=len(failed),
                tool_errors=sum(r.get("tool_error") is True for r in rows),
                source_errors=base._total(rows, "source_errors"),
                unsupported=sum(r.get("unsupported") is True for r in rows),
                zero_calls=sum(_int(r.get("calls"), 0) for r in rows),
                first=base.percentiles(r.get("first_ms") for r in rows),
                terminal=base.percentiles(r.get("ms") for r in rows),
                success=base.percentiles(r.get("ms") for r in success),
                failure=base.percentiles(r.get("ms") for r in failed),
                **_usage(rows, len(slots)))


def _pair(rows, cases):
    order = [(repeat, c["id"], m) for repeat in (1, 2) for i, c in enumerate(cases)
             for m in (METHODS if (i+repeat-1) % 2 == 0 else METHODS[::-1])]
    index = {}
    for r in rows:
        if not isinstance(r, dict) or type(r.get("repeat")) is not int:
            continue
        key = (r["repeat"], r.get("id"), r.get("method"))
        if key in order:
            index.setdefault(key, r)
    valid = len(rows) == len(order) and list(index) == order
    paired = dict(rows=[], lost=[], gained=[])
    for repeat in (1, 2):
        for c in cases:
            position = dict(id=c["id"], repeat=repeat)
            flags = {}
            for m in METHODS:
                r = index.get((repeat, c["id"], m))
                flags[m] = r.get("ok") if r and type(r.get("ok")) is bool else None
            paired["rows"].append({**position, **flags})
            if None not in flags.values() and flags["agent"] != flags["candidate"]:
                paired["lost" if flags["agent"] else "gained"].append(position)
    return index, paired, valid


def _blockers(old, new, paired):
    if old["incomplete"] or new["incomplete"]:
        yield "incomplete_or_error"
    for risk in ("source_errors", "unsupported"):
        if old[risk] or new[risk]:
            yield risk
    if paired["lost"]:
        yield "regression"
    if any(s["correct"] * 100 < 85 * s["expected"] for s in new["repeats"].values()):
        yield "quality"
    if new["correct"] < old["correct"] or new["groups"]["dual"] < old["groups"]["dual"]:
        yield "coverage"
    if not old["calls"] or new["calls"] is None or 100 * new["calls"] > 95 * old["calls"]:
        yield "calls"
    for key, reason in (("input", "input"), ("usd", "cost")):
        if None in (old[key], new[key]) or new[key] > old[key]:
            yield reason
    a, b = old["terminal"]["p95"], new["terminal"]["p95"]
    if None in (a, b) or Decimal(str(b)) * 100 > Decimal(str(a)) * 105:
        yield "p95"


def _verdicts(rows, fields, positions):
    """独立核对位置和标注。不能用重复位置补齐少掉的裁判结果。"""
    values = {}
    if not isinstance(rows, list):
        return values, False
    for row in rows:
        if not isinstance(row, dict):
            continue
        key = tuple(row.get(k) for k in fields)
        if (not all(type(x) is (int if k == "repeat" else str) for k, x in zip(fields, key))
                or key not in positions or key in values or row.get("issue", True) is not None
                or not _int(row.get("verdict"), 1)):
            continue
        if "kind" in fields and (not _int(row.get("expected"), 1) or row["expected"] != positions[key]):
            continue
        values[key] = row["verdict"]
    return values, len(values) == len(rows) == len(positions)


def _matches(reported, counts):
    return isinstance(reported, dict) and all(type(reported.get(k)) is int and reported[k] == v
                                              for k, v in counts.items())


def _judge(report, blockers):
    report = report if isinstance(report, dict) else {}
    control = report.get("controls")
    expected = {(key, kind): int(kind == "correct") for key in base.SEMANTIC
                for kind in ("correct", "wrong_fact", "wrong_item")}
    points, full = _verdicts(control.get("rows") if isinstance(control, dict) else None,
                             ("id", "kind"), expected)
    controls = dict(expected=len(expected), valid=len(points),
                    correct=sum(value == expected[k] for k, value in points.items()))
    calibrated = (report.get("calibrated") is True and full and points == expected
                  and _matches(control, controls))
    positions = {(key, method, repeat) for key in ("N01", "N03", "N09", "N11")
                 for method in METHODS for repeat in (1, 2)}
    votes, complete = _verdicts(report.get("results"), ("id", "method", "repeat"), positions)
    methods = {}
    for method in METHODS:
        scores = [v for (_, m, _), v in votes.items() if m == method]
        methods[method] = dict(expected=8, valid=len(scores), supported=sum(scores))
    claimed = report.get("methods")
    receipt = report.get("billing")
    metered = isinstance(receipt, dict) and "hit" in receipt and base._metered(receipt, 48)
    # 本协议一次判一个位置，无重试。保留分数但禁止不完整的裁判批次推荐。
    valid = (calibrated and complete and report.get("ragas") == "0.4.3"
             and metered and receipt["calls"] == len(positions)+len(expected)
             and isinstance(claimed, dict) and set(claimed) == set(METHODS)
             and all(_matches(claimed[m], methods[m]) for m in METHODS))
    if valid and methods["candidate"]["supported"] < methods["agent"]["supported"]:
        blockers.append("semantic_regression")
    elif not valid or report.get("passed") is not True:
        blockers.append("judge_incomplete")
    bill = {k: receipt[k] for k in ("calls", "input", "output", "hit", "usd")} if metered else None
    return dict(calibrated=calibrated, controls=controls, methods=methods, billing=bill,
                passed=valid and report.get("passed") is True
                and methods["candidate"]["supported"] >= methods["agent"]["supported"])


def evaluate(rows, judge):
    """只推荐候选，不切换配置。缺失位置不进入计费估算，仍占质量分母。"""
    cases = load_cases()
    rows = rows if isinstance(rows, (tuple, list)) else []
    index, paired, valid = _pair(rows, cases)
    methods = {}
    for method in METHODS:
        runs = {str(i): [(c, index.get((i, c["id"], method))) for c in cases] for i in (1, 2)}
        methods[method] = _summary(runs["1"] + runs["2"])
        methods[method]["repeats"] = {n: _summary(group) for n, group in runs.items()}
    blockers = [] if valid else ["pair_mismatch"]
    blockers.extend(_blockers(methods["agent"], methods["candidate"], paired))
    semantic = _judge(judge, blockers)
    return dict(methods=methods, paired=paired, semantic=semantic, blockers=blockers,
                recommend=not blockers, release=False)
