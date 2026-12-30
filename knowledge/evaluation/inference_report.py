"""Phase 13 单文件报告。只消费有来源的本地结果，永不启动真实模型。"""
from base64 import b64encode
from hashlib import sha256
import json
from pathlib import Path

from knowledge.test import live_phase13_probe as probe
from . import inference_cases as cases
from . import inference_judge as scoring
from . import inference_metrics as metrics
from .inference_run import ROOT, _batch, _health, _read
from .inference_pins import PINNED, PROTOCOL


def _retrieval(root,group):
    meta = _read(root,"retrieval/manifest.json")
    rows = _read(root,"retrieval/rows.jsonl")
    if (meta["model"] is not None or meta["calls"]!=0 or meta["cases"]!=cases.FINGERPRINT
            or meta["corpus"]!=cases.CORPUS or meta["ownership"]!=cases.OWNERS
            or meta["positions"]!=len(rows) or meta["sha256"]!=PINNED["retrieval/rows.jsonl"]):
        raise ValueError("different_retrieval")
    totals = dict(targets=0, fused=0, ranked=0, owned=0, base=0, focused=0)
    samples = []
    for c,r in zip(group,rows,strict=True):
        if (r["id"]!=c["id"] or (r["state"]=="measured" and
                [s["target"] for s in r["slots"] if s["target"]] != c["gold"])):
            raise ValueError("wrong_anchor")
        totals["targets"] += len(c["gold"])
        for slot in r["slots"]:
            if slot["target"]:
                for step in ("fused","ranked","owned","base","focused"):
                    totals[step] += bool(slot[step])
        samples.append(dict(c,retrieval=r))
    return dict(totals, measured=sum(r["state"]=="measured" for r in rows),
                clarified=sum(r["state"]=="clarify" for r in rows)), samples


def _observed(row,case,stop):
    fields = ("id","method","repeat","ms","calls","action","gold_hits","events","proof","trace")
    safe = {k:row.get(k) for k in fields}
    if not metrics._try(metrics._execution,row,case):
        result = "technical"
    elif stop in ("corpus_changed","corpus_unverified"):
        result = "unverified"
    else:
        result = "pass" if row["ok"] else "miss"
    return dict(safe,result=result)


def _calibration(rows):
    summary = []
    for row,job in zip(rows,scoring.calibration()):
        valid = (row["failed"] is False and row["issue"] is None and type(row["verdict"]) is int
                 and row["verdict"] in (0,1) and metrics._try(metrics._paid,row,1))
        expected = job["expected"]
        result = ("pass" if row["verdict"]==expected else "miss") if valid else "technical"
        summary.append(dict(id=job["id"],expected=expected,verdict=row["verdict"] if valid else None,
                            result=result,outcomes=[event["outcome"] for event in row["events"]]))
    return summary


def snapshot(root=ROOT):
    identity = probe.identity()
    if identity["protocol"]!=PROTOCOL or probe.fingerprint(root/"protocol.json")!=PROTOCOL:
        raise ValueError("unverified_protocol")
    group = cases.load_cases()
    retrieval,samples = _retrieval(root,group)
    checks = _health(root)
    events = [e for g in checks for c in g["checks"] for e in c["events"]]
    results,stopped,used,stages = {},{},set(),{}
    digest = None
    for stage in probe.LIMITS:
        results[stage],key = _batch(root,stage,checks,identity,digest,used=used,stopped=stopped)
        if stage=="facts":
            digest = key
        calls = [e for r in results[stage] for e in r["events"]]
        stages[stage] = metrics.expenses(calls)
        events.extend(calls)
    assessment = metrics.evaluate(*(results[k] for k in ("facts","pairs","controls","judge")),stopped=stopped)
    index = {c["id"]:c for c in group}
    dev = {c["id"]:c for c in cases.development()}
    development = [dict(_observed(r, dev[r["id"]], stopped.get("dev")),
                        question=dev[r["id"]]["question"]) for r in results["dev"]]
    return dict(phase=13,decision=assessment,health=checks,ledger=metrics.expenses(events),stages=stages,
                retrieval=retrieval,cases=samples,loopback=_read(root,"loopback.json"),protocol=PROTOCOL,
                development=development,calibration=_calibration(results["controls"]),
                business=[_observed(r,index[r["id"]],stopped.get("facts")) for r in results["facts"]],
                pairs=scoring.controls(),labels=[dict(id=r["id"],method=r["method"],observed=r["observed"],
                   failed=r["failed"] or not metrics._try(metrics._paid,r,1)) for r in results["pairs"]],
                stopped=stopped,progress={k:len(v) for k,v in results.items()})


def render(data):
    template = Path(__file__).with_name("inference_view.html").read_text("utf8")
    script = Path(__file__).with_name("inference_view.js").read_text("utf8")
    token = b64encode(sha256(script.encode()).digest()).decode()
    packet = json.dumps(data,ensure_ascii=False,allow_nan=False,separators=(",",":"))
    packet = packet.replace("&",r"\u0026").replace("<",r"\u003c").replace(">",r"\u003e")
    return template.replace("%%TOKEN%%",token).replace("%%SCRIPT%%",script).replace("%%DATA%%",packet)


if __name__=="__main__":
    report = render(snapshot())
    path = ROOT/"index.html"
    if path.is_symlink() or path.resolve()!=path.absolute():
        raise SystemExit("invalid_destination")
    path.write_text(report,encoding="utf8",newline="\n")
