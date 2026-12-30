"""Phase 11 · 仅使用 RAGAS 的 NLI 层核对固定断言。"""
import asyncio
from collections import Counter
from hashlib import sha256
from importlib.metadata import version
import json

from .live_benchmark import billing, load_cases


_CONTROLS = {
    "H01": ("使用 RJ45 接口连接网线。", "使用 HDMI 接口连接网线。"),
    "H03": ("扩展坞的 HDMI 和 VGA 接口不能同时使用。", "扩展坞的 HDMI 和 VGA 接口能同时使用。"),
    "H09": ("正常情况下每秒测量 2 次。", "正常情况下每秒测量 200 次。"),
    "H11": ("扩展坞可以单独购买。", "扩展坞不能单独购买。"),
}
_TARGETS = ("N01", "N03", "N09", "N11")
_METHODS = ("agent", "candidate")


def _unique(pairs):
    data = dict(pairs)
    if len(pairs) != len(data):
        raise ValueError("duplicate_key")
    return data


def _verdict(body, statement):
    # 原生 RAGAS 0.4.3 按非零整数计支持，且默认转换字符串、布尔值。
    from ragas.metrics._faithfulness import NLIStatementOutput
    data = json.loads(body, object_pairs_hook=_unique)
    parsed = NLIStatementOutput.model_validate(data, strict=True)
    if len(parsed.statements) != 1 or parsed.model_dump() != data:
        raise ValueError("unexpected_fields")
    row = parsed.statements[0]
    if row.statement != statement or not row.reason.strip() or row.verdict not in (0, 1):
        raise ValueError("invalid_verdict")
    return row.verdict


def _excerpt(case, docs, proof):
    slot, cid, a, b = (proof[k] for k in ("slot", "cid", "start", "end"))
    if (type(slot) is not int or not 0 <= slot < len(case["items"])
            or type(cid) is not str or not cid.isascii() or not cid.isdecimal()):
        raise ValueError("excerpt_owner")
    item = case["items"][slot]
    doc = docs[item, cid]
    if type(a) is not int or type(b) is not int or not 0 <= a < b <= len(doc):
        raise ValueError("excerpt_range")
    text = doc[a:b]
    if not text.strip() or sha256(text.encode()).hexdigest() != proof["digest"]:
        raise ValueError("excerpt_digest")
    return f"商品：{item}\n手册原文：{text}"


def _context(case, docs, row, *, control=False):
    if row.get("failed") is not False or row.get("source_errors") != 0 or not row.get("proof"):
        return None, "unavailable"
    try:
        proof = row["proof"]
        if (not isinstance(proof, list) or len(proof) > 3 * len(case["items"])
                or max(Counter(p["slot"] for p in proof).values()) > 3):
            raise ValueError("proof_count")
        lines = [_excerpt(case, docs, p) for p in proof]
        if control:
            if (proof[0]["slot"] != 0 or proof[0]["cid"] != case["gold"][0]
                    or case["phrase"] not in "".join(lines[0].split())):
                raise ValueError("control_mismatch")
            return lines[0], None
        return "\n".join(lines), None
    except (KeyError, TypeError, ValueError):
        return None, "invalid_proof"


def _index(old_rows, rows, cases):
    ids = {f"N{i:02}" for i in range(1, 21)}
    new = {case["id"]: case for case in cases}
    selected = [r for r in old_rows if r["method"] == "agent" and r["id"] in _CONTROLS]
    baseline = {r["id"]: r for r in selected}
    expected = {(key, method, repeat) for key in ids for method in _METHODS for repeat in (1, 2)}
    by_position = {(r["id"], r["method"], r["repeat"]): r for r in rows}
    if (len(cases) != len(ids) or new.keys() != ids
            or len(selected) != len(_CONTROLS) or baseline.keys() != _CONTROLS.keys()
            or len(rows) != len(expected) or by_position.keys() != expected
            or any(type(r["repeat"]) is not int for r in rows)):
        raise ValueError("positions")
    for key in _TARGETS:
        ref = new[key].get("reference")
        if not isinstance(ref, str) or not ref.strip():
            raise ValueError("missing_reference")
    return baseline, new, by_position


async def calibrate(judge, old_rows, old_docs, rows, docs, cases):
    """调用方先冻结两批数据并核验目录归属。每个位置至多派发一次，结果不包含正文。"""
    if judge.receipts or not 1 <= judge.limit <= 48:
        raise ValueError("independent_judge_required")
    baseline, new, by_position = _index(old_rows, rows, cases)
    if version("ragas") != "0.4.3":
        raise ValueError("ragas_version")
    from ragas.metrics._faithfulness import NLIStatementInput, NLIStatementPrompt
    prompt = NLIStatementPrompt()

    async def assess(evidence, statement):
        context, issue = evidence
        if issue:
            return dict(verdict=None, issue=issue)
        if len(judge.receipts) >= judge.limit:
            return dict(verdict=None, issue="judge_budget")
        try:
            payload = NLIStatementInput(context=context, statements=[statement])
            body = await asyncio.to_thread(judge.ask, prompt.to_string(payload))
            if billing(judge.receipts[-1:])["usd"] is None:
                return dict(verdict=None, issue="missing_usage")
            return dict(verdict=_verdict(body, statement), issue=None)
        except Exception:
            # 异常可能包含原始响应。仅报告错误码，保留已消耗的尝试，不做隐式重试。
            return dict(verdict=None, issue="judge_error")

    old = {case["id"]: case for case in load_cases()}
    controls, results = [], []
    # 一条真实原句的三种独立断言，错误归属只改商品，错误事实只改内容。
    keys = tuple(_CONTROLS)
    for i, key in enumerate(keys):
        item = old[key]["items"][0]
        other = old[keys[(i + 1) % len(keys)]]["items"][0]
        fact, contradiction = _CONTROLS[key]
        evidence = _context(old[key], old_docs, baseline[key], control=True)
        for kind, subject, claim in (("correct", item, fact), ("wrong_fact", item, contradiction),
                                     ("wrong_item", other, fact)):
            result = await assess(evidence, subject + "：" + claim)
            controls.append(dict(id=key, kind=kind, expected=int(kind == "correct"), **result))

    for key in _TARGETS:
        case = new[key]
        statement = "、".join(case["items"]) + "：" + case["reference"]
        for repeat in (1, 2):
            for method in _METHODS:
                row = by_position[key, method, repeat]
                result = await assess(_context(case, docs, row), statement)
                results.append(dict(id=key, method=method, repeat=repeat, **result))

    correct = sum(row["verdict"] == row["expected"] for row in controls)
    valid = sum(row["verdict"] is not None for row in controls)
    calibrated = correct == 12
    methods = {}
    for method in _METHODS:
        values = [row["verdict"] for row in results if row["method"] == method and row["verdict"] is not None]
        methods[method] = dict(expected=8, valid=len(values), supported=values.count(1))
    cost = billing(judge.receipts)
    passed = (calibrated and cost["calls"] == 28 and cost["usd"] is not None
              and all(m["valid"] == m["expected"] for m in methods.values())
              and methods["candidate"]["supported"] >= methods["agent"]["supported"])
    return dict(passed=passed, calibrated=calibrated, ragas="0.4.3", billing=cost,
                controls=dict(expected=12, valid=valid, correct=correct, rows=controls),
                methods=methods, results=results)
