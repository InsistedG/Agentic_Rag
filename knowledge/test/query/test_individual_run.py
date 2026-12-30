"""SC-581 / TEST-581 · 首批、封存、环境保护与技术终止。"""
from contextlib import contextmanager
from types import SimpleNamespace

import pytest

from knowledge.api import isolated_manual, live_manual
from knowledge.evaluation import individual_benchmark as bench
from knowledge.test import live_phase20_probe as probe


pytestmark = pytest.mark.usefixtures("isolated")


class Offline:
    def __init__(self,group):
        self.group = group
        self.calls = []
        self.service = SimpleNamespace(client=None,kg_client=None,hyde_client=None,
                                       catalog=tuple(bench.inference_cases.catalog()))
        self.docs = {}
        for case in group.values():
            for name,cid,text in zip(case["items"],case["gold"],case["phrases"]):
                self.docs[name,cid]=text+"。"
        self.state="new"
        self.generation=1
        self.closes=self.reads=self.sessions=self.connections=0

    def snapshot(self):
        return dict(state=self.state,generation=self.generation,
                    failures=self.generation-1,rebuilds=self.generation-1)

    @contextmanager
    def start(self,config):
        assert self.state=="new"
        self.sessions+=1
        self.state="ready"
        try:
            yield self
        finally:
            self.closes+=1
            self.state="closed"

    def read(self,config):
        self.reads+=1
        return self.docs.copy(),self.docs.copy()

    def connect(self,config,*,retrieval_only=False):
        assert retrieval_only is True and self.state=="ready"
        self.connections+=1
        return self.service

    def retrieve(self,service,request,arm,docs,originals):
        assert service==self.service and request.keys()=={"items","question"}
        self.calls.append((request,arm))
        slots=[]
        for name in request["items"]:
            key,text=next(((k,t) for k,t in docs.items() if k[0]==name),((name,"1"),"没有可用参考资料"))
            cid=key[1]
            slots.append(([cid],[cid],[cid],[cid],[(cid,text)],[(cid,text)]))
        return dict(arm=arm,state="ok",input_digest=probe._binding(**request,arm=arm),slots=slots,
                    ms=30,budget_ms=25000)


@pytest.fixture(scope="module")
def group():
    return bench.cases()


@pytest.fixture
def lab(group,tmp_path,monkeypatch):
    run=Offline(group)
    for k in ("DEEPSEEK_API_KEY","OPENAI_API_KEY"):
        monkeypatch.delenv(k,raising=False)
    monkeypatch.setenv("PYTHON_DOTENV_DISABLED","1")
    monkeypatch.setattr(bench,"ROOT",tmp_path/"trial")
    monkeypatch.setattr(bench,"FILES",("test/live_phase20_probe.py",))
    monkeypatch.setattr(bench,"cases",lambda:group)
    monkeypatch.setattr(isolated_manual,"session",run.start)
    monkeypatch.setattr(live_manual,"connect",run.connect)
    monkeypatch.setattr(probe,"_snapshot",run.read,raising=False)
    monkeypatch.setattr(probe,"retrieve",run.retrieve)
    monkeypatch.setattr(probe,"perf_counter",iter(i/10 for i in range(3000)).__next__)
    bench.freeze()
    return run


def run():
    return probe.run(None,read_only_vm=True)


def read():
    folder=bench.ROOT/"run-1"
    return bench.read(folder,bench.seal(folder))


def test_complete_read_only_batch(lab):
    """TEST-581 / SC-581 · 每款检索只接收白名单字段，先取证后算分，不续写。"""
    result=run()
    assert result["passed"] and result["recorded"]==132
    assert lab.reads==2 and lab.connections==lab.sessions==lab.closes==1
    assert lab.calls==[(bench.blind(lab.group[key]),arm) for key,arm in bench.schedule()]
    rows,meta=read()
    assert result==bench.evaluate(rows,meta)
    assert meta["closed"] and meta["stop"]=="complete" and meta["calls"]==0 and meta["model"] is None
    assert meta["runtime"]==dict(state="ready",generation=1,rebuilds=0,failures=0)
    assert not (bench.ROOT/".active").exists()
    content=str(rows)+str(meta)
    assert all(case["question"] not in content and all(t not in content for t in case["phrases"]+case["gold"])
               for case in lab.group.values())
    with pytest.raises(ValueError):
        run()
    assert len(lab.calls)==132 and lab.reads==2


@pytest.mark.parametrize("fault",["key","openai","dotenv",False,None,1,0,"yes"])
def test_no_reservation_before_local_opt_in(lab,monkeypatch,fault):
    flags={"key":"DEEPSEEK_API_KEY","openai":"OPENAI_API_KEY","dotenv":"PYTHON_DOTENV_DISABLED"}
    if fault in flags: monkeypatch.setenv(flags[fault],"unsafe")
    with pytest.raises(ValueError,match="unsafe_probe"):
        probe.run(None,read_only_vm=True if fault in flags else fault)
    assert not (bench.ROOT/"run-1").exists() and not lab.sessions and not lab.reads


@pytest.mark.parametrize("fault",["client","kg_client","hyde_client","catalog","start","warm","connection",
                                  "before","after","changed","missing","multiple","close","runtime","catalog_order"])
def test_environment_is_guarded_and_never_recorded_as_success(lab,monkeypatch,fault):
    if fault in ("client","kg_client","hyde_client"): setattr(lab.service,fault,object())
    if fault=="catalog": lab.service.catalog=()
    if fault=="catalog_order": lab.service.catalog=lab.service.catalog[::-1]
    if fault=="warm": lab.generation=2
    if fault=="start": monkeypatch.setattr(isolated_manual,"session",lambda *_:1/0)
    if fault=="connection": monkeypatch.setattr(live_manual,"connect",lambda *a,**kw:1/0)
    if fault=="missing": del lab.docs[next(iter(lab.docs))]
    if fault=="multiple":
        name,key=next(iter(lab.docs))
        lab.docs[name,"other"]=lab.docs[name,key]
    def read_snapshot(config):
        docs,originals=lab.read(config)
        if fault=="before" or (fault=="after" and lab.reads==2):
            raise ValueError("private details")
        if fault=="changed" and lab.reads==2: originals["name","key"]="changed text"
        return docs,originals
    if fault=="close":
        @contextmanager
        def close(config):
            with lab.start(config) as runtime: yield runtime
            raise ValueError("private details")
        monkeypatch.setattr(isolated_manual,"session",close)
    if fault=="runtime":
        def change(*args):
            lab.generation=2
            return lab.retrieve(*args)
        monkeypatch.setattr(probe,"retrieve",change)
    monkeypatch.setattr(probe,"_snapshot",read_snapshot)
    result=run()
    assert not result["passed"] and not result["eligible"]
    assert len(lab.calls)==(132 if fault in ("after","changed","close") else 1 if fault=="runtime" else 0)
    assert lab.closes==lab.sessions
    rows,meta=read()
    assert "private details" not in str(meta) and meta["stop"]!="complete"
    if fault in ("before","multiple","missing"): assert not rows and lab.sessions==0
    if fault in ("changed","after"): assert not meta["after"] and meta["stop"]=="after"


@pytest.mark.parametrize("fault",["retrieval","window","ownership","ranking","timeout","scoring","wrong_role",
                                  "leak","wrong_budget","mismatch","empty","dropped","raised"])
@pytest.mark.parametrize("position",[1,3,66,67,132])
def test_fault_stops_dispatch_at_first_position(lab,monkeypatch,fault,position):
    def fail(*args):
        trace=lab.retrieve(*args)
        if len(lab.calls)!=position: return trace
        if fault=="raised": raise RuntimeError("private details")
        if fault=="empty": return {}
        if fault=="mismatch": trace["input_digest"]="0"*64
        elif fault=="wrong_role": trace["arm"]="extra"
        elif fault=="dropped": trace["slots"]=[]
        elif fault=="wrong_budget": trace["ms"]=trace["budget_ms"]
        elif fault=="leak": trace.update(state="private details",question="secret",slots=[])
        elif fault=="scoring": trace["slots"][0]=([],[],[],[],[],[])
        else: trace.update(state=fault,slots=[])
        return trace
    monkeypatch.setattr(probe,"retrieve",fail)
    result=run()
    assert not result["passed"] and not result["eligible"]
    assert len(lab.calls)==result["recorded"]==position and result["errors"]==[position]
    assert result["unexecuted"]==list(range(position+1,133))
    rows,meta=read()
    assert rows[-1]["state"]==meta["stop"] and meta["stop"] in bench.FAILURES
    assert rows[-1]["slots"]==[] and "private details" not in str((rows,meta)) and "secret" not in str(rows)
    assert lab.closes==1 and lab.reads==2


def test_real_planning_preflight(group):
    """固定的 30 个共同路径与 18 个配对输入逐一经过原授权计划检查。"""
    service=SimpleNamespace(catalog=bench.inference_cases.catalog())
    jobs=bench._schedule(group)
    for key,c in group.items():
        intent=probe.prepare(service,c["items"],c["question"],lambda _:None)
        assert not isinstance(intent,dict)
        plan=probe.Plan(version=1,steps=tuple(probe.Step(key=g.key,goal=g.key,tool="embedding") for g in intent.goals))
        assert (probe.bind(intent,plan,6) is intent)==((key,"common") in jobs)
