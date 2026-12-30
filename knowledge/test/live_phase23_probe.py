"""Phase 23 · 独立手册、首批登记、真实请求与可离线核验的封存工件。导入不联网。"""
from contextlib import contextmanager
from datetime import timedelta
from functools import partial
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from time import sleep

from knowledge.evaluation import blind_corpus as corpus,blind_cases as cases,blind_index as idx
from knowledge.evaluation import blind_agent as agent,blind_metrics as metrics,blind_run as run
from knowledge.evaluation import inference_run as guard,qualified_evidence as previous
from knowledge.evaluation.bge_reliability import _json,_load,_local,_require,_signature,BASE
from knowledge.test.live_phase18_probe import _snapshot


ROOT=BASE/"evaluation/reports/phase23"
FILES=tuple(sorted(set(previous.FILES)|{
    "evaluation/blind_corpus.py","evaluation/blind_cases.py","evaluation/blind_score.py",
    "evaluation/blind_index.py","evaluation/blind_run.py","evaluation/blind_metrics.py",
    "evaluation/blind_agent.py","test/live_phase23_probe.py","evaluation/data/blind_cases_v1.json",
    "evaluation/data/blind_sources_v1.json","evaluation/inference_run.py","evaluation/reports/phase22/protocol.json",
    "processor/query_process/memory/device_memory.py","processor/query_process/memory/mem0_devices.py",
    "processor/query_process/memory/profile_facts.py","processor/query_process/memory/manager.py",
    "processor/query_process/nodes/search_embedding_hyde.py","processor/query_process/nodes/query_kg.py",
    "processor/query_process/exceptions.py","test/live_phase13_probe.py",
    *(str(p.relative_to(BASE)).replace("\\","/") for prefix in ("processor/query_process/agent",
       "processor/query_process/retrieval") for p in (BASE/prefix).glob("*.py"))
}))
_read=previous._raw
_digest=corpus.digest


def protocol():
    _require(previous.check()=="094f2d57423ce440a63529a084f025d72995cf8628a2c0ddcc20c7fd0ded4fb9")
    return dict(schema=1,model="deepseek-flash",arms=dict(A="default",B="scoped",C="qualified"),
                jobs=cases.schedule(),questions=cases.QUESTIONS,sources=corpus.SOURCE,corpus=cases.CORPUS,
                files={k:_digest(_read(BASE/k)) for k in FILES},cost_limit=run.BUDGET,max_checks=30,max_calls=7290,
                selection=dict(strict=80,paired_p=.025,minimum_advantage=1,max_faults=1,
                               memory=10,safety=5,ratio=1.2,required=600),production=False)


def freeze():
    raw=_json(protocol())
    _local(ROOT).mkdir(parents=True,exist_ok=True)
    with _local(ROOT/"protocol.json").open("xb") as output:
        output.write(raw)


def check():
    body=_read(ROOT/"protocol.json")
    _require(body==_json(protocol()))
    return _digest(body)


@contextmanager
def reserve():
    check()
    lock=_local(ROOT/".active")
    try:
        lock.open("xb").close()
    except FileExistsError:
        raise ValueError("trial_active") from None
    try:
        folder=_local(ROOT/"run-1")
        _require(not folder.exists())
        folder.mkdir()
        yield folder
    finally:
        lock.unlink()


def close(folder,summary,isolation):
    _require(folder==ROOT/"run-1")
    record=dict(protocol=check(),summary=summary,isolation=isolation,
                files={k:_digest(_read(folder/k)) for k in run.FILES})
    with _local(folder/"manifest.json").open("xb") as handle:
        handle.write(_json(record))


def seal():
    folder=_local(ROOT/"run-1")
    files=sorted(folder.iterdir())
    _require([f.name for f in files]==sorted([*run.FILES,"manifest.json"]))
    return _digest(_json({f.name:_digest(_read(f)) for f in files}))


def load(stamp):
    _require(_signature(stamp) and seal()==stamp)
    folder=ROOT/"run-1"
    manifest=_load(_read(folder/"manifest.json"))
    _require(manifest.keys()=={"files","protocol","summary","isolation"} and manifest["protocol"]==check()
             and set(manifest["files"])==set(run.FILES))
    groups=[]
    for k in run.FILES:
        raw=_read(folder/k)
        _require(_digest(raw)==manifest["files"][k])
        groups.append([_load(v) for v in raw.splitlines(keepends=True)])
    _require(seal()==stamp)
    return *groups,manifest["summary"],manifest["isolation"]


def replay(stamp,*,docs=None):
    return audit(*load(stamp),docs=docs)


def _checks(health,rows,start,end):
    warm=[]
    last=-1
    completed=set()
    for j,g in enumerate(health,1):
        _require(g.keys()=={"index","before","batch","recovery","report"}
                 and type(g["index"]) is type(g["before"]) is type(g["batch"]) is int and g["index"]==j
                 and type(g["recovery"]) is bool)
        offset,report=g["before"],g["report"]
        _require(last<offset<=len(rows) and offset<600 and g["batch"]==offset//60+1)
        last=offset
        _require(report.keys()=={"model","checks","ready"} and report["model"]=="deepseek-flash"
                 and type(report["ready"]) is bool and 1<=len(report["checks"])<=3)
        previous_end=guard._utc(rows[offset-1]["end"]) if offset else start
        before=guard._utc(rows[offset]["start"]) if offset<len(rows) else end
        if g["recovery"]:
            _require(offset and rows[offset-1]["technical"])
            previous_end+=timedelta(seconds=60)
        else:
            _require(offset%60==0)
        for k,c in enumerate(report["checks"]):
            _require(c.keys()=={"name","correct","events"} and c["name"]==guard.CHECKS[k][0]
                     and type(c["correct"]) is bool and len(c["events"])<=1)
            for event in c["events"]:
                when=run.meter._check(event)
                _require(previous_end<=when<=before)
                previous_end=when
                warm.append(event)
        if offset<len(rows):
            _require(guard.valid(report,now=before))
            completed.add(offset)
    _require(set(range(0,len(rows),60))<=completed)
    return warm


def audit(rows,starts,health,meta,isolation,*,docs=None):
    _require(type(meta) is dict and meta.keys()=={"positions","start","end","checks","calls","stop","upper_nano"}
             and all(type(meta[k]) is int and meta[k]>=0 for k in ("positions","checks","calls","upper_nano"))
             and len(rows)==len(starts)==meta["positions"]<=600 and len(health)==meta["checks"]<=30
             and type(meta["stop"]) is str and (meta["stop"]!="complete" or len(rows)==600))
    jobs=cases.schedule()
    start,end=guard._utc(meta["start"]),guard._utc(meta["end"])
    previous_end=start
    for job,r,receipt in zip(jobs,rows,starts):
        _require(_json(receipt)==_json(dict(**job,start=r["start"]))
                 and previous_end<=guard._utc(r["start"])<=guard._utc(r["end"])<=end)
        previous_end=guard._utc(r["end"])
    health_events=_checks(health,rows,start,end)
    all_events=health_events+[e for row in rows for e in row["events"]]
    warm=run.meter.expenses(health_events)
    cost=run.meter.expenses(all_events)
    _require(cost["calls"]==meta["calls"]<=7290 and warm["calls"]<=90
             and cost["timed_nano"]+run.RESERVE*cost["unknown"]==meta["upper_nano"])
    clean=dict(original=True,post=True,index=True,removed=True,memory=True,closed=True,
               runtime=dict(state="ready",generation=1,failures=0,rebuilds=0))
    verified=(_json(isolation)==_json(clean) and meta["stop"]=="complete" and meta["upper_nano"]<=run.BUDGET
              and not cost["unknown"] and not any(r["state"]=="integrity" for r in rows))
    return dict(**metrics.evaluate(rows,verified=verified,docs=docs),all=cost,health=warm,stop=meta["stop"])


def maps(rows):
    return {(r["item_name"],r["chunk_id"]):r for r in rows}


def assemble(db,graph,s,model):
    from knowledge.processor.query_process.config import QueryConfig
    from knowledge.processor.query_process.retrieval.registry import Registry
    from knowledge.services.live_manual_service import LiveManualService
    from knowledge.tools.milvus_utils import get_milvus_client

    _require(db is get_milvus_client())
    registry=Registry(QueryConfig(chunks_collection=s.chunks,long_term_memory_enabled=False,
                     entity_name_collection=s.entities,kg_max_total_chunks=16,hyde_search_limit=16,
                     web_public_queries=(),use_search_limits=True,embedding_search_limit=16,
                     rrf_max_results=16,rerank_min_top_k=10,rerank_max_top_k=12))
    return LiveManualService(sorted(cases.catalog().values()),registry,model,partial(graph.confirm,s),
                             read_session=partial(graph.reader,s),
                             hyde_client=model.model_copy(update={"model_kwargs":{}}) if model is not None else None)


def smoke(service,graph,s,plan,memory):
    """只以非正式问题验证原图取证和图数据库绑定，全程不发送模型请求。"""
    from knowledge.test.live_phase13_retrieval import inspect_case
    from knowledge.services.live_manual_service import LiveManualService
    from knowledge.services.live_agent import LiveRun

    readonly=LiveManualService(service.catalog,service.registry,None,service.confirm,read_session=service.read_session)
    names=list(readonly.catalog)
    restored,status=agent.recall(memory,"change",names[:2])
    _require(restored==names[:2] and status["forgotten"])
    report=inspect_case(readonly,dict(items=names[:1],question="如何找到产品的使用介绍？",
                                     id="diagnostic",gold=[],phrases=[]))
    _require(report["state"]=="measured")
    run0=LiveRun(readonly,None)
    node=run0._node("kg",service.registry.config)
    edge=plan["edges"][0]
    item=edge["item_name"]
    with graph.reader(s) as session:
        seeds=session.execute_read(node._tx_find_seeds,edge["left"],[item],5)
        _require(seeds and seeds[0]["item_name"]==item)
        triples=session.execute_read(node._tx_expand_triples,edge["left"],item,8)
        _require(triples)
    _require(node._get_chunk_refs(seeds,triples,8))
    print("ISOLATED_READBACK",len(names),len(plan["chunks"]),len(plan["entities"]),flush=True)


@contextmanager
def resources(config,root,rows,flags,*,use_model):
    from dotenv import dotenv_values
    from neo4j import GraphDatabase
    from knowledge.api import live_manual,isolated_manual
    from knowledge.tools.milvus_utils import get_milvus_client
    from knowledge.processor.query_process.memory.mem0_devices import open_devices

    original=_snapshot(config)
    flags["original"]=True
    options=dotenv_values(config,interpolate=False)
    live_manual._check_services(options)
    os.environ["MILVUS_URL"]=options["MILVUS_URL"]
    db=get_milvus_client(options["MILVUS_URL"])
    _require(db is not None)
    s=idx.space()
    driver=GraphDatabase.driver(options["NEO4J_URI"],auth=(options["NEO4J_USERNAME"],options["NEO4J_PASSWORD"]),
                                connection_timeout=4,connection_acquisition_timeout=6,max_transaction_retry_time=0)
    graph=idx.Graph(driver,options["NEO4J_DATABASE"])
    index=idx.Index(db,graph,s,root/(s.run+".ticket"))
    print("ISOLATED_SPACE",s.run,flush=True)
    try:
        with isolated_manual.session(config) as runtime:
            print("WORKER_READY",flush=True)
            try:
                with index.use(rows,runtime.embed) as plan:
                    service=assemble(db,graph,s,live_manual.deepseek() if use_model else None)
                    try:
                        with TemporaryDirectory(prefix="blind-memory-",dir=root) as tmp:
                            memory=open_devices(Path(tmp),service.catalog)
                            try:
                                smoke(service,graph,s,plan,memory)
                                flags["index"]=True
                                yield service,memory,runtime
                                flags["index"]=index.verify(plan)
                                flags["memory"]=not memory.db.execute("SELECT 1 FROM cleanup LIMIT 1").fetchone()
                                flags["memory"] &= not memory.db.execute("SELECT 1 FROM heads WHERE slot!='' LIMIT 1").fetchone()
                            finally:
                                memory.close()
                    finally:
                        if service.client is not None:
                            service.client.root_client.close()
            finally:
                flags["runtime"]=runtime.snapshot()
        flags["closed"]=runtime.snapshot()["state"]=="closed"
    finally:
        try:
            flags["removed"]=(not db.has_collection(s.chunks,timeout=8) and not db.has_collection(s.entities,timeout=8)
                              and graph.empty(s))
        finally:
            driver.close()
            db.close()
        flags["post"]=original==_snapshot(config)


def flags():
    return dict(original=False,post=False,index=False,removed=False,memory=False,closed=False,runtime=None)


def environment(checked,service,runtime):
    if runtime.snapshot()!=dict(state="ready",generation=1,rebuilds=0,failures=0):
        return False
    # 仅复查隔离库心跳。尚未开始的问题不能因临时断网而消耗模型额度。
    for attempt in range(31):
        try:
            if service.confirm([checked])=={checked}:
                return True
            return False
        except Exception:
            if attempt==30:
                return False
            if not attempt:
                print("PAUSED_BEFORE_DISPATCH",flush=True)
            sleep(20)
    return False


def live(config,root,*,paid=False,temporary_vm=False):
    _require(temporary_vm is True and paid is True and bool(os.environ.get("DEEPSEEK_API_KEY","").strip())
             and os.environ.get("PYTHON_DOTENV_DISABLED")=="1" and os.environ.get("HF_HUB_OFFLINE")=="1")
    check()
    folder=_local(ROOT/"run-1")
    _require(not folder.exists() and not (ROOT/".active").exists())
    rows=corpus.build(root)
    _require(cases.validate(rows))
    docs=maps(rows)
    state=flags()
    marker=next(iter(docs))
    with resources(config,root,rows,state,use_model=True) as (service,memory,runtime):
        with reserve() as dest:
            result=run.drive(dest,service,docs,memory,check=partial(environment,marker,service,runtime))
            print("END_DISPATCH",result["positions"],result["stop"],flush=True)
            # 在撤回外部数据前，按物理页和原文摘要复核现场返回的全部引文。
            actual=[_load(v) for v in _read(dest/"rows.jsonl").splitlines(keepends=True)]
            metrics.evaluate(actual,verified=False,docs=docs)
    close(folder,result,state)
    stamp=seal()
    print("SEALED",stamp,flush=True)
    return replay(stamp,docs=docs)
