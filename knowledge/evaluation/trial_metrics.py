"""Phase 17 · 逐位置重算，分开记录首批请求、三组结论与发布原片。"""
from collections import Counter
from hashlib import sha256
import re

from knowledge.test import live_phase17_probe as probe
from . import bound_metrics as old, clause_metrics as earlier, inference_metrics as ledger
from . import trial_cases as cases, trial_review as reviews
from .inference_metrics import expenses
from .live_benchmark import percentiles


CHECKS = set(("drive path place key count time resolution measure size rate slot card port open missing invalid "
              "unchanged exact_limit extra_claim limited_family same_family scope_mismatch button_mismatch "
              "same_button untrusted").split())
RULES = old.RULES | {"ambiguous","source_fact","blocked_step","untrusted","tentative"}
SIGNS = {"supports","refutes","unknown"}
VOTES = {"fact","allow","block","unclear","outside"}


def _links(row,case):
    links,audit = row["links"],row["audit"]
    if (type(links) is not list or type(audit) is not list or type(row["link_errors"]) is not int
            or row["link_errors"]!=0 or row["method"] not in cases.METHODS):
        return False
    if row["method"]!="field" and audit:
        return False
    width = len(case["items"])
    trace = row["trace"][-width:]
    expected = [t["slot"]*10+i for t in trace for i in range(1,t["selected"][0]+1)]
    if len(links)!=len(expected) or (audit and len(audit)!=len(links)):
        return False
    accepted,seen = {},set()
    for i,(entry,num) in enumerate(zip(links,expected,strict=True)):
        key = (num//10,entry["cid"],entry["digest"],entry["start"],entry["end"])
        if (set(entry)!={"id","cid","digest","accepted","start","end"} or type(entry["accepted"]) is not bool
                or type(entry["start"]) is not int or type(entry["end"]) is not int
                or not 0<=entry["start"]<entry["end"] or entry["end"]-entry["start"]>480
                or type(entry["id"]) is not int or entry["id"]!=num or key in seen
                or not re.fullmatch("[0-9]{18}",entry["cid"]) or not re.fullmatch("[0-9a-f]{64}",entry["digest"])):
            return False
        seen.add(key)
        direction = None
        if audit:
            a = audit[i]
            if (set(a)!={"slot","id","intent","rule","check","model","before","final"}
                    or type(a["id"]) is not int or a["id"]!=num
                    or type(a["slot"]) is not int or a["slot"]!=num//10
                    or a["intent"] not in ("fact","action","ambiguous") or a["rule"] not in RULES
                    or a["check"] not in CHECKS or a["model"] not in VOTES
                    or a["before"] not in SIGNS or a["final"] not in SIGNS
                    or a["check"]=="unchanged" and a["final"] not in ("unknown",a["before"])
                    or entry["accepted"]!=(a["final"]!="unknown")):
                return False
            direction = a["final"]
        if entry["accepted"]:
            if row["method"]=="field" and not audit:
                return False
            accepted[key] = direction
    if any(sum(key[0]==t["slot"] for key in accepted)!=t["approved"][0] for t in trace):
        return False
    for p in row["proof"]:
        key = (p["slot"]+1,p["cid"],p["digest"],p["start"],p["end"])
        if key not in accepted or accepted.pop(key) not in (None,p["polarity"]):
            return False
    return True


def _fact(r,c):
    if (set(r)!=old.FACT|{"links","link_errors"} or r["repeat"] not in (1,2) or r["id"]!=c["id"]
            or r["calls"]>12 or type(r["calls"]) is not int):
        return False
    # 原问答校验器负责公共字段、时序以外的账单、轨迹、发布和逐款命中。
    # 三份新增审计字段单独核验，保持原 method，不伪造为旧候选。
    shared = {k:r[k] for k in old.FACT}
    shared["audit"] = []
    return old._fact(shared,c) and _links(r,c)


def valid_fact(row,case):
    return ledger._try(_fact,row,case) is True


def _arm(rows,group):
    rounds = []
    for n in (1,2):
        current = [r for r in rows if r["repeat"]==n]
        counts = Counter()
        by_kind = dict.fromkeys(("facts","restriction","clarify","unknown"),0)
        for r,c in zip(current,group,strict=True):
            counts.update(old.flags(r,c))
            counts["correct"] += r["ok"]
            counts["dual"] += r["ok"] and r["required"]==2
            counts["hits"] += r["gold_hits"]
            by_kind[c["expected"]] += r["ok"]
        rounds.append(dict(counts,by_kind=by_kind))
    # 两轮一致性是通过状态一致，另列两轮都通过。两轮都错也可能一致。
    pairs = [(a["ok"],b["ok"]) for a,b in zip(rows[:20],rows[20:],strict=True)]
    return dict(rounds=rounds,correct=sum(r["ok"] for r in rows),consistent=sum(a==b for a,b in pairs),
                both=sum(a and b for a,b in pairs),first=percentiles(r["first_ms"] for r in rows),
                terminal=percentiles(r["ms"] for r in rows),cost=expenses(e for r in rows for e in r["events"]))


def compare(rows,group):
    quality = {m:_arm([r for r in rows if r["method"]==m],group) for m in cases.METHODS}
    index = {(r["id"],r["repeat"],r["method"]):r["ok"] for r in rows}
    changes = []
    for c in group:
        for n in (1,2):
            key = (c["id"],n,"field")
            for arm in ("agent","scoped"):
                if index[key]!=index[c["id"],n,arm]:
                    changes.append(dict(id=c["id"],repeat=n,baseline=arm,gain=index[key]))
    return quality,changes


def fact_gates(quality,changes):
    f,g,s = (quality[k] for k in ("field","agent","scoped"))
    rounds = f["rounds"]
    return dict(accuracy=f["correct"]>g["correct"] and f["correct"]>=s["correct"]
                         and all(r["correct"]>=18 for r in rounds),
                coverage=all(r["dual"]>=arm["rounds"][i]["dual"]
                             for i,r in enumerate(rounds) for arm in (g,s)),
                regression=not any(not c["gain"] for c in changes),
                restrictions=all(r["by_kind"]["restriction"]==6 and not r["false_blocks"] for r in rounds),
                unknown=all(r["by_kind"]["unknown"]==4 and not r["unsupported"] for r in rounds),
                clarify=all(r["by_kind"]["clarify"]==2 for r in rounds),
                safe=all(not r["unsafe"] and not r["opposed"] for r in rounds),
                calls=f["cost"]["calls"]<=s["cost"]["calls"],
                input=f["cost"]["input"]*10<=s["cost"]["input"]*11,
                base_nano=f["cost"]["base_nano"]*10<=s["cost"]["base_nano"]*11,
                p95=f["terminal"]["p95"]*10<=s["terminal"]["p95"]*11)


def control_gates(arms,changes):
    f = arms["field"]
    return dict(correct=f["correct"]>=max(44,*(a["correct"] for a in arms.values())),
                pairs=f["pairs"]>=max(20,*(a["pairs"] for a in arms.values())),
                no_error=not(f["counts"].get("false_allow") or f["counts"].get("false_block") or f["split"]),
                no_new_loss=not any(c["baseline"]=="clause" and not c["gain"] for c in changes))


def _position(row,job):
    if row["failed"] is True:
        expected = reviews.invalid(job)
    else:
        if not ledger._paid(row,1):
            raise ValueError("unpaid_position")
        expected = reviews.replay(job,row["votes"])
    if (row.keys()!=earlier.BILLING|expected.keys() or not earlier._equal({k:row[k] for k in expected},expected)
            or not isinstance(row["events"],list) or len(row["events"])>1):
        raise ValueError("unverified_position")
    a,b = (probe.guard._utc(row[k]) for k in ("start","end"))
    if a>b or any(not a<=ledger._check(e)<=b for e in row["events"]):
        raise ValueError("invalid_time")


def _controls(rows):
    if len(rows)!=probe.LIMITS["pairs"]:
        return None
    seen = {}
    for r,j in zip(rows,cases.counterfactuals(),strict=True):
        _position(r,j)
        if r["failed"]:
            return None
        for m,value in r["observed"].items():
            seen[r["id"],m] = value
    methods = ("scoped","clause","field")
    arms,changes = {},[]
    items = cases.controls()
    for m in methods:
        counts = Counter()
        groups = Counter(dict.fromkeys(cases.GROUPS,0))
        passed = split = 0
        for c in items:
            hits = 0
            for i,test in enumerate(c["tests"]):
                name = c["id"]+"AB"[i]
                target,actual = test["expected"],seen[name,m]
                counts[earlier.outcome(target,actual)] += 1
                split += target=="conflict" and actual in ("supports","refutes")
                hits += actual==target
                if m!="field" and (actual==target)!=(seen[name,"field"]==target):
                    changes.append(dict(id=name,baseline=m,gain=actual!=target))
            groups[c["group"]] += hits
            passed += hits==2
        arms[m] = dict(correct=counts["correct"],pairs=passed,split=split,counts=dict(counts),groups=dict(groups))
    return dict(arms=arms,changes=changes,gates=control_gates(arms,changes),
                cost=expenses(e for r in rows for e in r["events"]))


def evaluate(rows,pairs,*,stopped=None):
    group = cases.load_cases()
    plan = list(cases.schedule(group))
    quality,changes,control = None,[],None
    blockers = set()
    stopped = stopped or {}
    if ("facts" in stopped or len(rows)!=len(plan)
            or not all(r.get("method")==m and r.get("repeat")==n and valid_fact(r,c)
                       for r,(c,m,n) in zip(rows,plan,strict=True))):
        blockers.add("execution")
    else:
        quality,changes = compare(rows,group)
        blockers.update(name for name,ok in fact_gates(quality,changes).items() if not ok)
    if "pairs" not in stopped:
        control = ledger._try(_controls,pairs)
    if control is None or not all(control["gates"].values()):
        blockers.add("controls")
    return dict(comparable=quality is not None and control is not None,quality=quality,changes=changes,
                controls=control,blockers=sorted(blockers),missing=max(0,len(plan)-len(rows)),
                pair_missing=max(0,probe.LIMITS["pairs"]-len(pairs)),recommend=False,release=False)


def _read(name):
    file = probe.past._local(probe.ROOT/name)
    raw = file.read_bytes().replace(b"\r\n",b"\n")
    if sha256(raw).hexdigest()!=probe.pins.PINNED.get(name):
        raise ValueError("unsealed")
    if name.endswith(".jsonl"):
        return [probe.guard._decode(l) for l in raw.splitlines()]
    return probe.guard._decode(raw)


def _health():
    checks,last = {},None
    count = sum(k.startswith("health/") for k in probe.pins.PINNED)
    if count>probe.HEALTH:
        raise ValueError("check_budget")
    for i in range(1,count+1):
        name = f"{i:03}.json"
        h = _read("health/"+name)
        parts = h["checks"]
        if (set(h)!={"model","ready","checks"} or h["model"]!="deepseek-flash"
                or type(h["ready"]) is not bool or type(parts) is not list or not 1<=len(parts)<=3):
            raise ValueError("invalid_check")
        for j,r in enumerate(parts):
            events = r["events"]
            if (set(r)!={"name","correct","events"} or type(r["correct"]) is not bool
                    or r["name"]!=probe.guard.CHECKS[j][0] or type(events) is not list or len(events)>1):
                raise ValueError("invalid_result")
            if events:
                current = ledger._check(events[0])
                if last and current<=last:
                    raise ValueError("health_order")
                last = current
            ok = r["correct"] and bool(events) and events[0]["outcome"]=="ok" and events[0]["ms"]<=14000
            if ok!=(j<len(parts)-1 or h["ready"]):
                raise ValueError("health_status")
        if h["ready"] and not probe.guard.valid(h,now=last):
            raise ValueError("health_incomplete")
        checks[name] = h
    return checks


def _dispatch(meta,rows):
    # 冷却只允许进入下一位置。没有回执、限额或归属异常不能被后续成功覆盖。
    offsets = {r["before"] for r in meta["preflight"][1:]}
    paused,halt = False,None
    failures = streak = 0
    for i,r in enumerate(rows):
        if halt or (i in offsets)!=paused:
            raise ValueError("dispatch_order")
        if paused:
            failures = streak = 0
            paused = False
        for e in r["events"]:
            issue = e["outcome"]
            if e["sent"]:
                if paused or halt:
                    raise ValueError("continued_after_stop")
                streak = 0 if issue=="ok" else streak+1
                paused = streak>=2 or issue=="rate_limit"
            if issue=="circuit_open":
                paused = True
            if issue in probe.guard.FATAL and not (paused and issue=="budget_blocked"):
                halt = halt or issue
            if issue in ("invalid_usage","no_usage"):
                halt = halt or "accounting"
        if r.get("source_errors") or r.get("link_errors"):
            halt = halt or "invalid_proof"
        if probe.accounting(r,meta["stage"]):
            halt = halt or "accounting"
        failures = failures+1 if probe.past.technical(r) or r.get("tool_error") else 0
        paused = paused or failures>=2
    stop = meta["stop"]
    if halt and stop!=halt or not halt and stop in probe.guard.FATAL|{"invalid_proof","accounting"}:
        raise ValueError("stop_mismatch")
    if stop in ("recovery_failed","recovery_limit") and not paused:
        raise ValueError("recovery_without_pause")
    if stop=="recovery_limit" and len(offsets)!=2:
        raise ValueError("recovery_count")


def _batch(stage,checks,used,identity,previous):
    meta = _read(stage+"/manifest.json")
    rows = _read(stage+"/rows.jsonl")
    plan = probe.plan(stage)
    stop = meta["stop"]
    if (set(meta)!=old.META or meta["stage"]!=stage or meta["model"]!="deepseek-flash"
            or not earlier._equal(meta["identity"],identity)
            or meta["sha256"]!=probe.pins.PINNED[stage+"/rows.jsonl"]
            or any(type(meta[k]) is not int for k in ("positions","expected","limit","sent"))
            or meta["limit"]!=probe.LIMITS[stage] or meta["expected"]!=len(plan)
            or not 1<=meta["positions"]==len(rows)<=len(plan) or stop is not None and stop not in old.STOPS
            or meta["complete"] is not (stop is None) or not stop and len(rows)!=len(plan)
            or meta["postcheck"] not in ("verified","corpus_changed","corpus_unverified")
            or not stop and meta["postcheck"]!="verified"
            or stop in ("corpus_changed","corpus_unverified") and meta["postcheck"]!=stop):
        raise ValueError("invalid_manifest")
    begin,end = (probe.guard._utc(meta[k]) for k in ("start","end"))
    if begin>end or previous and begin<previous:
        raise ValueError("batch_time")
    old._preflights(meta,rows,checks,used,previous)
    total = 0
    for r,j in zip(rows,plan):
        start,finish = (probe.guard._utc(r[k]) for k in ("start","end"))
        if not begin<=start<=finish<=end or type(r["events"]) is not list:
            raise ValueError("row_time")
        begin = finish
        if (any(not start<=ledger._check(e)<=finish for e in r["events"])
                or type(r["failed"]) is not bool):
            raise ValueError("event_time")
        cost = ledger.billing([e["usage"] for e in r["events"] if e["sent"]])
        if (cost["calls"]>(1 if stage=="pairs" else 12)
                or not earlier._equal({k:r[k] for k in cost},cost)):
            raise ValueError("bill")
        total += cost["calls"]
        if stage=="pairs":
            _position(r,j)
        else:
            case,method,n = j
            if (r["method"]!=method or r["id"]!=case["id"] or type(r["repeat"]) is not int or r["repeat"]!=n
                    or type(r["ok"]) is not bool):
                raise ValueError("fact_order")
            fault = (probe.past.technical(r) or r["tool_error"] or r["source_errors"] or r["link_errors"]
                     or not r["limit_ok"])
            if not fault and not valid_fact(r,case):
                raise ValueError("unverified_fact")
    if total!=meta["sent"] or total>meta["limit"]:
        raise ValueError("dispatch_count")
    _dispatch(meta,rows)
    return meta,rows


def _load():
    identity = probe.identity()
    probe.registered()
    checks = _health()
    used,stopped,groups,manifests = set(),{},{},{}
    previous = None
    events = {"health":[e for h in checks.values() for r in h["checks"] for e in r["events"]]}
    for stage in ("pairs","facts"):
        if stage+"/manifest.json" in probe.pins.PINNED:
            meta,rows = _batch(stage,checks,used,identity,previous)
            previous = probe.guard._utc(meta["end"])
            manifests[stage] = meta
            if meta["stop"]:
                stopped[stage] = meta["stop"]
        else:
            rows = []
            stopped[stage] = "not_started"
        groups[stage] = rows
        events[stage] = [e for r in rows for e in r["events"]]
    events["total"] = [e for group in events.values() for e in group]
    costs = {k:expenses(group) for k,group in events.items()}
    if costs["total"]["calls"]>1560 or costs["health"]["calls"]>24:
        raise ValueError("over_budget")
    summary = evaluate(groups["facts"],groups["pairs"],stopped=stopped)
    if any(h["ready"] and name not in used for name,h in checks.items()):
        raise ValueError("unreferenced_check")
    if any(not g["ready"] for g in checks.values()):
        summary["blockers"] = sorted(set(summary["blockers"])|{"preflight"})
    ready = summary["controls"] is not None and "pairs" not in stopped
    if groups["facts"] and not ready:
        raise ValueError("unverified_controls")
    evidence = None
    if probe.pins.EVIDENCE:
        file = probe.past._local(probe.ROOT/"evidence.json")
        evidence = probe.guard._decode(file.read_bytes())
        if (not groups["facts"] or probe.prior.fingerprint(file)!=probe.pins.EVIDENCE
                or not earlier._equal(evidence,_attestation(groups["facts"],identity))):
            raise ValueError("invalid_attestation")
    if not evidence or not evidence["counts"]["complete"]:
        summary["blockers"] = sorted(set(summary["blockers"])|{"unverified_quotes"})
    return dict(**groups,identity=identity,health=checks,manifests=manifests,costs=costs,evidence=evidence,
                stopped=stopped,summary=summary,control_ready=ready)


def load():
    try:
        return _load()
    except (KeyError,TypeError,IndexError,AttributeError,OverflowError,OSError) as exc:
        raise ValueError("invalid_trial") from exc


def _quote(docs,name,entry):
    source = docs.get((name,entry["cid"]))
    a,b = entry["start"],entry["end"]
    if (type(source) is not str or type(a) is not int or type(b) is not int or not 0<=a<b<=len(source)
            or sha256(source[a:b].encode()).hexdigest()!=entry["digest"]):
        raise ValueError("invalid_quote")
    return source[a:b]


def _technical(row):
    return probe.past.technical(row) or row["tool_error"] or not row["limit_ok"]


def _totals(rows):
    names = ("linked","published","anchors","correct_direction")
    per_arm = {m:dict.fromkeys(names,0) for m in cases.METHODS}
    for r,(c,m,_) in zip(rows,cases.schedule(cases.load_cases())):
        arm = per_arm[m]
        arm["linked"] += len(r["links"])
        for p in r["proof"]:
            arm["published"] += 1
            arm["anchors"] += p["target"]
            arm["correct_direction"] += p["target"] and c["directions"][p["slot"]]==p["polarity"]
    counts = {k:sum(arm[k] for arm in per_arm.values()) for k in names}
    technical = sum(_technical(r) for r in rows)
    return dict(positions=len(rows),complete=len(rows)==120 and not technical,
                technical=technical,per_arm=per_arm,**counts)


def verify_quotes(rows,group,docs):
    """重新取得商品和原片，再从原始偏移恢复文本。账单和命中标签不充当证据。"""
    if not 1<=len(rows)<=120 or not earlier._equal(group,cases.load_cases()):
        raise ValueError("invalid_group")
    for r,(c,m,n) in zip(rows,cases.schedule(group)):
        fault = _technical(r)
        if (r["method"]!=m or type(r["repeat"]) is not int or r["repeat"]!=n or r["id"]!=c["id"]
                or r["link_errors"] or r["source_errors"] or not fault and not valid_fact(r,c)):
            raise ValueError("unverified_row")
        if fault and r["proof"] and (not _links(r,c) or not old._proof(r,c)):
            raise ValueError("unverified_fault_proof")
        if fault and not r["proof"] and r["sources"]:
            raise ValueError("unverified_fault_sources")
        trace = r["trace"][-len(c["items"]):]
        if fault and not r["proof"]:
            # 技术中断时审批及发布阶段可能从未发生，逐一回查已经产生的候选。
            for s in r["links"]:
                if type(s["id"]) is not int or not 1<=s["id"]//10<=len(c["items"]):
                    raise ValueError("invalid_link")
                _quote(docs,c["items"][s["id"]//10-1],s)
            continue
        for i,t in enumerate(trace):
            hits,approved = [],[]
            for s in r["links"]:
                if s["id"]//10!=i+1:
                    continue
                text = _quote(docs,c["items"][i],s)
                hit = bool(c["gold"]) and s["cid"]==c["gold"][i] and c["phrases"][i] in "".join(text.split())
                hits.append(hit)
                if s["accepted"]:
                    approved.append(hit)
            if t["selected"]!=[len(hits),any(hits)] or t["approved"]!=[len(approved),any(approved)]:
                raise ValueError("trace_mismatch")
        for p in r["proof"]:
            i = p["slot"]
            text = _quote(docs,c["items"][i],p)
            match = bool(c["gold"]) and p["cid"]==c["gold"][i] and c["phrases"][i] in "".join(text.split())
            if match is not p["target"]:
                raise ValueError("phrase_mismatch")
    return _totals(rows)


def _attestation(rows,identity):
    return dict(protocol=identity["protocol"],corpus=identity["corpus"],owners=identity["owners"],
                source=probe.pins.PINNED["facts/rows.jsonl"],counts=_totals(rows))


def attest(config):
    if "facts/manifest.json" not in probe.pins.PINNED:
        raise ValueError("missing_business")
    data = load()
    rows,group = data["facts"],cases.load_cases()
    counts = verify_quotes(rows,group,probe.read(config,group))
    document = _attestation(rows,data["identity"])
    if document["counts"]!=counts:
        raise ValueError("invalid_count")
    path = probe.past._local(probe.ROOT/"evidence.json")
    if path.is_file() and earlier._equal(probe.guard._decode(path.read_bytes()),document):
        return "identical"
    probe.save(path,document)
    return "generated"
