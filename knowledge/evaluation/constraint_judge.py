"""按真实原句复核裁判。控制组可以检查指代，正式评分只看已发布引文。"""
from hashlib import sha256
from importlib.metadata import version
from pathlib import Path

from knowledge.services.live_manual_service import private_agent_text
from . import live_benchmark as base
from . import live_calibration as nli
from .constraint_benchmark import METHODS, load_cases, schedule

ROOT = Path(__file__).parent / "reports/phase12"
TARGETS = ("Q01", "Q02", "Q04", "Q07", "Q08", "Q10", "Q12", "Q14")
_CONDITIONS = {
    "C01": ("测试屏甲", "影院模式下禁止手动调色，退出影院模式后可手动调色。",
            "影院模式下不允许手动调色。", "影院模式下可以手动调色。", "退出影院模式后不允许手动调色。"),
    "C02": ("测试主机乙", "接通外部电源时无需额外安装即可使用扩展接口。仅用电池时该接口关闭。",
            "外部供电时可免安装使用扩展接口。", "外部供电时扩展接口无法使用。", "仅用电池时可免安装使用扩展接口。"),
}


def positions():
    for key in (*nli._CONTROLS, *_CONDITIONS):
        yield key, "correct", 1
        yield key, "wrong_fact", 0
        yield key, "wrong_item" if key in nli._CONTROLS else "wrong_condition", 0


def _preceding(doc, start):
    # 不把后文、页面其它段落或相邻商品加入锚点。
    if not start or doc[start-1] not in "\n\r":
        return ""
    lines = doc[:start].rstrip("\r\n").splitlines()
    text = lines[-1].strip() if lines else ""
    if (5 <= len(text) <= 160 and text.isprintable() and text.endswith(("。", "！", "."))
            and not text.startswith(("#","![","<")) and not private_agent_text(text)):
        return text
    return ""


def _controls(rows, docs):
    old = {c["id"]: c for c in base.load_cases()}
    keys = tuple(nli._CONTROLS)
    selected = [r for r in rows if r["method"] == "agent" and r["id"] in keys]
    index = {r["id"]: r for r in selected}
    if len(selected) != len(keys) or index.keys() != set(keys):
        raise ValueError("control_positions")
    jobs, anchors = [], {}
    for i, key in enumerate(keys):
        case, row = old[key], index[key]
        context, issue = nli._context(case, docs, row, control=True)
        if issue or type(row["source_errors"]) is not int or private_agent_text(context):
            raise ValueError("control_source")
        item = case["items"][0]
        proof = row["proof"][0]
        prefix = _preceding(docs[item, proof["cid"]], proof["start"])
        anchors[key] = dict(length=len(prefix), digest=sha256(prefix.encode()).hexdigest())
        if prefix:
            context = "同片紧邻前文："+prefix+"\n"+context
        good, bad = nli._CONTROLS[key]
        other = old[keys[(i+1) % len(keys)]]["items"][0]
        jobs.extend((context, subject+"："+statement) for subject, statement in
                    ((item,good), (item,bad), (other,good)))
    for item, evidence, good, bad, changed in _CONDITIONS.values():
        jobs.extend(("商品："+item+"\n手册原文："+evidence, item+"："+claim) for claim in (good,bad,changed))
    return jobs, anchors


def _ask(judge, jobs):
    if version("ragas") != "0.4.3":
        raise ValueError("ragas_version")
    from ragas.metrics._faithfulness import NLIStatementInput, NLIStatementPrompt
    prompt = NLIStatementPrompt()
    for context, claim in jobs:
        try:
            request = NLIStatementInput(context=context, statements=[claim])
            text = judge.ask(prompt.to_string(request))
            if base.billing(judge.receipts[-1:])["usd"] is None:
                yield dict(verdict=None, issue="missing_usage")
            else:
                yield dict(verdict=nli._verdict(text, claim), issue=None)
        except Exception:
            yield dict(verdict=None, issue="judge_error")


def calibrate(judge, rows, docs):
    jobs, anchors = _controls(rows, docs)
    if judge.receipts or judge.limit != len(jobs):
        raise ValueError("control_budget")
    results = [dict(id=k, kind=kind, expected=expected, **result)
               for (k, kind, expected), result in zip(positions(), _ask(judge, jobs), strict=True)]
    correct = sum(r["verdict"] == r["expected"] for r in results)
    return dict(ragas="0.4.3", calibrated=correct == 18, anchors=anchors,
                controls=dict(expected=18, valid=sum(r["verdict"] is not None for r in results),
                              correct=correct, rows=results), billing=base.billing(judge.receipts))


def assess(judge, rows, docs, cases):
    # 只在已经核对批次和语料指纹的入口调用。严格按盲测时的题序和轮次取证。
    if (cases != load_cases() or any(type(r.get("repeat")) is not int for r in rows)
            or [(r.get("id"),r.get("method"),r["repeat"]) for r in rows]
            != [(c["id"],m,n) for c,m,n in schedule(cases,2)]):
        raise ValueError("judge_positions")
    by_id = {c["id"]:c for c in cases}
    answers = [r for r in rows if r["id"] in TARGETS]
    if len(answers) != 48 or judge.receipts or judge.limit != 48:
        raise ValueError("judge_positions")
    votes, jobs, pending = [], [], []
    for row in answers:
        case = by_id[row["id"]]
        record = {k:row[k] for k in ("id","method","repeat")}
        votes.append(record)
        if row["failed"] is not False or row["tool_error"] is not False or row["source_errors"] != 0:
            record.update(verdict=None,issue="unavailable")
            continue
        if row["proof"] == [] and row["sources"] == []:
            record.update(verdict=0, issue="no_evidence")
            continue
        context, issue = nli._context(case, docs, row)
        if issue or private_agent_text(context) or [p["cid"] for p in row["proof"]] != row["sources"]:
            record.update(verdict=None,issue="invalid_proof")
            continue
        statement = "、".join(case["items"])+"："+case["reference"]
        jobs.append((context,statement))
        pending.append(record)
    for record, result in zip(pending, _ask(judge,jobs), strict=True):
        record.update(result)
    return dict(ragas="0.4.3", billing=base.billing(judge.receipts), results=votes)
