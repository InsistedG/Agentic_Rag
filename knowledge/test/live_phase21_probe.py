"""Phase 21 · 共用原始检索的一次性只读验证。线上模型、用户和写路径均不参与。"""
import json
import os
from time import perf_counter

if __name__=="__main__":
    import logging
    logging.disable(logging.CRITICAL)
    for name in list(os.environ):
        if name.lower().endswith("_proxy") or name in ("DEEPSEEK_API_KEY","OPENAI_API_KEY"):
            os.environ.pop(name)
    os.environ.update(PYTHON_DOTENV_DISABLED="1",HF_HUB_OFFLINE="1",HF_HUB_DISABLE_TELEMETRY="1",
                      LANGSMITH_TRACING="false",LANGCHAIN_TRACING="false",LANGCHAIN_TRACING_V2="false",
                      DO_NOT_TRACK="1",RAGAS_DO_NOT_TRACK="true")

from knowledge.evaluation import passage_benchmark as bench, passage_tokens
from knowledge.processor.query_process.agent.graph import AgentGraph, _load
from knowledge.processor.query_process.agent.planning import Plan, Step, search_text
from knowledge.processor.query_process.retrieval.contracts import EvidencePool
from knowledge.services import independent_manual, passage_rank
from knowledge.services.passage_agent import PassageGraph
from knowledge.test import live_phase20_probe as p20


_check=p20._check


def _fetch(run,goals,steps,originals):
    rows,candidates=[],[]
    for key,goal in goals.items():
        run.check()
        row=run.perform(steps[key],goal)
        attempt=row.attempt
        _check(attempt.status=="ok" and attempt.task==key and attempt.run_ref==run.request.run_ref
               and attempt.channel=="embedding" and attempt.round==1 and 0<len(row.candidates)<=16
               and not row.counts.get("invalid") and not row.counts.get("missing"))
        ids=[]
        for pos,doc in enumerate(row.candidates,1):
            cid=doc.chunk_id
            _check(doc.rank==pos and doc.item_name==goal.item and cid and cid not in ids
                   and originals.get((goal.item,cid))==doc.content)
            ids.append(cid)
        rows.append(row)
        candidates.append(ids)
    return rows,candidates


def _project(graph,intent,plan,rows,candidates,pool,tables,docs,originals,trace):
    trace["state"]="ranking"
    _check(set(tables)=={g.key for g in intent.goals})
    fused,ranked,owned=[],[],[]
    for goal,ids in zip(intent.goals,candidates,strict=True):
        table=tables[goal.key]
        chain,selected=[],[]
        _check(not table["reason"] and 0<len(table["selected"])<=12)
        for entry in table["fused"]:
            doc=pool.evidence[entry["key"]]
            cid=doc.chunk_id
            _check(cid in ids and cid not in chain and doc.item_name==goal.item
                   and doc.content==originals[doc.item_name,cid] and doc.snapshot==graph.run.request.snapshot)
            chain.append(cid)
        for ref in table["selected"]:
            doc=pool.evidence[ref]
            _check(doc.chunk_id in chain and doc.chunk_id not in selected and doc.item_name==goal.item)
            selected.append(doc.chunk_id)
        fused.append(chain)
        ranked.append(selected)
        owned.append([cid for cid in selected if (goal.item,cid) in docs])
    trace["state"]="ownership"
    def confirm(keys):
        verified=graph.confirm(keys)
        _check(type(verified) in (set,frozenset) and verified=={k for k in keys if k in docs})
        return verified
    evidence=p20._Inspect(graph,confirm)
    evidence(intent,plan,pool,tables,graph.run.request,attempts=[r.attempt for r in rows])
    expected={(name,cid) for name,ids in zip(intent.items,owned,strict=True) for cid in ids}
    _check(all(owned) and set(evidence.docs)==expected and all(evidence.docs[k].content==docs[k] for k in expected))
    trace["state"]="window"
    args=intent.items,owned,docs,[d.model_dump() for d in evidence.docs.values()],graph.question
    ordinary=p20._window(evidence.base,*args,focus=False)
    focused=p20._window(evidence.focused,*args,focus=True)
    return list(zip(candidates,fused,ranked,owned,ordinary,focused,strict=True))


def _record(graph,goal,pool,table,base,protected,docs):
    """所有序号都指向同一份原始融合表。原片 ID 与原文只存于临时输入。"""
    _check(base[:2]==protected[:2] and set(base[3])<=set(protected[3]))
    refs=[e["key"] for e in table["fused"]]
    chain=base[1]
    owned=[i for i,cid in enumerate(chain,1) if (goal.item,cid) in docs]
    passages={}
    action="common"
    part=None
    if graph.scope:
        promo=graph.promotions[goal.key]
        part=graph.scope[2][goal.key]
        action=promo.action
        _check(tuple(pool.evidence[k].chunk_id for k in promo.selected)==tuple(protected[2]))
        if action!="short":
            _check(promo.owned==frozenset(refs[i-1] for i in owned))
            for i in owned:
                key=refs[i-1]
                content=docs[goal.item,chain[i-1]]
                line=passage_rank.choose(part,content)
                if line:
                    _check(line in passage_tokens._lines(content))
                    passages[i]=line
            _check({refs[i-1]:line for i,line in passages.items()}==promo.passages)
        else:
            _check(not promo.passages and all(len(pool.evidence[k].content)<=400 for k in refs))
    indices=lambda slot:[chain.index(cid)+1 for cid in slot[2]]
    change=dict(before=indices(base),after=indices(protected),action=action,owned=owned,pairs=list(passages))
    material=dict(query=search_text(goal),part=part,passages=passages,
                  content={i:docs[goal.item,chain[i-1]] for i in owned})
    return change,material


def _inspect(service,request,arm,docs,originals,trace):
    _check(p20.read_only(service) and type(request) is dict and request.keys()=={"items","question"}
           and arm in ("common","whole","split"))
    question=request["question"]
    base=p20.prepare(service,request["items"],question,lambda _:None)
    _check(not isinstance(base,dict))
    run=p20.LiveRun(service,None)
    plan=Plan(version=1,steps=tuple(Step(key=g.key,goal=g.key,tool="embedding") for g in base.goals))
    alternative=independent_manual.bind(base,plan,run.remaining)
    common=arm=="common"
    _check((alternative is base)==common)
    intent=alternative if arm=="split" else base
    trace.update(state="retrieval",arm=arm,input_digest=p20._binding(request["items"],question,arm),
                 budget_ms=round((run.request.deadline-run.authority.clock())*1000,3))
    graph=PassageGraph(run,None,question,None,lambda _:None)
    graph.configure(intent,plan)
    _check((graph.scope is None)==common)
    goals={g.key:g for g in intent.goals}
    steps={s.key:s for s in plan.steps}
    rows,candidates=_fetch(run,goals,steps,originals)
    trace["state"]="ranking"
    original=AgentGraph.rank(graph,rows,steps,goals)
    pool=_load(EvidencePool,original["pool"])
    _check(not pool.conflicts and not pool.missing_snapshot)
    trace["state"]="protection"
    start=perf_counter()
    protected=graph.protect(rows,steps,goals,original)
    extra=0 if common else round((perf_counter()-start)*1000,3)
    _check(protected["pool"]==original["pool"] and (not graph.promotions if common else set(graph.promotions)==set(steps)))
    def project(data):
        return _project(graph,intent,plan,rows,candidates,pool,data["rankings"],docs,originals,trace)
    before=project(original)
    after=before if common else project(protected)
    trace["state"]="comparison"
    changes,materials=[],[]
    for goal,prior,new in zip(intent.goals,before,after,strict=True):
        change,material=_record(graph,goal,pool,original["rankings"][goal.key],prior,new,docs)
        changes.append(change)
        materials.append(material)
    run.check()
    _check(p20.read_only(service))
    trace.update(state="ok",base=before,protected=after,materials=materials,changes=changes,extra_ms=extra)


def retrieve(service,request,arm,docs,originals):
    start=perf_counter()
    trace=dict(state="blocked",budget_ms=0)
    try:
        _inspect(service,request,arm,docs,originals,trace)
    except TimeoutError:
        trace["state"]="timeout"
    except Exception:
        pass
    ms=max(.001,round((perf_counter()-start)*1000,3))
    if trace["state"]=="ok" and ms<trace["budget_ms"]:
        return dict(trace,ms=ms)
    return dict(state="timeout" if trace["state"]=="ok" else trace["state"],ms=ms,budget_ms=trace["budget_ms"])


def score(trace,case,tokenizer,*,arm):
    """先用第 20 期评分器独立复原两组位置，再对实际评分的片段复演分词。"""
    _check(trace["state"]=="ok" and arm==trace["arm"] and len(trace["changes"])==len(case["items"]))
    result={k:trace[k] for k in ("state","ms","budget_ms","extra_ms")}
    for key in ("base","protected"):
        result[key]=p20.score(dict(trace,slots=trace[key]),case,arm=arm)["slots"]
    changes=[]
    for i,(before,after,c,mat) in enumerate(zip(result["base"],result["protected"],trace["changes"],
                                               trace["materials"],strict=True),1):
        target=before["positions"][1]
        _check(c["pairs"]==list(mat["passages"]))
        info=None
        if target:
            line=mat["passages"].get(target)
            info=passage_tokens.coverage(tokenizer,mat["query"],mat["content"][target],case["phrases"][i-1],
                                         part=mat["part"] if line else None,passage=line)
        change=dict(c,input=info)
        _check(p20_score_valid(before,after,change,arm,i,case))
        changes.append(change)
    return dict(result,changes=changes)


def p20_score_valid(before,after,change,arm,i,case):
    return (bench.old._slot_ok(before,i,case) and bench.old._slot_ok(after,i,case)
            and bench._change_ok(change,before,after,arm=="common"))


def _position(service,ref,case,docs,originals,tokenizer):
    identity={k:ref[k] for k in ("position","id","repeat","arm")}
    arm=ref["arm"]
    start=perf_counter()
    failure,budget="retrieval",0
    try:
        trace=retrieve(service,bench.old.blind(case),arm,docs,originals)
        if bench._positive(trace["budget_ms"],25000):
            budget=trace["budget_ms"]
        if trace["state"] in bench.FAILURES:
            failure=trace["state"]
        elif trace["state"]=="ok":
            failure="encoding"
            projection=score(trace,case,tokenizer,arm=arm)
            failure="comparison"
            result=dict(**identity,**projection)
            if bench.row_ok(result,ref,case):
                return result
            if budget and result["ms"]>=budget:
                failure="timeout"
    except Exception:
        pass
    return dict(**identity,state=failure,ms=max(.001,round((perf_counter()-start)*1000,3)),budget_ms=budget,
                extra_ms=0,base=[],protected=[],changes=[])


def _drive(runtime,service,group,reference,docs,originals,tokenizer,sink):
    for ref in reference:
        if not bench.old.ready(runtime.snapshot()) or not p20.read_only(service):
            return "unavailable"
        row=_position(service,ref,group[ref["id"]],docs,originals,tokenizer)
        bench.old.previous.append(sink,row)
        print(row["position"],row["id"],row["arm"],row["state"],row["ms"],row["extra_ms"],flush=True)
        if row["state"]!="ok":
            return row["state"]
        if not bench.old.ready(runtime.snapshot()) or not p20.read_only(service):
            return "unavailable"
    return "complete"


def run(config,*,read_only_vm,previous=None):
    if (read_only_vm is not True or os.environ.get("DEEPSEEK_API_KEY") or os.environ.get("OPENAI_API_KEY")
            or os.environ.get("PYTHON_DOTENV_DISABLED")!="1"):
        raise ValueError("unsafe_probe")
    from knowledge.api import live_manual,isolated_manual

    group=bench.old.cases()
    reference=bench.reference()
    with bench.reserve(previous=previous) as folder:
        meta=dict(before=None,after=None,calls=0,model=None,startup_ms=None,closed=False,stop="before",runtime=None)
        with (folder/"rows.jsonl").open("xb") as sink:
            try:
                tokenizer=passage_tokens.load_local(config)
                docs,originals=p20._verified(config,group)
                meta.update(before=bench.old.previous.SNAPSHOT,stop="startup")
                start=perf_counter()
                with isolated_manual.session(config) as runtime:
                    meta.update(startup_ms=round((perf_counter()-start)*1000,3),stop="connection")
                    try:
                        _check(bench.old.ready(runtime.snapshot()) and bench._positive(meta["startup_ms"],120000))
                        service=live_manual.connect(config,retrieval_only=True)
                        _check(p20.read_only(service) and list(service.catalog)==bench.old.inference_cases.catalog())
                        meta["stop"]="unavailable"
                        meta["stop"]=_drive(runtime,service,group,reference,docs,originals,tokenizer,sink)
                    finally:
                        meta["runtime"]=runtime.snapshot()
                meta["closed"]=runtime.snapshot()["state"]=="closed"
                if meta["stop"]=="complete" and not meta["closed"]:
                    meta["stop"]="cleanup"
            except Exception:
                if meta["stop"]=="complete":
                    meta["stop"]="cleanup"
            finally:
                if meta["before"] is not None:
                    try:
                        if p20._verified(config,group)==(docs,originals):
                            meta["after"]=bench.old.previous.SNAPSHOT
                    except Exception:
                        pass
                    if meta["after"] is None and meta["stop"]=="complete":
                        meta["stop"]="after"
        bench.finalize(folder,meta)
        stamp=bench.seal(folder)
        print("TRIAL_SEAL",stamp,flush=True)
        return bench.replay(folder,stamp)


def main():
    import argparse
    from pathlib import Path

    parser=argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--read-only-vm",required=True,action="store_true")
    parser.add_argument("--config",required=True,type=Path)
    parser.add_argument("--previous")
    try:
        result=run(**vars(parser.parse_args()))
    except Exception as exc:
        raise SystemExit(type(exc).__name__) from None
    print("TRIAL",json.dumps({k:v for k,v in result.items() if k!="rounds"},allow_nan=False),flush=True)
    if not result["passed"]:
        raise SystemExit(1)


if __name__=="__main__":
    main()
