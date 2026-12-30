"""SC-589 / TEST-589 · 真实图隔离演练与故障停派。全批替身复用封存索引，无模型权重。"""
from copy import deepcopy
import json

import pytest

from knowledge.api import live_manual,isolated_manual
from knowledge.evaluation import passage_benchmark as b, individual_benchmark as old
from knowledge.test import live_phase21_probe as p
from knowledge.test.query.test_passage_agent import env,A,B,ASK_A,ASK_B,Q,TEXT
from knowledge.test.query.test_passage_tokens import Fake
from knowledge.test.query.test_individual_run import Offline
from knowledge.test.query.test_passage_metrics import build


pytestmark=pytest.mark.usefixtures("isolated")


@pytest.fixture
def inputs(env):
    service=env["service"]
    service.client=service.hyde_client=service.kg_client=None
    docs={}
    case=dict(items=[A,B],question=Q,id="R01",gold=[],phrases=["不能录像","位于背面"])
    for name in (A,B):
        env["raw"][name][1]="甲"*615+"\n"+TEXT[name][0]
        for text in env["raw"][name]:
            cid=str(env["lab"].entry(name,text)["chunk_id"])
            docs[name,cid]=text
        case["gold"].append(cid)
    yield service,case,docs
    assert not env["client"].sent and not env["lab"].calls["hyde"] and not env["lab"].calls["kg_load"]


@pytest.mark.parametrize("arm",["whole","split"])
@pytest.mark.parametrize("reverse",[True,False])
def test_one_retrieval_two_projections_per_position(inputs,env,arm,reverse):
    """TEST-589 / SC-589 · 文件内容只留在进程，两个投影共用一次召回和一张融合表。"""
    service,case,docs=inputs
    if reverse:case["question"]="第二款"+ASK_B+"第一款"+ASK_A
    raw=p.retrieve(service,old.blind(case),arm,docs,docs)
    assert raw["state"]=="ok" and env["lab"].calls["embedding"]==2
    assert len(env["ranked"])==2 and len(env["short"])==2 and list(map(len,env["owners"]))==[2,2,2,4]
    expected=[name+" 手册 "+(part if arm=="split" else case["question"])
              for name,part in zip((A,B),(ASK_A,ASK_B))]
    assert env["queries"]==expected==[r[0] for r in env["ranked"]]
    assert env["short"]==[[[ASK_A,TEXT[A][0]]],[[ASK_B,TEXT[B][0]]]]
    assert 0<raw["extra_ms"]<raw["ms"]<raw["budget_ms"]<=25000
    row=p.score(raw,case,Fake(),arm=arm)
    assert row.keys()=={"state","ms","budget_ms","extra_ms","base","protected","changes"}
    for i,change in enumerate(row["changes"]):
        assert row["base"][i]["positions"]==[2,2,None,None,None,None]
        assert row["protected"][i]["positions"]==[2,2,1,1,1,1]
        assert change["before"]==[1] and change["after"]==[2,1] and change["owned"]==[1,2]
        assert change["pairs"]==[2] and change["action"]=="restored"
        assert change["input"]["extra"]["phrase"] and change["input"]["extra"]["line"]
        assert not change["input"]["phrase"]
        assert change["input"]["retained"]==508-len(expected[i])
    text=json.dumps(row,ensure_ascii=False)
    assert not any(s in text for s in (*docs.values(),*case["items"],*case["gold"],*case["phrases"],Q))
    assert len(env["short"])==2


@pytest.mark.parametrize("question",["两款各有什么 HDMI 使用限制？","两款 HDMI 规格是否相同？"])
@pytest.mark.parametrize("unknown",[True,False])
def test_common_no_supplement_or_duplicate_retrieval(inputs,env,question,unknown):
    service,case,docs=inputs
    case.update(question=question)
    if unknown:case.update(gold=[],phrases=[])
    trace=p.retrieve(service,old.blind(case),"common",docs,docs)
    assert trace["state"]=="ok"
    row=p.score(trace,case,Fake(),arm="common")
    assert row["base"]==row["protected"] and row["extra_ms"]==0
    assert len(env["owners"])==1 and env["lab"].calls["embedding"]==2
    assert len(env["ranked"])==2 and env["short"]==[]
    assert all(c["action"]=="common" and not c["pairs"] and (c["input"] is None)==unknown for c in row["changes"])


@pytest.mark.parametrize("field",["gold","expected","extra","phrases","id","directions","client","hyde_client",
                                   "kg_client","arm","other","question"])
def test_block_generation_and_hints(inputs,env,field):
    service,case,docs=inputs
    request=old.blind(case)
    arm="whole"
    if field.endswith("client"):setattr(service,field,object())
    elif field=="arm":arm="common"
    elif field=="other":arm="unknown"
    elif field=="question":request["question"]="两款允许外接吗？"
    else:request[field]="forbidden"
    assert p.retrieve(service,request,arm,docs,docs)["state"]=="blocked"
    assert not env["queries"] and not env["short"]


@pytest.mark.parametrize("step",range(1,5))
@pytest.mark.parametrize("fault",["outage","missing","extra","timeout","malformed"])
def test_verify_each_authorization(inputs,env,step,fault):
    service,case,docs=inputs
    original=service.confirm
    def confirm(keys):
        known=original(keys)
        if len(env["owners"])!=step:return known
        if fault=="outage":raise RuntimeError("test")
        if fault=="timeout":raise TimeoutError
        if fault=="missing":return set()
        if fault=="extra":return known|{("unknown","wrong")}
        return list(known)
    service.confirm=confirm
    trace=p.retrieve(service,old.blind(case),"whole",docs,docs)
    assert trace["state"]!="ok" and "base" not in trace and "protected" not in trace
    assert env["lab"].calls["embedding"]==2


@pytest.mark.parametrize("arm",["whole","split"])
@pytest.mark.parametrize("fault",["changed","unknown","expired","wrong","swap","forged","misbound","foreign",
                                   "missing","short","duplicated","bad_pair"])
def test_no_unverified_projections(inputs,env,monkeypatch,arm,fault):
    service,case,docs=inputs
    originals=docs.copy()
    if fault=="changed":originals[A,case["gold"][0]]="changed"
    if fault=="unknown":docs.pop((B,case["gold"][1]))
    if fault=="expired":monkeypatch.setattr(p.PassageGraph,"protect",lambda *a:(_ for _ in ()).throw(TimeoutError()))
    if fault=="wrong":monkeypatch.setattr(p.PassageGraph,"protect",lambda *a:a[-1])
    if fault=="swap":
        choose=p.passage_rank.choose
        monkeypatch.setattr(p.passage_rank,"choose",lambda q,t:choose(q,t) if q==ASK_A else p.passage_rank.Passage("虚假内容行",0,5))
    trace=p.retrieve(service,old.blind(case),arm,docs,originals)
    if fault in ("changed","unknown","expired","wrong","swap"):
        assert trace["state"]!="ok" and "base" not in trace
        return
    assert trace["state"]=="ok"
    if fault=="forged":case["phrases"][0]="不存在的内容"
    if fault=="misbound":case["question"]="替换后的提问"
    if fault=="foreign":arm="common"
    if fault=="missing":trace["changes"].pop()
    if fault=="short":trace["protected"][0][2].pop(0)
    if fault=="duplicated":trace["changes"][0]["pairs"]*=2
    if fault=="bad_pair":trace["changes"][0]["after"]=[1,2]
    with pytest.raises(ValueError):p.score(trace,case,Fake(),arm=arm)


@pytest.fixture(scope="module")
def samples():
    return old.cases(),b.reference()


@pytest.fixture
def batch(samples,monkeypatch,tmp_path):
    group,ref=samples
    run=Offline(group)
    run.ref=ref
    for k in ("OPENAI_API_KEY","DEEPSEEK_API_KEY"):monkeypatch.delenv(k,raising=False)
    monkeypatch.setenv("PYTHON_DOTENV_DISABLED","1")
    monkeypatch.setattr(b,"ROOT",tmp_path.resolve()/"reports")
    monkeypatch.setattr(b,"FILES",("evaluation/passage_benchmark.py",))
    monkeypatch.setattr(old,"cases",lambda:group)
    monkeypatch.setattr(b,"reference",lambda:ref)
    monkeypatch.setattr(isolated_manual,"session",run.start)
    monkeypatch.setattr(live_manual,"connect",run.connect)
    monkeypatch.setattr(p.p20,"_snapshot",run.read)
    monkeypatch.setattr(b.passage_tokens,"load_local",lambda cfg:Fake())
    def retrieve(svc,request,arm,docs,originals):
        assert svc==run.service and request.keys()=={"items","question"}
        i=len(run.calls)
        assert old.blind(group[ref[i]["id"]])==request and arm==ref[i]["arm"]
        run.calls.append((request,arm))
        row=build(ref[i])
        return {k:v for k,v in row.items() if k not in ("position","id","arm","repeat")}
    run.retrieve=retrieve
    monkeypatch.setattr(p,"retrieve",retrieve)
    monkeypatch.setattr(p,"score",lambda trace,case,tokenizer,*,arm:deepcopy(trace))
    b.freeze()
    return run


def run():
    return p.run(None,read_only_vm=True)


def read():
    folder=b.ROOT/"run-1"
    return b.read(folder,b.seal(folder))


def test_full_batch(batch):
    result=run()
    assert result["passed"] and result["eligible"] and result["recorded"]==len(batch.calls)==132
    assert batch.reads==2 and batch.sessions==batch.connections==batch.closes==1
    assert result==b.evaluate(*read())
    with pytest.raises(ValueError):run()
    assert batch.reads==2


@pytest.mark.parametrize("fault",["api","openai","dotenv","missing","flag","number","truthy"])
def test_reserve_only_after_explicit_boundary(batch,monkeypatch,fault):
    if fault=="api":monkeypatch.setenv("DEEPSEEK_API_KEY","test")
    if fault=="openai":monkeypatch.setenv("OPENAI_API_KEY","test")
    if fault=="dotenv":monkeypatch.setenv("PYTHON_DOTENV_DISABLED","0")
    if fault=="missing":monkeypatch.delenv("PYTHON_DOTENV_DISABLED")
    with pytest.raises(ValueError):
        p.run(None,read_only_vm={"flag":False,"number":1,"truthy":"yes"}.get(fault,True))
    assert not batch.calls and not batch.reads and not (b.ROOT/"run-1").exists()


@pytest.mark.parametrize("fault",["before","tokenizer","after","startup","runtime","connection","model","close","catalog"])
def test_isolation_and_snapshot(batch,monkeypatch,fault):
    def error(*args,**kw):raise RuntimeError("private")
    if fault=="before":monkeypatch.setattr(p.p20,"_snapshot",error)
    if fault=="tokenizer":monkeypatch.setattr(b.passage_tokens,"load_local",error)
    if fault=="after":
        def read_later(cfg):
            if batch.reads:error()
            return batch.read(cfg)
        monkeypatch.setattr(p.p20,"_snapshot",read_later)
    if fault=="startup":monkeypatch.setattr(isolated_manual,"session",error)
    if fault=="connection":monkeypatch.setattr(live_manual,"connect",error)
    if fault=="model":batch.service.client=object()
    if fault=="catalog":batch.service.catalog=()
    if fault=="close":monkeypatch.setattr(batch,"snapshot",lambda:dict(state="ready",generation=1,failures=0,rebuilds=0))
    if fault=="runtime":
        def broken(*args):
            trace=batch.retrieve(*args)
            batch.generation=2
            return trace
        monkeypatch.setattr(p,"retrieve",broken)
    result=run()
    assert not result["passed"] and not result["eligible"]
    assert len(batch.calls)==(132 if fault in ("after","close") else 1 if fault=="runtime" else 0)
    rows,meta=read()
    assert batch.sessions==batch.closes and meta["stop"]!="complete" and "private" not in str(meta)
    if fault=="after":assert meta["after"] is None and meta["stop"]=="after"


@pytest.mark.parametrize("index",[1,3,65,66,67,132])
@pytest.mark.parametrize("fault",["blocked","ranking","retrieval","ownership","window","timeout","scoring","protection",
                                  "encoding","comparison","drift","unsafe","late","unknown","exception","empty","old"])
def test_fault_stops_immediately_without_raw_data(batch,monkeypatch,index,fault):
    def fail(*args):
        trace=batch.retrieve(*args)
        if len(batch.calls)!=index:return trace
        if fault=="exception":raise RuntimeError("private")
        if fault=="empty":return {}
        if fault=="old":trace["base"][0]["signature"]="a"*64
        elif fault=="unsafe":trace["secret"]="private"
        elif fault=="late":trace["ms"]=trace["budget_ms"]
        elif fault=="unknown":trace.update(state="private")
        elif fault=="drift":trace["changes"][0]["owned"]=[]
        else:trace.update(state=fault)
        return trace
    monkeypatch.setattr(p,"retrieve",fail)
    result=run()
    assert not result["passed"] and result["errors"]==[index]
    assert result["recorded"]==len(batch.calls)==index and result["unexecuted"]==list(range(index+1,133))
    rows,meta=read()
    assert meta["stop"] in b.FAILURES and rows[-1]["state"]==meta["stop"]
    assert rows[-1]["base"]==rows[-1]["protected"]==rows[-1]["changes"]==[] and rows[-1]["extra_ms"]==0
    assert "private" not in str((rows,meta)) and "secret" not in str(rows)
    assert batch.reads==2 and batch.closes==1
