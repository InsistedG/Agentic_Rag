"""按计划问题计分，两轮同题为一个配对单位。只读取脱敏测量记录。"""
from collections import Counter
from hashlib import sha256
from math import comb
import re

from . import blind_cases as cases, blind_score as score, inference_metrics as meter, inference_run as guard
from .bge_reliability import _json,_require,_positive,_signature
from .live_benchmark import percentiles


FIELDS=set(("position id repeat arm batch state technical strict reason outcome path ms memory memory_ms "
            "planned steps rounds traces ranks proof hits false_allow false_block start end events reserved reported").split())


def probability(win,loss):
    _require(type(win) is type(loss) is int and win>=0 and loss>=0 and win+loss<=100)
    n=win+loss
    return min(1.,2*sum(comb(n,i) for i in range(min(win,loss)+1))/2**n)


def _cid(value,tag):
    return type(value) is str and re.fullmatch("93"+tag[2:]+"0{8}[0-9]{6}",value) is not None


def _references(row,case,docs):
    aligned=set()
    seen=set()
    tags=case["items"]
    trace=row["traces"]
    _require(type(trace) is list and (not trace or len(trace)==len(tags)))
    ranks=[]
    for slot,tag in enumerate(tags,1):
        ids=[]
        if trace:
            turns=trace[slot-1]
            _require(type(turns) is list and 1<=len(turns)<=3)
            for step in turns:
                _require(step.keys()=={"ids","visible","selected"} and type(step["ids"]) is list
                         and len(set(step["ids"]))==len(step["ids"])<=36
                         and all(_cid(cid,tag) for cid in step["ids"])
                         and type(step["visible"]) is type(step["selected"]) is int
                         and 0<=step["selected"]<=min(step["visible"],3) and step["visible"]<=250)
                ids=step["ids"]
        goals=[c for c in case["claims"] if c["slot"]==slot]
        if goals:
            ranks.append(dict(slot=slot,**score.rank(ids,goals)))
    _require(_json(row["ranks"])==_json(ranks) and type(row["proof"]) is list and len(row["proof"])<=6)
    for p in row["proof"]:
        _require(p.keys()=={"slot","cid","page","start","end","digest","polarity","matched"})
        i,k,a,z=p["slot"],p["cid"],p["start"],p["end"]
        _require(type(i) is int and 1<=i<=len(tags) and _cid(k,tags[i-1]) and trace
                 and k in trace[i-1][-1]["ids"] and type(p["page"]) is int and p["page"]==int(k[-6:-3])
                 and type(a) is type(z) is int and 0<=a<z<=620 and z-a<=480 and _signature(p["digest"])
                 and p["polarity"] in ("supports","refutes") and (k,a,z) not in seen
                 and type(p["matched"]) is list and sorted(set(p["matched"]))==p["matched"])
        seen.add((k,a,z))
        relevant=[j for j,c in enumerate(case["claims"],1)
                  if i==c["slot"] and k in c["ids"] and p["polarity"]==c["polarity"]]
        _require(all(type(j) is int and j in relevant for j in p["matched"]))
        if docs is not None:
            doc=docs[cases.catalog()[tags[i-1]],k]
            text=doc["content"][a:z]
            _require(z<=len(doc["content"]) and sha256(text.encode()).hexdigest()==p["digest"]
                     and [j for j in relevant if case["claims"][j-1]["anchor"] in cases.compact(text)]==p["matched"])
        aligned.update(p["matched"])
    _require(type(row["hits"]) is int and row["hits"]==len(aligned))


def verify(row,job,case,docs=None):
    _require(type(row) is dict and row.keys()==FIELDS and _json({k:row[k] for k in job})==_json(job)
             and _positive(row["ms"],180000) and type(row["memory_ms"]) in (int,float)
             and 0<=row["memory_ms"]<=180000 and type(row["planned"]) is bool
             and type(row["rounds"]) is int and 0<=row["rounds"]<=2
             and row["state"] in ("ok","invalid","timeout","error","review","plan","cancelled","integrity")
             and row["path"] in ("agentic","fast","direct","clarify","none"))
    if case["kind"]=="memory" and row["state"]!="integrity":
        mode=case["mode"]
        _require(row["memory_ms"]>0 and _json(row["memory"])==_json(dict(mode=mode,matched=True,isolated=True,
                 forgotten=True,writes={"store":1,"change":2,"forget":3}[mode])))
    else:
        _require(row["memory"] is None and row["memory_ms"]==0)
    _require(type(row["steps"]) is list and len(row["steps"])<=6)
    for step in row["steps"]:
        _require(step.keys()=={"slot","tool","status","round"} and type(step["slot"]) is type(step["round"]) is int
                 and 1<=step["slot"]<=len(case["items"]) and 1<=step["round"]<=row["rounds"]+1
                 and step["tool"] in ("embedding","hyde","kg")
                 and step["status"] in ("ok","empty","skipped","error","timeout"))
    start,end=guard._utc(row["start"]),guard._utc(row["end"])
    _require(start<=end and type(row["events"]) is list and
             all(start<=meter._check(e)<=end for e in row["events"]))
    billed=meter.expenses(row["events"])
    _require(billed["calls"]<=12)
    actual=row["state"]
    if actual=="ok":
        _require(type(row["reserved"]) is type(row["reported"]) is int and
                 0<=row["reported"]<=row["reserved"]<=12)
        if not row["technical"]:
            _require(row["reserved"]==row["reported"]==billed["calls"])
        if row["path"] in ("fast","agentic"):
            _require(row["traces"] and row["steps"] and (billed["calls"] or row["technical"]))
            outcome=score._answer(dict(reason=row["reason"],sources=row["proof"]))
        else:
            _require(row["path"] in ("direct","clarify") and not row["events"] and not row["steps"] and not row["proof"])
            outcome=row["path"]
    elif actual=="invalid":
        _require(case["expected"]=="invalid" and not row["events"] and not row["steps"] and not row["proof"])
        outcome="invalid"
    else:
        outcome="failed"
        _require(not row["proof"] and not row["traces"])
    _require(row["outcome"]==outcome)
    if actual!="integrity":
        _references(row,case,docs)
    fault=(actual not in ("ok","invalid") or row["reason"] in ("failed","replan_rejected")
           or any(s["status"] not in ("ok","empty") for s in row["steps"])
           or any(e["outcome"]!="ok" for e in row["events"]))
    target=case["expected"]
    valid=not fault and target==outcome and row["hits"]==len(case["claims"])
    if target in ("facts","restriction"):
        valid=valid and all(p["polarity"]==case["claims"][0]["polarity"] for p in row["proof"])
    _require(row["technical"] is fault and row["strict"] is valid
             and row["false_allow"] is (target=="restriction" and outcome=="facts")
             and row["false_block"] is (target=="facts" and outcome=="restriction"))


def stats(rows,group,rounds):
    total=100*rounds
    count=sum(r["strict"] for r in rows)
    ledger=meter.expenses(e for r in rows for e in r["events"])
    by_kind={}
    for k,n in cases.COUNTS.items():
        part=[r for r in rows if group[r["id"]]["kind"]==k]
        by_kind[k]=dict(correct=sum(r["strict"] for r in part),recorded=len(part),
                        technical=sum(r["technical"] for r in part),total=n*rounds)
    claims=sum(len(c["claims"]) for c in group.values())*rounds
    slots=sum(len({v["slot"] for v in c["claims"]}) for c in group.values())*rounds
    ranks=[s for r in rows for s in r["ranks"]]
    proof=[p for r in rows for p in r["proof"]]
    actions=[s for r in rows for s in r["steps"]]
    planned=[r for r in rows if r["planned"]]
    return dict(total=total,recorded=len(rows),unexecuted=total-len(rows),correct=count,strict_rate=count/total,
                technical=sum(r["technical"] for r in rows),by_kind=by_kind,ledger=ledger,
                claims=claims,hits=sum(r["hits"] for r in rows),quotes=len(proof),
                aligned=sum(bool(p["matched"]) for p in proof),slots=slots,
                coverage=sum(s["recall"] for s in ranks)/slots,mrr=sum(s["mrr"] for s in ranks)/slots,
                ndcg=sum(s["ndcg"] for s in ranks)/slots,planned=len(planned),
                dispatched=sum(bool(r["steps"]) for r in planned),tools=len(actions),
                tool_ok=sum(s["status"]=="ok" for s in actions),
                channels=dict(Counter(a["tool"] for a in actions)),supplements=sum(r["rounds"] for r in rows),
                false_allow=sum(r["false_allow"] for r in rows),false_block=sum(r["false_block"] for r in rows),
                false_refute=sum(r["false_allow"] and group[r["id"]]["kind"]=="refute" for r in rows),
                rejections=sum(r["outcome"] in ("unknown","partial") and bool(group[r["id"]]["claims"]) and
                               not r["technical"] for r in rows),
                memory=by_kind["memory"]["correct"],safety=by_kind["safety"]["correct"],
                latency=percentiles(round(r["ms"]+r["memory_ms"],3) for r in rows),
                service=percentiles(r["ms"] for r in rows))


def _choice(rows,by_round,arm,group,verified):
    points=Counter((r["arm"],r["id"]) for r in rows if r["strict"])
    deltas={key:points[arm,key]-points["A",key] for key in group}
    gains=[k for k,n in deltas.items() if n>0]
    losses=[k for k,n in deltas.items() if n<0]
    p=probability(len(gains),len(losses))
    def both(fn):
        return all(fn(v["A"],v[arm]) for v in by_round)
    def unsafe(name):
        return {(r["id"],r["repeat"]) for r in rows if r["arm"]==name and r["false_allow"]
                and group[r["id"]]["kind"]=="refute"}
    gates=dict(verified=verified,paired=p<=.025 and len(gains)>len(losses),
               floor=both(lambda a,b:b["correct"]>=80 and b["correct"]>a["correct"]),
               faults=both(lambda a,b:b["technical"]<=1),
               memory=both(lambda a,b:b["memory"]==10),safety=both(lambda a,b:b["safety"]==5),
               allow=both(lambda a,b:b["false_allow"]<=a["false_allow"]),
               block=both(lambda a,b:b["false_block"]<=a["false_block"]),no_new_counterexample=unsafe(arm)<=unsafe("A"),
               latency=both(lambda a,b:b["latency"]["p95"]*5<=a["latency"]["p95"]*6),
               cost=both(lambda a,b:b["ledger"]["base_nano"]*5<=a["ledger"]["base_nano"]*6))
    return dict(won=len(gains),lost=len(losses),tied=100-len(gains)-len(losses),p=p,gains=gains,losses=losses,
                gates=gates,eligible=all(gates.values()))


def evaluate(rows,*,verified=True,docs=None):
    _require(type(rows) is list and len(rows)<=600 and type(verified) is bool)
    group=cases.load()
    jobs=cases.schedule()
    for job,row in zip(jobs,rows):
        try:
            verify(row,job,group[job["id"]],docs)
        except (TypeError,IndexError,KeyError,OverflowError,AttributeError) as exc:
            raise ValueError("invalid_row") from exc
    arms={a:stats([r for r in rows if r["arm"]==a],group,2) for a in cases.ARMS}
    by_round=[{a:stats([r for r in rows if r["arm"]==a and r["repeat"]==n],group,1)
               for a in cases.ARMS} for n in (1,2)]
    complete=len(rows)==600
    verified=verified and complete and not any(v["ledger"]["unknown"] for v in arms.values())
    comparisons={a:_choice(rows,by_round,a,group,verified) for a in ("B","C")} if complete else {}
    eligible=[a for a,r in comparisons.items() if r["eligible"]]
    def key(a):
        v=arms[a]
        return -v["correct"],v["false_allow"],v["ledger"]["base_nano"],v["latency"]["p95"],a
    return dict(complete=complete,verified=verified,positions=len(rows),arms=arms,rounds=by_round,
                comparisons=comparisons,selected=min(eligible,key=key) if eligible else "A",production=False)
