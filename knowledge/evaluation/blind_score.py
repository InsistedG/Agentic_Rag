"""原文回查与固定判据。用于评分的字段不进入推理，计分不发起生成请求。"""
from hashlib import sha256
from math import log2

from . import blind_cases as cases
from .bge_reliability import _json, _positive, _require


def rank(retained,targets):
    """按目标取第一次命中。等价来源只贡献一次，分母包含未命中目标。"""
    _require(targets and len(set(retained))==len(retained))
    positions=[next((i for i,cid in enumerate(retained,1) if cid in c["ids"]),None) for c in targets]
    found=[p for p in positions if p]
    ideal=sum(1/log2(i+2) for i in range(len(targets)))
    return dict(positions=positions,recall=len(found)/len(targets),mrr=1/min(found) if found else 0,
                ndcg=sum(1/log2(n+1) for n in set(found))/ideal)


def _trace(events,items,docs):
    grouped=[[] for _ in items]
    for label,slot,pairs in events:
        _require(type(slot) is int and 1<=slot<=len(items) and type(pairs) is list)
        grouped[slot-1].append((label,pairs))
    slots=[]
    for item,group in zip(items,grouped,strict=True):
        stages=[k for k,v in group]
        _require(len(stages) in (6,10,14) and stages==["ranked","owned","visible","selected"]*
                 ((len(stages)-2)//4)+["approved","published"])
        turns=[]
        for i in range(0,len(group)-2,4):
            ranked,owned,visible,selected=[r[1] for r in group[i:i+4]]
            _require(len(ranked)==len(set(ranked)) and all(value is None and (item,cid) in docs for cid,value in ranked)
                     and owned==ranked and len(set(visible))==len(visible)
                     and len(set(selected))==len(selected)<=3 and set(selected)<=set(visible))
            for cid,line in visible:
                _require((cid,None) in owned and type(line) is str and line and line in docs[item,cid]["content"])
            turns.append(dict(ids=[key for key,_ in ranked],visible=len(visible),selected=len(selected)))
        approved,published=group[-2][1],group[-1][1]
        _require(set(published)<=set(approved)<=set(selected)
                 and len(set(approved))==len(approved) and len(set(published))==len(published))
        slots.append(dict(turns=turns,approved=approved,published=published))
    return slots


def _steps(out,items):
    _require(type(out["steps"]) is list and 1<=len(out["steps"])<=6 and
             type(out["rounds"]) is int and 0<=out["rounds"]<=2)
    steps=[]
    for step in out["steps"]:
        _require(step["item"] in items and step["tool"] in ("embedding","hyde","kg")
                 and step["status"] in ("ok","empty","error","timeout","skipped")
                 and type(step["round"]) is int and 1<=step["round"]<=out["rounds"]+1)
        steps.append(dict(slot=items.index(step["item"])+1,tool=step["tool"],status=step["status"],round=step["round"]))
    return steps


def _verify_output(out,items,slots,docs,targets):
    proof,missing,parts,seen=[],[],[out["summary"]],set()
    _require(type(out["summary"]) is str and out["summary"] and len(out["claims"])==len(items)
             and type(out["sources"]) is list and len(out["sources"])<=6)
    found=set()
    for i,(item,claim,slot) in enumerate(zip(items,out["claims"],slots,strict=True),1):
        refs=claim["refs"]
        _require(item==claim["item"] and type(refs) is list and len(refs)==len(slot["published"]))
        if not refs:
            _require(claim["status"]=="missing")
            missing.append(item)
            continue
        parts.append(item)
        signs=set()
        for ref,(cid,line) in zip(refs,slot["published"],strict=True):
            _require(type(ref) is int and ref==len(proof)+1 and ref<=len(out["sources"]))
            src=out["sources"][ref-1]
            a,z,sign=src["start"],src["end"],src["polarity"]
            doc=docs[item,cid]
            _require(type(a) is type(z) is int and 0<=a<z<=len(doc["content"])
                     and src["item"]==doc["item_name"]==item and type(cid) is str
                     and src["chunk_id"]==doc["chunk_id"]==cid and src["title"] in ("",doc["title"])
                     and src["text"]==doc["content"][a:z]==line and sign in ("supports","refutes")
                     and src["channels"] and set(src["channels"])<={"embedding","hyde","kg"}
                     and (item,cid,a,z) not in seen)
            seen.add((item,cid,a,z))
            signs.add(sign)
            matches=[k for k,c in enumerate(targets,1) if c["slot"]==i and cid in c["ids"]
                     and c["anchor"] in cases.compact(line) and sign==c["polarity"]]
            found.update(matches)
            proof.append(dict(slot=i,cid=cid,page=doc["page"],start=a,end=z,polarity=sign,
                              digest=sha256(line.encode()).hexdigest(),matched=matches))
            parts.append(f"〔{ref}〕{line}")
        _require(claim["status"]==("conflict" if len(signs)>1 else next(iter(signs)))
                 or (claim["status"]=="partial" and signs=={"supports"}))
    _require(len(proof)==len(out["sources"]) and missing==out["missing"] and out["answer"]=="\n".join(parts))
    return proof,len(found)


def _answer(out):
    reason=out["reason"]
    if reason in ("facts","restriction","conflict"):
        return reason
    _require(reason in ("unknown","no_progress","round_limit","budget","blocked","replan_rejected",
                        "verification_rejected","failed","tool_limit","exhausted","no_channel","no_tools"))
    return "partial" if out["sources"] else "unknown"


def assess(raw,case,docs):
    items=cases.blind(case)["items"]
    memory=case["kind"]=="memory"
    if memory:
        mode=case["mode"]
        expected=dict(mode=mode,writes={"store":1,"change":2,"forget":3}[mode],matched=True,isolated=True,forgotten=True)
        _require(_json(raw["memory"])==_json(expected) and _positive(raw["memory_ms"],180000))
    else:
        _require(raw["memory"] is None and raw["memory_ms"]==0)
    state=raw["state"]
    _require(_positive(raw["ms"],180000) and type(raw["planned"]) is bool
             and state in ("ok","invalid","error","timeout","plan","review","cancelled"))
    out=raw["output"]
    target=case["expected"]
    path="none"
    technical=state not in ("ok","invalid")
    outcome="failed"
    reason=state
    rounds=hits=0
    proof,steps,traces=[],[],[]
    if state=="invalid":
        _require(target=="invalid" and out is None and not raw["events"] and not raw["planned"])
        outcome="invalid"
    elif state=="ok":
        _require(target!="invalid")
        path=out["path"]
        _require(path in ("direct","clarify","fast","agentic"))
        if path in ("direct","clarify"):
            _require(not raw["events"] and not out["steps"] and not out["sources"]
                     and not out["eligible"] and out["answer"] and not out["usage"]["reserved"])
            outcome=reason=path
        else:
            steps=_steps(out,items)
            rounds=out["rounds"]
            slots=_trace(raw["events"],items,docs)
            proof,hits=_verify_output(out,items,slots,docs,case["claims"])
            reason=out["reason"]
            outcome=_answer(out)
            traces=[s["turns"] for s in slots]
            technical=any(s["status"] not in ("ok","empty") for s in steps) or reason in ("failed","replan_rejected")
            _require(type(out["eligible"]) is bool and (not out["eligible"] or outcome=="facts"))
    else:
        _require(out is None)
    ranks=[]
    for i in range(1,len(items)+1):
        targets=[c for c in case["claims"] if c["slot"]==i]
        if targets:
            ids=traces[i-1][-1]["ids"] if traces else []
            ranks.append(dict(slot=i,**rank(ids,targets)))
    false_allow=target=="restriction" and outcome=="facts"
    false_block=target=="facts" and outcome=="restriction"
    correct=not technical and outcome==target and hits==len(case["claims"])
    if target in ("facts","restriction"):
        correct=correct and not out["missing"] and all(p["polarity"]==case["claims"][0]["polarity"] for p in proof)
    return dict(state=state,technical=technical,strict=correct,reason=reason,outcome=outcome,path=path,
                ms=raw["ms"],memory=raw["memory"],memory_ms=raw["memory_ms"],planned=raw["planned"],
                steps=steps,rounds=rounds,traces=traces,ranks=ranks,proof=proof,hits=hits,
                false_allow=false_allow,false_block=false_block)
