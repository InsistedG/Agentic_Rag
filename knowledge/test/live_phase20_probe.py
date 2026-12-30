"""Phase 20 · 真实只读手册取证。先完成所有执行和窗口核对，再由隔离评分器查看目标。"""
from hashlib import sha256
import json
import os
from time import perf_counter

if __name__ == "__main__":
    import logging
    logging.disable(logging.CRITICAL)
    for key in list(os.environ):
        if key.lower().endswith("_proxy") or key in ("OPENAI_API_KEY","DEEPSEEK_API_KEY"):
            os.environ.pop(key)
    os.environ.update(PYTHON_DOTENV_DISABLED="1", HF_HUB_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1",
                      DO_NOT_TRACK="1", RAGAS_DO_NOT_TRACK="true", LANGCHAIN_TRACING="false",
                      LANGCHAIN_TRACING_V2="false", LANGSMITH_TRACING="false")

from knowledge.processor.query_process.agent.graph import AgentGraph, _load
from knowledge.processor.query_process.agent.planning import Plan, Step
from knowledge.processor.query_process.retrieval.contracts import EvidencePool
from knowledge.services.individual_query import bind
from knowledge.services.live_agent import LiveRun, prepare
from knowledge.services.live_manual_service import _manual_text, _visible_lines, private_agent_text
from knowledge.test.live_phase13_retrieval import _Inspect
from knowledge.test.live_phase18_probe import read_only, _snapshot


def _check(ok):
    if not ok:
        raise ValueError("invalid_retrieval")


def _binding(items, question, arm):
    return sha256(json.dumps([items,question,arm],ensure_ascii=False,separators=(",",":")).encode()).hexdigest()


def _window(records, items, sources, docs, material, question, *, focus):
    expected = _visible_lines(material,items,question=question,private=private_agent_text,focus=focus)
    _check(records==expected)
    windows = [[] for _ in items]
    used = [0 for _ in items]
    for index,(line,origin) in enumerate(records,1):
        n = line["slot"]
        _check(type(n) is int and 1<=n<=len(items) and type(line["ref"]) is int and line["ref"]==index)
        name = items[n-1]
        key = name, origin["chunk_id"]
        text = line["text"]
        _check(origin["item"]==name and key[1] in sources[n-1] and origin["text"]==text and text
               and 5<=len(text)<=480 and text in _manual_text(docs[key]) and text.isprintable()
               and not text.startswith(("#","![","<")) and not private_agent_text(text)
               and line.keys()=={"ref","slot","text"} and not any(t==text for _,t in windows[n-1]))
        used[n-1] += len(json.dumps(line,ensure_ascii=False).encode())+2
        _check(used[n-1]<=9700//len(items))
        windows[n-1].append((key[1],text))
    _check(all(windows))
    return windows


def _inspect(service, request, arm, docs, originals, output):
    _check(read_only(service) and type(request) is dict and request.keys()=={"items","question"}
           and arm in ("whole","split","common"))
    base = prepare(service,request["items"],request["question"],lambda _:None)
    _check(not isinstance(base,dict))
    run = LiveRun(service,None)
    plan = Plan(version=1,steps=tuple(Step(key=g.key,goal=g.key,tool="embedding") for g in base.goals))
    alternative = bind(base,plan,run.remaining)
    _check((arm=="common") == (alternative is base))
    intent = alternative if arm=="split" else base
    output.update(state="retrieval",budget_ms=round((run.request.deadline-run.authority.clock())*1000,3),
                  arm=arm,input_digest=_binding(request["items"],request["question"],arm))
    graph = AgentGraph(run)
    graph.question = request["question"]
    graph._check_actions(plan,intent,1)
    rows, candidates = [], []
    steps = {s.key:s for s in plan.steps}
    goals = {g.key:g for g in intent.goals}
    for key,goal in goals.items():
        run.check()
        row = run.perform(steps[key],goal)
        _check(row.attempt.status=="ok" and row.attempt.task==key and row.attempt.channel=="embedding"
               and row.attempt.round==1 and row.attempt.run_ref==run.request.run_ref and 0<len(row.candidates)<=16)
        docs_seen = []
        _check(not row.counts.get("invalid") and not row.counts.get("missing"))
        for rank,candidate in enumerate(row.candidates,1):
            cid = candidate.chunk_id
            _check(candidate.rank==rank and candidate.item_name==goal.item and cid and cid not in docs_seen
                   and originals.get((goal.item,cid))==candidate.content)
            docs_seen.append(cid)
        candidates.append(docs_seen)
        rows.append(row)

    output["state"] = "ranking"
    rankings = graph.rank(rows,steps,goals)
    pool = _load(EvidencePool,rankings["pool"])
    _check(not pool.conflicts and set(rankings["rankings"])==set(goals))
    fused, ranked = [], []
    for i,(key,goal) in enumerate(goals.items()):
        table = rankings["rankings"][key]
        _check(not table["reason"] and 0<len(table["selected"])<=12)
        chain, selected = [], []
        for entry in table["fused"]:
            doc = pool.evidence[entry["key"]]
            _check(doc.chunk_id in candidates[i] and doc.chunk_id not in chain and doc.item_name==goal.item
                   and doc.content==originals[doc.item_name,doc.chunk_id] and doc.snapshot==run.request.snapshot)
            chain.append(doc.chunk_id)
        for ref in table["selected"]:
            doc = pool.evidence[ref]
            _check(doc.chunk_id in chain and doc.chunk_id not in selected and doc.item_name==goal.item)
            selected.append(doc.chunk_id)
        fused.append(chain)
        ranked.append(selected)

    output["state"] = "ownership"
    evidence = _Inspect(graph,service.confirm)
    evidence(intent,plan,pool,rankings["rankings"],run.request,attempts=[r.attempt for r in rows])
    owned = [[cid for cid in ids if (item,cid) in docs] for item,ids in zip(intent.items,ranked,strict=True)]
    expected = {(name,cid) for name,ids in zip(intent.items,owned,strict=True) for cid in ids}
    _check(all(owned) and expected==set(evidence.docs)
           and all(evidence.docs[k].content==docs[k] for k in expected))

    output["state"] = "window"
    material = [doc.model_dump() for doc in evidence.docs.values()]
    args = intent.items,owned,docs,material,graph.question
    ordinary = _window(evidence.base,*args,focus=False)
    focused = _window(evidence.focused,*args,focus=True)
    run.check()
    _check(read_only(service))
    output.update(state="ok",slots=list(zip(candidates,fused,ranked,owned,ordinary,focused,strict=True)))


def retrieve(service, request, arm, docs, originals):
    """原片和窗口只在当前进程内用于核验，调用方只能封存 score 的白名单输出。"""
    start = perf_counter()
    result = dict(state="blocked",slots=[],budget_ms=0)
    try:
        _inspect(service,request,arm,docs,originals,result)
    except TimeoutError:
        result["state"]="timeout"
    except Exception:
        pass  # 保留阶段，不记录宿主、输入或异常详情。
    result["ms"] = round((perf_counter()-start)*1000,3)
    if result["state"]=="ok" and result["ms"]>=result["budget_ms"]:
        result.update(state="timeout",slots=[])
    return result


def score(trace, case, *, arm=None):
    """记录六个阶段的数量及从 1 起的目标位置。可见必须同时满足正确原片与同一句短语。"""
    result = {k:trace[k] for k in ("state","ms","budget_ms")}
    result["slots"] = []
    if trace["state"]!="ok":
        return result
    _check((arm is None or arm==trace["arm"]) and trace["arm"] in ("whole","split","common")
           and trace["input_digest"]==_binding(case["items"],case["question"],trace["arm"]))
    total = len(case["items"])
    _check(total==len(trace["slots"]) and len(case["gold"])==len(case["phrases"]) in (0,total)
           and all(type(v) is str and v.strip() for v in (*case["gold"],*case["phrases"])))
    for i,slot in enumerate(trace["slots"]):
        target = case["gold"][i] if case["gold"] else None
        phrase = case["phrases"][i] if target else None
        positions = [s.index(target)+1 if target in s else None for s in slot[:4]]
        for rows in slot[4:]:
            positions.append(next((j for j,(cid,text) in enumerate(rows,1)
                                   if cid==target and phrase in "".join(text.split())),None))
        raw = json.dumps([case["items"][i],slot],ensure_ascii=False,separators=(",",":")).encode()
        result["slots"].append(dict(slot=i+1,counts=list(map(len,slot)),positions=positions,
                                    signature=sha256(raw).hexdigest()))
    return result


def _verified(config,group):
    docs, originals = _snapshot(config)
    # 旧快照已核实原始 660 条与唯一归属 616 条。逐个验证本期参考短语只指向一片。
    for case in group.values():
        for i,key in enumerate(case["gold"]):
            item,phrase = case["items"][i],case["phrases"][i]
            matches = {cid for (name,cid),text in docs.items() if name==item and phrase in "".join(text.split())}
            _check(matches=={key} and originals[item,key]==docs[item,key])
    return docs,originals


def _position(service,case,arm,docs,originals,n):
    from knowledge.evaluation import individual_benchmark as bench

    identity = dict(position=n,id=case["id"],arm=arm,repeat=1+(n>66))
    start = perf_counter()
    failure, budget = "retrieval",0
    try:
        trace = retrieve(service,bench.blind(case),arm,docs,originals)
        failure = "scoring"
        if bench.previous._positive(trace["budget_ms"],25000):
            budget = trace["budget_ms"]
        if trace["state"] in bench.FAILURES:
            failure = trace["state"]
        elif trace["state"]=="ok":
            result = dict(**identity,**score(trace,case,arm=arm))
            if bench._row_ok(result,n,case,arm):
                return result
            if budget and result["ms"]>=budget:
                failure = "timeout"
    except Exception:
        pass
    return dict(**identity,state=failure,slots=[],ms=max(.001,round((perf_counter()-start)*1000,3)),
                budget_ms=budget)


def _drive(runtime,service,group,docs,originals,sink):
    from knowledge.evaluation import individual_benchmark as bench

    for n,(key,arm) in enumerate(bench._schedule(group),1):
        if not bench.ready(runtime.snapshot()) or not read_only(service):
            return "unavailable"
        row = _position(service,group[key],arm,docs,originals,n)
        bench.previous.append(sink,row)
        print(n,key,arm,row["state"],row["ms"],flush=True)
        if row["state"]!="ok":
            return row["state"]
        if not bench.ready(runtime.snapshot()) or not read_only(service):
            return "unavailable"
    return "complete"


def run(config, *, read_only_vm, previous=None):
    from knowledge.api import live_manual, isolated_manual
    from knowledge.evaluation import individual_benchmark as bench

    if (read_only_vm is not True or os.environ.get("DEEPSEEK_API_KEY") or os.environ.get("OPENAI_API_KEY")
            or os.environ.get("PYTHON_DOTENV_DISABLED")!="1"):
        raise ValueError("unsafe_probe")
    with bench.reserve(previous=previous) as folder:
        group = bench.cases()
        meta = dict(before=None,after=None,calls=0,model=None,startup_ms=None,closed=False,
                    stop="before",runtime=None)
        with (folder/"rows.jsonl").open("xb") as sink:
            try:
                docs,originals = _verified(config,group)
                meta.update(before=bench.previous.SNAPSHOT,stop="startup")
                start = perf_counter()
                with isolated_manual.session(config) as runtime:
                    meta.update(startup_ms=round((perf_counter()-start)*1000,3),stop="connection")
                    try:
                        _check(bench.ready(runtime.snapshot()) and bench.previous._positive(meta["startup_ms"],120000))
                        service = live_manual.connect(config,retrieval_only=True)
                        _check(read_only(service) and list(service.catalog)==bench.inference_cases.catalog())
                        meta["stop"] = "unavailable"
                        meta["stop"] = _drive(runtime,service,group,docs,originals,sink)
                    except Exception:
                        pass
                    finally:
                        meta["runtime"] = runtime.snapshot()
                meta["closed"] = runtime.snapshot()["state"]=="closed"
                if meta["stop"]=="complete" and not meta["closed"]:
                    meta["stop"]="cleanup"
            except Exception:
                if meta["stop"]=="complete":
                    meta["stop"]="cleanup"
            finally:
                if meta["before"] is not None:
                    try:
                        if _verified(config,group)==(docs,originals):
                            meta["after"]=bench.previous.SNAPSHOT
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
    summary={k:v for k,v in result.items() if k!="rounds"}
    print("TRIAL",json.dumps(summary,allow_nan=False),flush=True)
    if not result["passed"]:
        raise SystemExit(1)


if __name__=="__main__":
    main()
