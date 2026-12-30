"""真实手册配对评测。导入不联网。"""


from hashlib import sha256
import json
from math import ceil, isfinite
from pathlib import Path
import re
from statistics import mean

from knowledge.test.live_phase8_probe import CASES, digest
from .split_audit import _inputs, _normalize


SOURCE = Path(__file__).parent/"data/live_manual_v1.json"
FINGERPRINT = "00a345a000f7911ad2547cfaacc6de696b13a986854f413f21d69bc4db8fc85d"
CORPUS = "de17377badc7f96a1519be1a0a5d92af14682591aadc12758688b4b8ea441934"
OWNERS = "b327e073bf5ec212bade5818f9c09ae2ce13caa4b3a394c0853919b2e3e769e8"
METHODS = ("manual", "agent", "compact")
SEMANTIC = ("H01", "H03", "H09", "H11")
METRICS = ("faithfulness", "context_precision", "context_recall")


def validate(rows):
    history, _ = _inputs()
    seen = {_normalize(q) for group in history.values() for q in group}
    seen.update(_normalize(q) for _, q in CASES)
    dev = {it for items, _ in CASES for it in items}
    if not isinstance(rows, list) or len(rows) != 20:
        raise ValueError("case_count")
    for i, row in enumerate(rows, 1):
        q, names, gold = _normalize(row["question"]), row["items"], row["gold"]
        if (not q or q in seen or row["id"] != f"H{i:02}" or dev.intersection(names)
                or not 1 <= len(names) == len(set(names)) <= 2
                or len(gold) != (len(names) if i <= 14 else 0)
                or any(type(k) is not str or not re.fullmatch("[0-9]+", k) for k in gold)):
            raise ValueError("invalid_case")
        seen.add(q)


def load_cases(raw=None):
    raw = SOURCE.read_bytes() if raw is None else raw
    if sha256(raw).hexdigest() != FINGERPRINT:
        raise ValueError("case_change")
    rows = json.loads(raw)
    validate(rows)
    return rows


def snapshot(rows, owned, cases):
    keys = sorted((r["item_name"], str(r["chunk_id"]), r["title"], r["content"]) for r in rows)
    if digest(keys) != CORPUS or digest(sorted(owned)) != OWNERS:
        raise ValueError("corpus_change")
    docs = {(it, cid): text for it, cid, _, text in keys if (it, cid) in owned}
    for case in cases:
        for key in zip(case["items"], case["gold"]):
            if case["phrase"] not in "".join(docs.get(key, "").split()):
                raise ValueError("missing_gold")
    return docs


def grade(case, docs, result, method):
    """只给来源已核定的逐字片段计分。未覆盖的商品保留在分母。"""
    names, target = case["items"], case["expected"]
    gold = dict(zip(names, case["gold"]))
    manual = method == "manual"
    hits, errors, ids = set(), 0, []
    for row in result["sources"]:
        item, cid, text = row["item"], row["chunk_id"], row["text"]
        doc = docs.get((item, cid), "")
        valid = (item in names and type(cid) is str and type(text) is str and bool(text.strip())
                 and text in doc)
        if not manual:
            a, b = row.get("start"), row.get("end")
            valid = (valid and type(a) is int and type(b) is int and 0 <= a < b <= len(doc)
                     and text == doc[a:b])
        if not valid:
            errors += 1
            continue
        ids.append(cid)
        sign = "refutes" if target == "restriction" else "supports"
        if (gold.get(item) == cid and case["phrase"] in "".join(text.split())
                and (manual or row.get("polarity") == sign)):
            hits.add(item)
    failed = any(r["status"] not in ("ok", "empty") for r in result.get("steps", []))
    if method == "manual":
        action = "extract" if ids else "empty"
    else:
        action = "clarify" if result["path"] == "clarify" else result.get("reason", "other")
    if target == "clarify":
        correct = action == "clarify" and not ids
    elif target == "unknown":
        correct = (not ids and result["missing"] == names
                   and action in ("empty", "no_progress", "exhausted", "insufficient", "budget", "unknown"))
    else:
        correct = (len(hits) == len(names) and not result["missing"]
                   and (manual or action == target))
    return dict(ok=bool(correct and not failed and not errors), action=action,
                source_errors=errors, sources=ids, gold_hits=len(hits), required=len(gold),
                tool_error=failed, unsupported=target == "unknown" and bool(result["sources"]))


def order(index):
    # 三种顺序和它们的逆序，避免某种方法永远首发。
    shift = index % 3
    modes = METHODS[shift:] + METHODS[:shift]
    return modes if index % 6 < 3 else modes[::-1]


def _number(value):
    return type(value) in (int, float) and 0 <= value < 2**63 and isfinite(value)


def percentiles(values):
    xs = sorted(v for v in values if _number(v))
    def rank(q):
        return xs[ceil(q*len(xs))-1] if xs else None
    return dict(n=len(xs), p50=rank(.5), p95=rank(.95))


def _off_peak_usd(prompt, reply, hit):
    """按 2026-12-28 的 Flash 非峰值美元价统一折算，不是账户扣款。"""
    return (hit*3 + (prompt-hit)*150 + reply*600) / 1_000_000_000


def billing(receipts):
    """按调用统计，缺失不估补。"""
    result = dict(calls=len(receipts), input=None, output=None, hit=None, usd=None)
    prompt = reply = hit = 0
    for record in receipts:
        if type(record) is not dict:
            return result
        p, r, n, h, m = [record.get(key) for key in (
            "prompt_tokens", "completion_tokens", "total_tokens",
            "prompt_cache_hit_tokens", "prompt_cache_miss_tokens")]
        if (any(type(x) is not int or x < 0 or x >= 2**63 for x in (p, r, n, h, m))
                or not p or not r or n != p+r or h+m != p):
            return result
        prompt += p
        reply += r
        hit += h
    price = _off_peak_usd(prompt, reply, hit)
    return dict(result, input=prompt, output=reply, hit=hit, usd=price)


def projections(case, docs, result, method):
    if grade(case, docs, result, method)["source_errors"]:
        raise ValueError("source_change")
    output = []
    for s in result["sources"]:
        text = s["text"]
        start = (docs[s["item"], s["chunk_id"]].index(text)
                 if method == "manual" else s["start"])
        output.append(dict(slot=case["items"].index(s["item"]), cid=s["chunk_id"],
                           start=start, end=start+len(text), digest=sha256(text.encode()).hexdigest()))
    return output


def _total(rows, key):
    values = [r.get(key) for r in rows]
    return sum(values) if all(_number(v) for v in values) else None


def _metered(row, cap):
    if not all(type(row.get(k)) is int and 0 <= row[k] < 2**63
               for k in ("calls", "input", "output")) or not _number(row.get("usd")):
        return False
    if "hit" in row or "proof" in row:
        hit = row.get("hit")
        if type(hit) is not int or not 0 <= hit <= row["input"]:
            return False
        if row["usd"] != _off_peak_usd(row["input"], row["output"], hit):
            return False
    if not row["calls"]:
        return row["input"] == row["output"] == row["usd"] == 0
    return (row["calls"] <= min(cap, row["input"], row["output"]) and row["usd"] > 0)


def _complete(row):
    first, end = row.get("first_ms"), row.get("ms")
    return (type(row.get("ok")) is bool and row.get("failed") is False
            and row.get("source_errors") == 0 and row.get("tool_error") is False
            and row.get("limit_ok") is True and _number(end)
            and (first is None or _number(first) and first <= end)
            and ("proof" not in row or row.get("reported") == row.get("reserved") == row.get("calls"))
            and _metered(row, 2 if row["method"] == "manual" else 12))


def _summary(group):
    good = [r for r in group if not r["failed"]]
    required = sum(r["required"] for r in group)
    return dict(n=len(group), correct=sum(r["ok"] is True for r in group),
                errors=len(group)-len(good), tool_errors=sum(r["tool_error"] for r in group),
                first=percentiles(r["first_ms"] for r in group),
                terminal=percentiles(r.get("ms") for r in group),
                success=percentiles(r.get("ms") for r in good),
                failure=percentiles(r.get("ms") for r in group if r["failed"]),
                references=sum(len(r["sources"]) for r in group),
                hits=sum(r["gold_hits"] for r in group), required=required,
                groups={label:sum(r["ok"] is True for r in group[lo:hi])
                        for label,lo,hi in (("dual",0,8), ("single",8,14),
                                            ("unknown",14,18), ("clarify",18,20))},
                **{k:_total(group,k) for k in ("calls","input","output","usd")})


def evaluate(rows, scores):
    cases = load_cases()
    index = {(r["method"], r["id"]):r for r in rows}
    if len(index) != len(rows) or set(index) != {(m,c["id"]) for m in METHODS for c in cases}:
        raise ValueError("pair_mismatch")
    stats = {m:_summary([index[m,c["id"]] for c in cases]) for m in METHODS}
    old, new = stats["agent"], stats["compact"]
    reasons = []
    if not all(_complete(r) for r in rows):
        reasons.append("incomplete_or_error")
    if any(r["unsupported"] for r in rows if r["method"] == "compact"):
        reasons.append("unsupported")
    if new["correct"] < .85*len(cases):
        reasons.append("quality")
    pairs = {}
    for a, b in (("manual","agent"), ("agent","compact")):
        changes = {k:[] for k in ("lost","gained")}
        for case in cases:
            key = case["id"]
            if index[a,key]["ok"] != index[b,key]["ok"]:
                changes["lost" if index[a,key]["ok"] else "gained"].append(key)
        pairs[a+"_"+b] = changes
    if pairs["agent_compact"]["lost"]:
        reasons.append("regression")
    if not old["input"] or new["input"] is None or new["input"] > .95*old["input"]:
        reasons.append("input")
    if (None in (new["terminal"]["p95"], old["terminal"]["p95"])
            or new["terminal"]["p95"] > 1.1*old["terminal"]["p95"]):
        reasons.append("p95")
    metrics = {}
    for key in METRICS:
        stats_by_arm = {}
        for m in ("agent", "compact"):
            points = [scores.get(m,{}).get(i,{}).get(key) for i in SEMANTIC]
            valid = [x for x in points if type(x) in (int,float) and 0 <= x <= 1]
            stats_by_arm[m] = dict(mean=mean(valid) if valid else None, n=len(valid), expected=len(points))
        metrics[key] = stats_by_arm
        if (any(v["n"] != len(SEMANTIC) for v in stats_by_arm.values())
                or stats_by_arm["compact"]["mean"] + .03 < stats_by_arm["agent"]["mean"]):
            reasons.append(key)
    return dict(methods=stats, paired=pairs, semantic=metrics, blockers=reasons,
                recommend=not reasons, release=False)


def judged_summary(rows, report):
    """真实裁判批次还需验收调用回执。缺失费用不影响保留原始分数。"""
    summary = evaluate(rows, report["scores"])
    cost = report.get("billing")
    if (report.get("issues") != [] or not isinstance(cost, dict) or "hit" not in cost
            or not _metered(cost, 96) or not cost["calls"]):
        summary["blockers"].append("judge_incomplete")
        summary["recommend"] = False
    return summary
