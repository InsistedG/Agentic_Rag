"""只将已核验的评测题、判读、原片指针和费用汇总带入离线页。"""
from base64 import b64encode
from hashlib import sha256
import json
from pathlib import Path

from . import trial_cases as cases, trial_metrics as metrics
from .clause_report import write


def _row(row, *, business):
    keys = ("id","method","failed")
    if business:
        keys += ("repeat","ok","absent","proof","links","trace","audit","ms","action","rounds","tools",
                 "first_ms","gold_hits","required","unsupported","tool_error","source_errors","link_errors")
    else:
        keys += ("observed","votes","audit")
    events = row["events"]
    result = {k:row.get(k) for k in keys}
    if business and row["failed"]:
        result["failure"] = row.get("failure") if row.get("failure") in (
            "service_unavailable","service_timeout","service_rejected","service_other","measurement") else "failed"
    result["cost"] = metrics.expenses(events)
    result["technical"] = metrics._technical(row) if business else row["failed"]
    if not business:
        result["ms"] = next((e["ms"] for e in events if e["sent"]),None)
    return result


def diagnostics(rows):
    """固定分母下的四类位置。即使出现技术故障也不把它当作缺证或拒答。"""
    seen = set()
    result = {m:[dict(passed=0,miss=0,fault=0,pending=20) for _ in range(2)] for m in cases.METHODS}
    valid = {c["id"] for c in cases.load_cases()}
    for row in rows:
        q,m,n = key = row["id"],row["method"],row["repeat"]
        if (q not in valid or m not in result or type(n) is not int or n not in (1,2)
                or key in seen or type(row["ok"]) is not bool or type(row["technical"]) is not bool
                or row["ok"] and row["technical"]):
            raise ValueError("invalid_position")
        seen.add(key)
        counts = result[m][n-1]
        counts["fault" if row["technical"] else "passed" if row["ok"] else "miss"] += 1
        counts["pending"] -= 1
    return result


def snapshot():
    batch = metrics.load()
    summary = batch["summary"]
    quality = summary["quality"]
    gates = metrics.fact_gates(quality, summary["changes"]) if quality else {}
    checks = [{"name":n,"ready":h["ready"],"count":len(h["checks"])} for n,h in batch["health"].items()]
    facts = [_row(r,business=True) for r in batch["facts"]]
    return dict(cases=cases.load_cases(), controls=cases.controls(), summary=summary, gates=gates,
                pairs=[_row(r,business=False) for r in batch["pairs"]],
                facts=facts, diagnostics=diagnostics(facts),
                health=checks, costs=batch["costs"], evidence=batch["evidence"], stopped=batch["stopped"],
                identity=batch["identity"], pins={**metrics.probe.pins.PINNED,"evidence.json":metrics.probe.pins.EVIDENCE})


def render(data):
    view = Path(__file__).with_name("trial_view.html").read_text("utf8")
    script = Path(__file__).with_name("trial_view.js").read_text("utf8")
    style = view.split("<style>")[1].split("</style>")[0]
    for key,source in (("%%STYLE%%",style),("%%TOKEN%%",script)):
        view = view.replace(key,b64encode(sha256(source.encode()).digest()).decode())
    packet = json.dumps(data,ensure_ascii=False,allow_nan=False,separators=(",",":"))
    packet = packet.translate({ord(c):"\\u%04x"%ord(c) for c in "&<>\u2028\u2029"})
    return view.replace("%%SCRIPT%%",script).replace("%%DATA%%",packet)


if __name__=="__main__":
    print(write(metrics.probe.ROOT/"index.html",render(snapshot())))
