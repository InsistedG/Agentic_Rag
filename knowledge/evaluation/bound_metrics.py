"""按首批原件审计 Phase 14。对照和问答分开判分，技术失败不填为业务错误。"""
from collections import Counter
from datetime import timedelta
from hashlib import sha256
import re

from knowledge.test import live_phase14_probe as probe
from . import inference_run as guard

from . import bound_cases as cases
from . import inference_metrics as prior
from . import decision_metrics as decisions
from . import constraint_metrics as traces
from .live_benchmark import billing, percentiles
from .inference_metrics import expenses

COMMON = set("id method start end failed ok audit events calls input output hit usd".split())
FACT = COMMON | set(("repeat required action gold_hits sources source_errors tool_error unsupported proof "
                     "limit_ok ms path rounds retrieved checked tools reserved reported first_ms trace absent").split())
RULES = set(("semantic prerequisite waived required topic opposed prohibition permission subset exists scope "
             "unsafe exclusive condition within beyond unbound").split())
ABSTAIN = {"empty","no_progress","exhausted","insufficient","budget","unknown"}


def _audit(row,width):
    audit = row["audit"]
    if type(audit) is not list or row["method"]!="bound" and audit:
        return False
    counts = Counter()
    for a in audit:
        if type(a) is not dict or set(a)!={"slot","id","model","rule","final"}:
            return False
        slot = a["slot"]
        counts[slot] += 1
        if (type(slot) is not int or not 1<=slot<=width or counts[slot]>3 or type(a["id"]) is not int
                or a["id"]!=slot*10+counts[slot] or a["rule"] not in RULES
                or a["model"] not in ("fact","allow","block","outside","unclear")
                or a["final"] not in ("unknown","supports","refutes")):
            return False
    return True


def _proof(row,case):
    proof = row["proof"]
    if (not isinstance(proof,list) or type(row["sources"]) is not list or len(proof)>6
            or row["sources"]!=[p["cid"] for p in proof]
            or type(row["required"]) is not int or row["required"]!=len(case["gold"])
            or not decisions._int(row["gold_hits"],len(case["gold"]))):
        return False
    hit,opposed = set(),set()
    counts = Counter()
    for p in proof:
        s = p["slot"]
        counts[s] += 1
        if (set(p)!={"slot","cid","start","end","digest","target","polarity"} or counts[s]>3
                or not decisions._int(s,len(case["items"])-1) or type(p["target"]) is not bool
                or type(p["cid"]) is not str or not re.fullmatch("[0-9]{18}",p["cid"])
                or type(p["digest"]) is not str or not re.fullmatch("[0-9a-f]{64}",p["digest"])
                or not decisions._int(p["start"]) or not decisions._int(p["end"]) or p["start"]>=p["end"]
                or p["polarity"] not in ("supports","refutes")
                or p["target"] and (not case["gold"] or p["cid"]!=case["gold"][s])):
            return False
        if p["target"]:
            hit.add(s)
        if case["gold"] and p["polarity"]!=case["directions"][s]:
            opposed.add(s)
    return len(hit-opposed)==row["gold_hits"]


def _fact(row,case):
    width = len(case["items"])
    if (set(row)!=FACT or type(row["repeat"]) is not int or not prior._paid(row,row["calls"])
            or not decisions.base._complete(row) or not decisions.base._number(row["first_ms"])
            or any(not decisions._int(row[k]) for k in ("reserved","reported","checked","retrieved","source_errors"))
            or not decisions._int(row["rounds"],2) or type(row["tools"]) is not list or len(row["tools"])>6
            or any(t not in ("embedding","hyde","kg") for t in row["tools"])
            or row["action"] not in ABSTAIN|{"facts","restriction","clarify","conflict","round_limit",
                                             "verification_rejected","blocked"}
            or row["path"] not in ("agentic","fast","clarify") or (row["calls"]==0)!=(row["path"]=="clarify")
            or (row["action"]=="clarify")!=(row["path"]=="clarify")
            or not _audit(row,width) or not _proof(row,case) or not traces._trace(row,case)):
        return False
    if row["method"]=="bound":
        approved = Counter((a["slot"],a["final"]) for a in row["audit"] if a["final"]!="unknown")
        shown = Counter((p["slot"]+1,p["polarity"]) for p in row["proof"])
        if not shown<=approved or (row["action"]=="clarify" and row["audit"]):
            return False
        for t in row["trace"][-width:]:
            selected = [a for a in row["audit"] if a["slot"]==t["slot"]]
            if ((row["audit"] and len(selected)!=t["selected"][0])
                    or sum(a["final"]!="unknown" for a in selected)!=t["approved"][0]):
                return False

    absent = row["absent"]
    slots = {p["slot"] for p in row["proof"]}
    missing = [] if row["action"]=="clarify" else [s for s in range(width) if s not in slots]
    if absent!=missing or any(type(s) is not int for s in absent):
        return False
    expected = case["expected"]
    if row["unsupported"] is not (expected=="unknown" and bool(slots)):
        return False
    if expected=="unknown":
        correct = not slots and row["action"] in ABSTAIN and len(absent)==width
    elif expected=="clarify":
        correct = not slots and row["action"]=="clarify"
    else:
        correct = not absent and row["gold_hits"]==width and row["action"]==expected
    return row["ok"] is correct


def _controls(rows):
    jobs = list(cases.counterfactuals())
    if len(rows)!=len(jobs):
        return None
    methods = cases.METHODS[1:]
    hits = {m:{} for m in methods}
    for r,j in zip(rows,jobs,strict=True):
        if (set(r)!=COMMON|{"observed"} or r["id"]!=j["id"] or r["method"]!=j["method"]
                or r["failed"] is not False or r["observed"] not in ("refutes","supports","rejected","conflict")
                or r["ok"] is not (r["observed"]==j["expected"]) or not prior._paid(r,1)
                or not _audit(r,1)):
            return None
        if r["method"]=="bound":
            signs = {a["final"] for a in r["audit"]}-{"unknown"}
            observed = "conflict" if len(signs)>1 else next(iter(signs),"rejected")
            if len(r["audit"])!=len(j["lines"]) or observed!=r["observed"]:
                return None
        hits[r["method"]][r["id"]] = r["ok"]
    passed = {m:[f"P{i:02}" for i in range(1,17) if all(hits[m][f"P{i:02}{s}"] for s in "AB")] for m in methods}
    return dict(passed=passed,correct={k:sum(v.values()) for k,v in hits.items()},
                regressions=[k for k,v in hits["scoped"].items() if v and not hits["bound"][k]],
                gains=[k for k,v in hits["bound"].items() if v and not hits["scoped"][k]])


def flags(row,case):
    opposed = {p["polarity"] for p in row["proof"] if case["directions"] and
               p["polarity"]!=case["directions"][p["slot"]]}
    restriction = case["expected"]=="restriction"
    return dict(unsafe="supports" in opposed or restriction and row["action"]=="facts",
                opposed=bool(opposed),missed=restriction and not row["ok"],
                false_blocks="refutes" in opposed or not restriction and row["action"]=="restriction",
                unsupported=row["unsupported"])


def _cost(rows):
    return dict(first=percentiles(r["first_ms"] for r in rows),terminal=percentiles(r["ms"] for r in rows),
                **expenses(e for r in rows for e in r["events"]))


def _summary(rows,group):
    rounds = []
    for n in (1,2):
        sample = [r for r in rows if r["repeat"]==n]
        counts = Counter()
        for r,c in zip(sample,group,strict=True):
            counts.update(flags(r,c))
            counts["correct"] += r["ok"]
            counts[c["expected"]] += r["ok"]
            counts["dual"] += r["ok"] and r["required"]==2
            counts["hits"] += r["gold_hits"]
        rounds.append(dict(counts,**_cost(sample)))
    return dict(rounds=rounds,correct=sum(r["ok"] for r in rows),**_cost(rows))


def _compare(rows,group,blockers):
    quality = {m:_summary([r for r in rows if r["method"]==m],group) for m in cases.METHODS}
    proposed,previous = quality["bound"],quality["scoped"]
    rounds = proposed["rounds"]
    index = {(r["id"],r["repeat"],r["method"]):r["ok"] for r in rows}
    changes = []
    for m in cases.METHODS[:2]:
        if any(r["dual"]<s["dual"] for r,s in zip(rounds,quality[m]["rounds"])):
            blockers.add("coverage")
        for case in group:
            for n in (1,2):
                k = case["id"]
                ok = index[k,n,"bound"]
                if ok!=index[k,n,m]:
                    changes.append(dict(id=k,repeat=n,baseline=m,improved=ok))
    if any(not d["improved"] for d in changes):
        blockers.add("regression")
    if proposed["correct"]<=quality["agent"]["correct"] or any(r["correct"]<18 for r in rounds):
        blockers.add("accuracy")
    if any(r["missed"] or r["false_blocks"] for r in rounds):
        blockers.add("restrictions")
    for key in ("unsupported","unsafe"):
        if any(r[key] for r in rounds):
            blockers.add(key)
    if proposed["calls"]>previous["calls"]:
        blockers.add("calls")
    for metric,name in (("input","input"),("base_nano","cost")):
        if proposed[metric]*10>previous[metric]*11:
            blockers.add(name)
    if proposed["terminal"]["p95"]*10>previous["terminal"]["p95"]*11:
        blockers.add("latency")
    return quality,changes


def evaluate(rows,pairs,*,stopped=None):
    group = cases.load_cases()
    plan = list(cases.schedule(group))
    blockers = {"same_catalog","calibration"}
    stopped = stopped or {}
    if "facts" in stopped:
        blockers.add("execution")
    if len(rows)!=len(plan):
        blockers.add("incomplete")
    for r,(case,method,n) in zip(rows,plan):
        if type(r) is not dict or (r.get("id"),r.get("method"),r.get("repeat"))!=(case["id"],method,n):
            blockers.add("schedule")
        if not prior._try(_fact,r,case):
            blockers.add("execution")
    complete = not blockers.intersection({"execution","schedule","incomplete"})
    quality,changes = _compare(rows,group,blockers) if complete else (None,[])
    controls = None if "pairs" in stopped else prior._try(_controls,pairs)
    if not controls or controls["regressions"] or len(controls["passed"]["bound"])<15:
        blockers.add("controls")
    return dict(positions=len(rows),missing=max(0,len(plan)-len(rows)),pair_missing=max(0,64-len(pairs)),
                comparable=complete and controls is not None,quality=quality,changes=changes,
                controls=controls,blockers=sorted(blockers),recommend=False,release=False)


STOPS = guard.FATAL | {"recovery_failed","recovery_limit","corpus_changed","corpus_unverified",
                       "invalid_proof","accounting"}
META = set(("stage model identity positions expected limit complete postcheck stop sent sha256 start end "
            "preflight").split())


def _read(name):
    file = probe.ROOT/name
    if file.resolve()!=file.absolute() or not file.is_file():
        raise ValueError("invalid_path")
    payload = file.read_bytes().replace(b"\r\n",b"\n")
    if sha256(payload).hexdigest()!=probe.pins.PINNED.get(name):
        raise ValueError("unsealed")
    if name.endswith(".jsonl"):
        return [guard._decode(s) for s in payload.splitlines()]
    return guard._decode(payload)


def _health():
    count = sum(k.startswith("health/") for k in probe.pins.PINNED)
    if not 1<=count<=12:
        raise ValueError("missing_health")
    result = {}
    previous = None
    for i in range(1,count+1):
        name = f"{i:03}.json"
        h = _read("health/"+name)
        parts = h["checks"]
        if (set(h)!={"checks","model","ready"} or type(h["ready"]) is not bool
                or h["model"]!="deepseek-flash" or type(parts) is not list or not 1<=len(parts)<=3):
            raise ValueError("invalid_preflight")
        for j,r in enumerate(parts):
            events = r["events"]
            if (set(r)!={"name","events","correct"} or type(r["correct"]) is not bool
                    or r["name"]!=guard.CHECKS[j][0] or type(events) is not list or len(events)>1):
                raise ValueError("invalid_check")
            expenses(events)
            if events:
                stamp = guard._utc(events[0]["start"])
                if previous and stamp<=previous:
                    raise ValueError("check_order")
                previous = stamp
            passed = r["correct"] and bool(events) and events[0]["outcome"]=="ok" and events[0]["ms"]<=14000
            if passed!=(j<len(parts)-1 or h["ready"]):
                raise ValueError("check_result")
        if h["ready"] and not guard.valid(h,now=previous):
            raise ValueError("preflight_results")
        result[name] = h
    return result


def _preflights(meta,rows,checks,used,previous):
    refs = meta["preflight"]
    if type(refs) is not list or not 1<=len(refs)<=3 or refs[0]["before"]!=0:
        raise ValueError("missing_preflight")
    offset = -1
    for ref in refs:
        name,index = ref["name"],ref["before"]
        if (set(ref)!={"name","before"} or name not in checks or used and name<=max(used)
                or type(index) is not int or not offset<index<=len(rows)
                or index==len(rows) and meta["stop"]!="recovery_failed"):
            raise ValueError("invalid_preflight")
        group = checks[name]
        if index<len(rows):
            t = guard._utc(rows[index]["start"])
            if not guard.valid(group,now=t):
                raise ValueError("stale_health")
            first = guard._utc(group["checks"][0]["events"][0]["start"])
            last = guard._utc(group["checks"][-1]["events"][0]["start"])
            if not index:
                if (previous and first<previous) or last>guard._utc(meta["start"]):
                    raise ValueError("health_time")
            elif first<guard._utc(rows[index-1]["end"])+timedelta(seconds=60):
                raise ValueError("early_recovery")
        used.add(name)
        offset = index


def _dispatch(meta,rows):
    """按派发时的终止与冷却规则重放，不把最终成功率当作放行凭证。"""
    offsets = {v["before"] for v in meta["preflight"][1:]}
    paused = False
    faults = streak = 0
    halt = None
    for index,r in enumerate(rows):
        if halt or (index in offsets)!=paused:
            raise ValueError("unapproved_dispatch")
        if paused:
            paused = False
            faults = streak = 0
        for e in r["events"]:
            issue = e["outcome"]
            if e["sent"]:
                if paused or halt:
                    raise ValueError("continued_after_stop")
                streak = 0 if issue=="ok" else streak+1
                paused = streak>=2 or issue=="rate_limit"
            if issue=="circuit_open":
                paused = True
            if issue in guard.FATAL and not (paused and issue=="budget_blocked"):
                halt = halt or issue
        if meta["stage"]=="pairs" and (r.get("source_errors") or not r["failed"] and r["calls"]!=1):
            raise ValueError("control_record")
        if r.get("source_errors"):
            halt = halt or "invalid_proof"
        if r.get("limit_ok") is False and not r["failed"]:
            halt = halt or "accounting"
        technical = r["failed"] or r.get("tool_error") or any(e["outcome"]!="ok" for e in r["events"])
        faults = faults+1 if technical else 0
        paused = paused or faults>=2
    if halt and meta["stop"]!=halt:
        raise ValueError("unexpected_stop")


def _batch(stage,plan,checks,used,identity,previous):
    meta = _read(stage+"/manifest.json")
    rows = _read(stage+"/rows.jsonl")
    stop = meta["stop"]
    if (set(meta)!=META or meta["stage"]!=stage or meta["model"]!="deepseek-flash"
            or meta["identity"]!=identity or meta["sha256"]!=probe.pins.PINNED[stage+"/rows.jsonl"]
            or any(type(meta[k]) is not int for k in ("positions","expected","sent","limit"))
            or meta["limit"]!=probe.LIMITS[stage] or meta["expected"]!=len(plan)
            or not 1<=meta["positions"]==len(rows)<=len(plan)
            or stop is not None and stop not in STOPS
            or meta["complete"] is not (stop is None) or not stop and len(rows)!=len(plan)
            or meta["postcheck"] not in ("verified","corpus_changed","corpus_unverified")
            or not stop and meta["postcheck"]!="verified"
            or stop in ("corpus_changed","corpus_unverified") and meta["postcheck"]!=stop):
        raise ValueError("invalid_manifest")
    start,end = guard._utc(meta["start"]),guard._utc(meta["end"])
    if start>end or previous and start<previous:
        raise ValueError("batch_time")
    _preflights(meta,rows,checks,used,previous)
    paid = 0
    for r,position in zip(rows,plan):
        if ((r["id"],r["method"],r.get("repeat"))!=position
                or type(r.get("repeat")) is not type(position[2]) or type(r["events"]) is not list):
            raise ValueError("schedule")
        a,b = guard._utc(r["start"]),guard._utc(r["end"])
        if not start<=a<=b<=end or any(not a<=guard._utc(e["start"])<=b for e in r["events"]):
            raise ValueError("row_time")
        start = b
        expenses(r["events"])
        bill = billing([e["usage"] for e in r["events"] if e["sent"]])
        if (bill["calls"]>(1 if stage=="pairs" else 12)
                or any(type(r[k]) is not type(v) or r[k]!=v for k,v in bill.items())):
            raise ValueError("row_expenses")
        paid += bill["calls"]
    if paid!=meta["sent"] or paid>meta["limit"]:
        raise ValueError("batch_expenses")
    _dispatch(meta,rows)
    return meta,rows


def _load():
    identity = probe.identity()
    probe.registered()
    checks = _health()
    plans = {"pairs":[(j["id"],j["method"],None) for j in cases.counterfactuals()],
             "facts":[(c["id"],m,n) for c,m,n in cases.schedule(cases.load_cases())]}
    used,stopped,manifests = set(),{},{}
    groups = {}
    previous = None
    costs = {"health":[e for h in checks.values() for r in h["checks"] for e in r["events"]]}
    for stage,plan in plans.items():
        if stage+"/manifest.json" not in probe.pins.PINNED:
            stopped[stage] = "not_started"
            groups[stage],costs[stage] = [],[]
            continue
        meta,rows = _batch(stage,plan,checks,used,identity,previous)
        if meta["stop"]:
            stopped[stage] = meta["stop"]
        previous = guard._utc(meta["end"])
        manifests[stage],groups[stage] = meta,rows
        costs[stage] = [e for r in rows for e in r["events"]]
    costs["total"] = [e for batch in costs.values() for e in batch]
    ledgers = {k:expenses(v) for k,v in costs.items()}
    if ledgers["total"]["calls"]>1540 or ledgers["health"]["calls"]>36:
        raise ValueError("budget")
    summary = evaluate(groups["facts"],groups["pairs"],stopped=stopped)
    if any(not h["ready"] or k not in used for k,h in checks.items()):
        summary["blockers"] = sorted(set(summary["blockers"])|{"health"})
    return dict(**groups,identity=identity,health=checks,manifests=manifests,
                costs=ledgers,stopped=stopped,summary=summary)


def load():
    """只打开已登记的阶段原件，缺失行与未开跑的真实记录分别保留。"""
    try:
        return _load()
    except (KeyError,TypeError,IndexError,AttributeError,OverflowError,OSError) as exc:
        raise ValueError("invalid_records") from exc
