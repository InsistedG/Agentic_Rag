"""冻结行的离线复算，严格区分网络、证据、标签和答案。"""
from collections import Counter
from datetime import datetime, timedelta
from math import isfinite

from knowledge.services.live_transport import receipt, TIMEOUT, _status
from . import constraint_metrics as legacy
from . import inference_cases as cases
from . import inference_judge as scoring
from .live_benchmark import billing, percentiles

OUTCOMES = {
    "ok","no_usage","invalid_usage","auth","quota","rate_limit","upstream","bad_request","redirect",
    "invalid_http","empty_body","invalid_json","invalid_packet","empty_completion","truncated","encoding",
    "oversize","incomplete","cancelled","transport","request_blocked","budget_blocked","circuit_open",
    "local_timeout","body_timeout","header_timeout","pool_timeout","connect_timeout","write_timeout",
    "connect_error","protocol","read_error",
}


def _number(n):
    return type(n) in (float,int) and 0 <= n < 2**63 and isfinite(n)


def _check(event):
    if not isinstance(event,dict) or set(event) != {"start","sent","status","head_ms","ms","usage","outcome"}:
        raise ValueError("event_fields")
    dt = datetime.fromisoformat(event["start"])
    sent,code,issue = event["sent"],event["status"],event["outcome"]
    head,usage = event["head_ms"],event["usage"]
    local = {"budget_blocked","request_blocked","local_timeout","circuit_open"}
    if (dt.utcoffset()!=timedelta(0) or type(sent) is not bool or issue not in OUTCOMES
            or not _number(event["ms"]) or (head is None)!=(code is None)
            or head is not None and (not _number(head) or head > event["ms"] or type(code) is not int)
            or not sent and (head is not None or issue not in local|{"cancelled","transport"})
            or sent and issue in local
            or code not in (None,200) and (not 100 <= code <=599 or _status(code)!=issue)
            or code in (None,200) and issue in {"auth","quota","rate_limit","upstream","bad_request","redirect","invalid_http"}
            or issue in {"ok","no_usage","invalid_usage","body_timeout","empty_body","truncated","invalid_packet",
                         "encoding","oversize","incomplete","invalid_json","empty_completion"} and code!=200
            or issue=="ok" and not usage or issue in {"no_usage","invalid_usage"} and usage is not None
            or usage is not None and (code!=200 or not isinstance(usage,dict) or receipt(usage)!=usage)):
        raise ValueError("invalid_event")
    return dt


def expenses(events):
    sent = known = prompt = hit = reply = base = timed = local = 0
    outcomes = Counter()
    for event in events:
        stamp = _check(event)
        outcomes[event["outcome"]] += 1
        if not event["sent"]:
            local += 1
            continue
        sent += 1
        data = event["usage"]
        if data is None:
            continue
        known += 1
        prompt += data["prompt_tokens"]
        hit += data["prompt_cache_hit_tokens"]
        reply += data["completion_tokens"]
        price = (data["prompt_cache_hit_tokens"]*3 + data["prompt_cache_miss_tokens"]*150
                 + data["completion_tokens"]*600)
        base += price
        timed += price * (2 if stamp.weekday()<5 and stamp.hour in (1,2,3,6,7,8,9) else 1)
    return dict(calls=sent,local=local,known=known,unknown=sent-known,input=prompt,hit=hit,output=reply,
                base_nano=base,timed_nano=timed,total_usd=timed/1e9 if known==sent else None,
                outcomes=dict(outcomes))


def _paid(row,count):
    events = row["events"]
    if not isinstance(events,list) or len(events)!=count:
        return False
    for event in events:
        _check(event)
        if event["outcome"]!="ok" or event["ms"]>TIMEOUT*1000:
            return False
    bill = billing([e["usage"] for e in events])
    return all(type(row[k]) is type(v) and row[k]==v for k,v in bill.items())


def _execution(row,case):
    # 重算逐槽命中。其中同槽存在相反方向的发布时，两者都不得给分。
    if (type(row["repeat"]) is not int or not _paid(row,row["calls"])
            or not legacy.prior._complete(row,case) or not legacy._trace(row,case)
            or any(t not in ("embedding","hyde","kg") for t in row["tools"])):
        return False
    matched,opposing = set(),set()
    for p in row["proof"]:
        i = p["slot"]
        if (set(p)!={"slot","cid","start","end","digest","target","polarity"}
                or p["polarity"] not in ("supports","refutes") or type(p["target"]) is not bool
                or not case["gold"] or p["target"] and case["gold"][i]!=p["cid"]):
            return False
        if p["target"]:
            matched.add(i)
        if p["polarity"]!=case["directions"][i]:
            opposing.add(i)
    if row["gold_hits"]!=len(matched-opposing):
        return False
    if case["gold"]:
        return row["ok"] is (row["gold_hits"]==len(case["gold"]) and row["action"]==case["expected"])
    return True


def _controls(rows):
    jobs = list(scoring.counterfactuals())
    if len(rows)!=len(jobs):
        return None
    scores = {}
    for r,j in zip(rows,jobs,strict=True):
        if (r["id"]!=j["id"] or r["method"]!=j["method"] or r["failed"] is not False
                or r["observed"] not in ("refutes","supports","rejected","conflict")
                or r["ok"] is not (r["observed"]==j["expected"]) or not _paid(r,1)):
            return None
        scores[r["id"],r["method"]] = r["ok"]
    passed = {m:[i for i in range(1,13) if all(scores[f"C{i:02}{k}",m] for k in "AB")]
              for m in ("semantic","scoped")}
    return dict(passed=passed,regressions=sorted(set(passed["semantic"])-set(passed["scoped"])))


def _calibration(rows):
    jobs = list(scoring.calibration())
    return len(rows)==len(jobs) and all(
        row["id"]==job["id"] and row["failed"] is False and row["issue"] is None and row["ok"] is True
        and type(row["verdict"]) is int and row["verdict"]==job["expected"] and _paid(row,1)
        for row,job in zip(rows,jobs,strict=True))


def _votes(rows,votes):
    jobs = [r for r in rows if r["id"] in scoring.TARGETS]
    if len(jobs)!=48 or len(votes)!=48:
        return None
    sums = dict.fromkeys(cases.METHODS,0)
    for row,v in zip(jobs,votes,strict=True):
        proof = bool(row["proof"])
        if (any(row[k]!=v[k] for k in ("id","method","repeat")) or type(v["repeat"]) is not int
                or type(v["verdict"]) is not int or v["verdict"] not in (0,1)
                or v["failed"] is not False or v["issue"] != (None if proof else "no_evidence")
                or not proof and v["verdict"] or not _paid(v,int(proof))):
            return None
        sums[v["method"]] += v["verdict"]
    return sums


def _summaries(rows,group):
    by_id = {c["id"]:c for c in group}
    result = {}
    for method in cases.METHODS:
        subset = [r for r in rows if r["method"]==method]
        rounds = []
        for repeat in (1,2):
            sample = [r for r in subset if r["repeat"]==repeat]
            hit = sum(r["ok"] and by_id[r["id"]]["expected"]=="restriction" for r in sample)
            rounds.append(dict(correct=sum(r["ok"] for r in sample),restrictions=hit,missed=6-hit,
                               false_blocks=sum(r["action"]=="restriction" and
                                                by_id[r["id"]]["expected"]!="restriction" for r in sample),
                               dual=sum(r["ok"] and r["required"]==2 for r in sample)))
        result[method] = dict(correct=sum(r["ok"] for r in subset),rounds=rounds,
                              first=percentiles(r["first_ms"] for r in subset),
                              terminal=percentiles(r["ms"] for r in subset),
                              **expenses(e for r in subset for e in r["events"]))
    return result


def _gates(rows,group,blockers):
    summary = _summaries(rows,group)
    base, new = summary["agent"],summary["scoped"]
    index = {(r["id"],r["repeat"],r["method"]):r["ok"] for r in rows}
    diff = []
    for other in ("agent","semantic"):
        for c in group:
            for n in (1,2):
                old, current = index[c["id"],n,other],index[c["id"],n,"scoped"]
                if old!=current:
                    diff.append(dict(id=c["id"],repeat=n,baseline=other,improved=current))
        if any(now["dual"]<then["dual"] for now,then in zip(new["rounds"],summary[other]["rounds"])):
            blockers.add("coverage")
    if any(not d["improved"] for d in diff):
        blockers.add("regression")
    if new["correct"]<=base["correct"] or any(r["correct"]<18 for r in new["rounds"]):
        blockers.add("accuracy")
    if any(r["missed"] or r["false_blocks"] for r in new["rounds"]):
        blockers.add("restrictions")
    if new["calls"]*100 > base["calls"]*95 or new["input"]>base["input"] or new["base_nano"]>base["base_nano"]:
        blockers.add("cost")
    if new["terminal"]["p95"]*100>base["terminal"]["p95"]*105:
        blockers.add("latency")
    return summary,diff


def _try(check, *args):
    try:
        return check(*args)
    except (TypeError,AttributeError,KeyError,ValueError,IndexError,OverflowError):
        return None


def evaluate(rows,pairs,controls,judge,*,stopped=None):
    group = cases.load_cases()
    plan = list(cases.schedule(group))
    blockers = {"same_catalog"}
    stopped = stopped or {}
    if "facts" in stopped:
        blockers.add("execution")
    if len(rows)!=len(plan):
        blockers.add("incomplete")
    for row,(case,method,n) in zip(rows,plan):
        if not isinstance(row,dict) or (row.get("id"),row.get("method"),row.get("repeat"))!=(case["id"],method,n):
            blockers.add("schedule")
        if not _try(_execution,row,case):
            blockers.add("execution")
    comparable = not blockers.intersection({"incomplete","schedule","execution"})
    quality,diff = _gates(rows,group,blockers) if comparable else (None,[])
    pairs_result = None if "pairs" in stopped else _try(_controls,pairs)
    if not pairs_result or pairs_result["regressions"] or len(pairs_result["passed"]["scoped"])<11:
        blockers.add("controls")
    calibration = "controls" not in stopped and bool(_try(_calibration,controls))
    if not calibration:
        blockers.add("calibration")
    votes = _try(_votes,rows,judge) if comparable and "judge" not in stopped else None
    if not votes or votes["scoped"]<max(votes.values()):
        blockers.add("semantic")
    return dict(positions=len(rows),missing=max(0,len(plan)-len(rows)),comparable=comparable,
                quality=quality,changes=diff,pairs=pairs_result,calibrated=calibration,votes=votes,
                blockers=sorted(blockers),release=False,recommend=False)
