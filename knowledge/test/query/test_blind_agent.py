"""SC-601 / TEST-601 · 三版原入口、设备记忆和异常输入。"""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from types import SimpleNamespace

import pytest

from knowledge.evaluation import blind_cases as cases, blind_agent as b
from knowledge.processor.query_process.memory.device_memory import DeviceMemory
from knowledge.test.query.test_live_agent import A,B
from knowledge.test.query.test_live_constraints import simulated
from knowledge.test.query.test_clause_agent import answers


class Store:
    def __init__(self):
        self.data={}
        self.writes=[]
    def get(self,owner,slot):return self.data.get((owner,slot),[]).copy()
    def put(self,owner,slot,items):
        self.writes.append((owner,slot))
        self.data[owner,slot]=items.copy()
    def remove(self,owner,slot):self.data.pop((owner,slot),None)


@pytest.fixture
def memory(tmp_path):
    m=DeviceMemory(tmp_path/"heads.db",Store(),(A,B,"演示设备 C"))
    yield m
    m.close()


@pytest.mark.parametrize("mode",["store","change","forget"])
@pytest.mark.parametrize("items",[[A],[B],[B,A]])
def test_real_device_manager_and_no_residue(memory,mode,items):
    """TEST-601 / SC-601 · 一次选品、修改或遗忘后从设备记忆中恢复，同批其他身份必须不可见。"""
    expected=items.copy()
    recovered,record=b.recall(memory,mode,items)
    assert recovered==items==expected and recovered is not items
    assert record==dict(mode=mode,writes={"store":1,"change":2,"forget":3}[mode],
                        matched=True,isolated=True,forgotten=True)
    assert len(memory.store.writes)==(1 if mode=="store" else 2)
    assert not memory.store.data and not memory.db.execute("SELECT 1 FROM cleanup").fetchall()
    assert not any(token in str(record) for token in (A,B,memory.store.writes[0][0]))


def test_parallel_owners_do_not_share(memory):
    with ThreadPoolExecutor(max_workers=4) as pool:
        names=[[A],[B],[B,A],[A,B]]*4
        assert list(pool.map(lambda v:b.recall(memory,"change",v)[0],names))==names
    assert len(set(owner for owner,_ in memory.store.writes))==len(names) and not memory.store.data


@pytest.mark.parametrize("fault",["pending","leak","read","replace","deleted","version","crash"])
def test_memory_fault_never_reaches_candidate(memory,monkeypatch,fault):
    svc=SimpleNamespace(agent_query=lambda *a,**k:pytest.fail("query"))
    old=memory.read
    calls=[]
    def read(owner):
        calls.append(owner)
        saved=old(owner)
        if fault=="pending":saved["pending"]=True
        if fault=="leak" and owner!=calls[0]:saved["items"]=[A]
        if fault=="read" and saved["items"]:saved["items"]=[]
        if fault=="replace" and saved["items"]==[A]:saved["items"]=[B]
        if fault=="deleted" and saved["version"]>=2 and not saved["items"]:saved["items"]=[A]
        if fault=="version" and saved["version"]:saved["version"]=0
        if fault=="crash":raise RuntimeError("private")
        return saved
    monkeypatch.setattr(memory,"read",read)
    with pytest.raises(b.MemoryFault):
        b.execute(svc,"A",dict(items=[A],question="怎样打开设备？"),memory=memory,mode="change")


@pytest.mark.parametrize("arm",["A","B","C"])
@pytest.mark.parametrize("mode",["","store","forget","change"])
def test_actual_graph_no_answer_leak_and_trace(isolated,monkeypatch,memory,arm,mode):
    text="机身背面是 HDMI 接口。"
    svc,client,_=simulated(monkeypatch,{A:[text]},answers("fact"),initial=lambda _:"supports")
    payload=dict(items=[A],question="HDMI 接口在什么位置？")
    previous=deepcopy(payload)
    raw=b.execute(svc,arm,payload,memory=memory,mode=mode)
    assert raw["state"]=="ok" and raw["ms"]>0 and raw["output"]["reason"]=="facts"
    assert raw["output"]["sources"][0]["text"]==text
    assert [label for label,slot,v in raw["events"]]==["ranked","owned","visible","selected","approved","published"]
    assert raw["events"][-1][2][0][1]==text and previous==payload
    assert bool(raw["memory"])==bool(mode)
    assert all(k not in str(client.sent) for k in ("anchor","expected","rank_mrr","gold","memory_owner"))
    assert len(client.review_prompts)==1
    assert all(("polarity" in r["review"][0])==(arm=="A") for r in client.sent if "review" in r)


@pytest.mark.parametrize("arm",["A","B","C"])
@pytest.mark.parametrize("q",range(96,101))
def test_bad_input_never_sends(isolated,monkeypatch,q,arm):
    svc,client,lab=simulated(monkeypatch,{},answers())
    svc.catalog=tuple(cases.catalog().values())
    raw=b.execute(svc,arm,cases.blind(cases.load()[f"P{q:03}"]))
    assert raw["state"]=="invalid" and not raw["events"] and not client.sent and not lab.calls["embedding"]


@pytest.mark.parametrize("field",["gold","expected","id","claims","anchor","keys","task","system","mode"])
def test_no_oracle_payload(field):
    with pytest.raises(ValueError):
        b.execute(None,"C",dict(items=[A],question="查设备。",**{field:1}))


@pytest.mark.parametrize("arm",[None,"D",True,0,"agent",{},[]])
def test_unknown_arm_rejected(arm):
    with pytest.raises(ValueError):b.execute(None,arm,dict(items=[A],question="测试手册"))


@pytest.mark.parametrize("issue",["invalid_plan","invalid_review","plan_rejected","timeout","runtime","cancelled"])
def test_failure_states_separate(issue):
    def run(*a,**kw):
        exc={"timeout":TimeoutError,"runtime":RuntimeError,"cancelled":PermissionError}.get(issue,ValueError)
        raise exc(issue)
    svc=SimpleNamespace(agent_query=run)
    row=b.execute(svc,"A",dict(items=[A],question="如何连接设备？"))
    assert row["state"] in ("error","timeout","cancelled","plan","review")
    assert not row["output"] and not row["events"] and row["ms"]>0


def test_version_dispatch_uses_only_approved_parameters(monkeypatch):
    calls=[]
    def capture(*args,**kwargs):
        calls.append((args,kwargs));return {"reason":"unknown"}
    svc=SimpleNamespace(agent_query=capture)
    monkeypatch.setattr(b.qualified_review,"query",capture)
    for arm in ("A","B","C"):b.execute(svc,arm,dict(items=[A],question="样例问题？"))
    assert calls[0][0]==calls[1][0]==([A],"样例问题？")
    assert calls[2][0]==(svc,[A],"样例问题？")
    assert calls[1][1]["scoped"] is True
    assert all(set(kw)<= {"observer","scoped","progress"} for _,kw in calls)
