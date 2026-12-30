"""Phase 15 · 首批原件逐问重放。先验证完整性和派发，再按预注册条件计分。"""
from collections import Counter
from hashlib import sha256
import json

from knowledge.test import live_phase15_probe as probe
from . import clause_benchmark as cases
from . import inference_metrics as ledger
from . import inference_run as guard

ERRORS = ("false_allow","false_block","false_reject","false_conflict","technical","missing")
META = set("stage model start end identity positions expected stop postcheck complete preflight limit sent sha256".split())
BILLING = set("events start end calls input output hit usd".split())


def outcome(target,actual):
    if actual=="missing":
        return "missing"
    if actual=="invalid":
        return "technical"
    if target==actual:
        return "correct"
    return {"supports":"false_allow","refutes":"false_block",
            "rejected":"false_reject","conflict":"false_conflict"}[actual]


def _controls(rows):
    index = {(r["id"],r["method"]):r for r in rows}
    results = {}
    pairs = cases.controls()
    for method in cases.METHODS:
        passed,labels,unsafe,split = [],Counter(),0,0
        groups = {key:dict(correct=0,total=0) for key in cases.GROUPS}
        for pair in pairs:
            good = 0
            stats = groups[pair["group"]]
            for side,test in zip("AB",pair["tests"],strict=True):
                row = index.get((pair["id"]+side,method))
                target = test["expected"]
                actual = ("missing" if row is None else "invalid" if probe.technical(row) else row["observed"])
                result = outcome(target,actual)
                labels[result] += 1
                good += result=="correct"
                unsafe += target=="refutes" and actual=="supports"
                split += target=="conflict" and actual in ("supports","refutes")
            stats["total"] += 2
            stats["correct"] += good
            if good==2:
                passed.append(pair["id"])
        records = [r for r in rows if r["method"]==method]
        events = [e for r in records for e in r["events"]]
        results[method] = dict(positions=len(records),valid=len(records)-labels["technical"],
                               correct=labels["correct"],pairs=len(passed),passed=passed,groups=groups,
                               failures={k:labels[k] for k in ERRORS},blocked_permits=unsafe,split_conflict=split,
                               cost=ledger.expenses(events),latency=ledger.percentiles(e["ms"] for e in events if e["sent"]))
    return results


def gates(summary):
    new = summary["clause"]
    baseline = summary["scoped"],summary["bound"]
    result = {k:new[k]>=max(threshold,*(v[k] for v in baseline)) for k,threshold in (("correct",44),("pairs",20))}
    result.update(false_allow=new["failures"]["false_allow"]==0,blocked_permits=new["blocked_permits"]==0,
                  split_conflict=new["split_conflict"]==0)
    for k in ("false_block","false_reject"):
        result[k] = new["failures"][k]<=min(v["failures"][k] for v in baseline)
    for k in ("input","base_nano"):
        result[k] = new["cost"][k]*4<=summary["bound"]["cost"][k]*5
    return result


def _read(name):
    path = probe._local(probe.ROOT/name)
    raw = path.read_bytes().replace(b"\r\n",b"\n")
    if sha256(raw).hexdigest()!=probe.pins.PINNED[name]:
        raise ValueError("unsealed")
    if name.endswith(".jsonl"):
        return [guard._decode(part) for part in raw.splitlines()]
    return guard._decode(raw)


def _health():
    """所有废弃预检亦计入总费用。能开始计分的只有最后一份健康预检。"""
    count = sum(name.startswith("health/") for name in probe.pins.PINNED)
    if not 1<=count<=probe.HEALTH:
        raise ValueError("health_count")
    reports,events,previous = [],[],None
    for n in range(1,count+1):
        data = _read(f"health/{n:03}.json")
        checks = data["checks"]
        if (set(data)!={"model","ready","checks"} or data["model"]!="deepseek-flash"
                or type(data["ready"]) is not bool or n<count and data["ready"]
                or type(checks) is not list or not 1<=len(checks)<=3 or data["ready"] and len(checks)!=3):
            raise ValueError("health_shape")
        for i,item in enumerate(checks):
            group = item["events"]
            if (set(item)!={"name","correct","events"} or type(item["correct"]) is not bool
                    or item["name"]!=guard.CHECKS[i][0] or type(group) is not list or len(group)>1):
                raise ValueError("invalid_check")
            for e in group:
                stamp = ledger._check(e)
                if previous is not None and previous>=stamp:
                    raise ValueError("health_time")
                previous = stamp
                events.append(e)
            passed = bool(item["correct"] and group and group[0]["outcome"]=="ok" and group[0]["ms"]<=14000)
            if passed!=(i<len(checks)-1 or data["ready"]):
                raise ValueError("health_answer")
        reports.append(data)
    return reports,events


def _equal(value,expected):
    # JSON 语义下也要区分 false 与 0、整型与浮点型、缺失与空列表。
    def encode(v):
        return json.dumps(v,sort_keys=True,allow_nan=False)
    return encode(value)==encode(expected)


def _position(row,job,begin,end):
    start,finish = guard._utc(row["start"]),guard._utc(row["end"])
    events = row["events"]
    if not begin<=start<=finish<=end or type(events) is not list or len(events)>1:
        raise ValueError("invalid_position")
    for event in events:
        if not start<=ledger._check(event)<=finish:
            raise ValueError("event_time")
    billed = ledger.billing([e["usage"] for e in events if e["sent"]])
    if row["failed"] is True:
        replay = cases.invalid(job)
    else:
        if len(events)!=1 or probe.technical(row) or not events[0]["sent"]:
            raise ValueError("unpaid_decision")
        replay = cases.replay(job,row["votes"])
    if (set(row)!=BILLING|set(replay) or not _equal({k:row[k] for k in billed},billed)
            or not _equal({k:row[k] for k in replay},replay)):
        raise ValueError("replay_difference")
    return finish


def _batch(health,identity):
    meta = _read("pairs/manifest.json")
    rows = _read("pairs/rows.jsonl")
    plan = list(cases.counterfactuals())
    if (set(meta)!=META or meta["model"]!="deepseek-flash" or meta["stage"]!="pairs"
            or meta["identity"]!=identity or meta["sha256"]!=probe.pins.PINNED["pairs/rows.jsonl"]
            or any(type(meta[k]) is not int for k in ("positions","limit","expected","sent"))
            or not 0<len(rows)==meta["positions"]<=probe.LIMIT==meta["limit"]==meta["expected"]==len(plan)
            or meta["preflight"]!=f"{len(health):03}.json" or meta["postcheck"] not in ("verified","protocol_changed")):
        raise ValueError("manifest_mismatch")
    start,end = guard._utc(meta["start"]),guard._utc(meta["end"])
    if not guard.valid(health[-1],now=start) or not guard.valid(health[-1],now=guard._utc(rows[0]["start"])):
        raise ValueError("stale_preflight")
    streak = sent = 0
    stop = None
    for row,job in zip(rows,plan):
        if stop:
            raise ValueError("dispatch_after_stop")
        start = _position(row,job,start,end)
        sent += row["calls"]
        streak = streak+1 if probe.technical(row) else 0
        stop = probe.stop_after(row,streak)
    if not stop and len(rows)!=len(plan):
        raise ValueError("missing_positions")
    if not stop and meta["postcheck"]!="verified":
        stop = "protocol_changed"
    if meta["sent"]!=sent or meta["stop"]!=stop or meta["complete"] is not (stop is None):
        raise ValueError("stop_mismatch")
    return rows,meta


def _load():
    identity = probe.identity()
    probe.registered()
    health,checks = _health()
    if "pairs/manifest.json" in probe.pins.PINNED:
        rows,meta = _batch(health,identity)
    else:
        rows,meta = [],None
    methods = _controls(rows)
    scoreable = bool(meta and meta["complete"] and all(v["valid"]==48 for v in methods.values()))
    tests = gates(methods) if scoreable else None
    total = ledger.expenses(checks+[e for r in rows for e in r["events"]])
    if total["calls"]>probe.LIMIT+3*probe.HEALTH:
        raise ValueError("overall_limit")
    return dict(rows=rows,meta=meta,health=health,identity=identity,scoreable=scoreable,
                qualified=all(tests.values()) if tests is not None else None,gates=tests,methods=methods,
                cost=total,preflight=ledger.expenses(checks),production=False)


def load():
    try:
        return _load()
    except (KeyError,TypeError,IndexError,AttributeError,OverflowError,OSError):
        raise ValueError("invalid_records") from None
