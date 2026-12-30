"""SC-603 / TEST-603 · 未通过预检不能发题，逐次计费，异常停派和首批保留。"""
from datetime import datetime,timezone,timedelta
from types import SimpleNamespace
import json
import pytest

from knowledge.evaluation import blind_run as run,blind_cases as cases,inference_run as guard
from knowledge.test.query.test_blind_score import sample


def now():
    return datetime.now(timezone.utc).isoformat()


def event(kind="ok"):
    code={"ok":200,"quota":402,"auth":401,"rate_limit":429,"no_usage":200,"invalid_usage":200}.get(kind)
    usage=dict(prompt_tokens=60,prompt_cache_hit_tokens=5,prompt_cache_miss_tokens=55,
               completion_tokens=5,total_tokens=65) if kind=="ok" else None
    return dict(start=now(),sent=True,status=code,outcome=kind,usage=usage,head_ms=1 if code else None,ms=2)


def green():
    d=datetime.now(timezone.utc)
    checks=[]
    for j,(name,_,_) in enumerate(guard.CHECKS):
        e=event()
        e["start"]=(d-timedelta(seconds=3-j)).isoformat()
        checks.append(dict(name=name,correct=True,events=[e]))
    return dict(model="deepseek-flash",checks=checks,ready=True)


class Ledger:
    def __init__(self,model,limit):
        model.books.append(self)
        self.limit=limit;self.sent=0;self.halt=None;self.pause=False;self.recoveries=0
        self.active=False;self.events=[]
    def __enter__(self):return self
    def __exit__(self,*args):assert not self.active
    def begin(self,n):
        assert n==12 and not self.active and not self.pause and self.sent+n<=self.limit
        self.active=True;self.events=[]
    def finish(self):
        self.active=False
        self.sent+=len(self.events)
        return self.events
    def suspend(self):self.pause=True
    def resume(self,data):
        assert self.pause and guard.valid(data)
        self.pause=False;self.recoveries+=1


@pytest.fixture
def rig(tmp_path,monkeypatch):
    group=cases.load()
    plans=cases.schedule()
    state=SimpleNamespace(books=[],checked=[],seen=[],waits=[],plans=plans,folder=tmp_path.resolve(),
                          connected=True,catalog=True,denied=False,corrupt=False,unknown=False)
    svc=SimpleNamespace(client=state)
    state.group=group
    data={k:sample(k) for k in group}
    docs={}
    for raw,case,part in data.values():docs.update(part)
    def execute(service,arm,payload,*,memory,mode):
        n=len(state.seen)
        pos=plans[n]
        state.seen.append(pos)
        case=group[pos["id"]]
        assert payload==cases.blind(case) and arm==pos["arm"] and svc is service
        assert mode==(case["mode"] if case["kind"]=="memory" else "")
        assert memory=="synthetic"
        ledger=state.books[-1]
        assert ledger.active
        raw,target,part=data[pos["id"]]
        if state.denied:
            ledger.events=[event(state.denied)]
            if state.denied=="rate_limit":ledger.pause=True
            if state.denied in ("quota","auth"):ledger.halt=state.denied
            return dict(raw,output=None,state="error")
        if state.corrupt:raise ValueError("confidential")
        ledger.events=[] if case["expected"] in ("clarify","invalid") else [event()]*3
        if state.unknown:ledger.events.append(event())
        return raw
    def health(_):
        state.checked.append(len(state.seen))
        return green()
    monkeypatch.setattr(run,"TrialBook",Ledger)
    monkeypatch.setattr(run.guard,"available",lambda:state.connected)
    monkeypatch.setattr(run.guard,"health",health)
    monkeypatch.setattr(run.agent,"execute",execute)
    monkeypatch.setattr(run,"sleep",lambda seconds:state.waits.append(seconds))
    def judge(raw,case,all_docs):
        # 替身原片只用于本题，同一商品在其他题中的假片不作为当前依据。
        return state.real_score(raw,case,data[case["id"]][2])
    state.real_score=run.score.assess
    monkeypatch.setattr(run.score,"assess",judge)
    state.drive=lambda:run.drive(state.folder,svc,docs,"synthetic",check=lambda:state.catalog)
    return state


def lines(rig,filename):
    return [json.loads(v) for v in (rig.folder/filename).read_bytes().splitlines()]


def test_offline_all_positions_one_dispatch(rig):
    """TEST-603 / SC-603 · 不重发、不用后续成功覆盖首批，所有预检、派发和回执可核算。"""
    summary=rig.drive()
    assert summary["stop"]=="complete" and summary["positions"]==600 and summary["calls"]==1650
    assert rig.checked==list(range(0,600,60)) and len(rig.books)==10
    assert rig.seen==cases.schedule() and not rig.waits
    assert len(lines(rig,"rows.jsonl"))==len(lines(rig,"started.jsonl"))==600
    assert len(lines(rig,"health.jsonl"))==10
    with pytest.raises(FileExistsError):rig.drive()
    assert len(rig.seen)==600


@pytest.mark.parametrize("kind",["auth","quota","no_usage","invalid_usage","connect_timeout","rate_limit"])
def test_unpaid_or_rejected_attempts_remain_faults(rig,kind):
    rig.denied=kind
    out=rig.drive()
    assert out["stop"]!="complete"
    expected={"connect_timeout":6,"rate_limit":3}.get(kind,1)
    assert len(rig.seen)==out["positions"]==expected
    if expected>1:
        assert rig.waits==[60,60] and len(rig.checked)==3
    assert all(r["technical"] and not r["strict"] for r in lines(rig,"rows.jsonl"))


@pytest.mark.parametrize("issue",["no_account","before","catalog","late","stale","changed","payload",
                                  "budget","no_receipt","bypass","invalid_ledger"])
def test_stops_before_more_side_effects(rig,monkeypatch,issue):
    if issue=="no_account":rig.connected=False
    if issue=="catalog":rig.catalog=False
    if issue=="budget":monkeypatch.setattr(run,"BUDGET",3)
    if issue in ("before","late","stale"):
        def health(model):
            result=green()
            if issue=="before" or issue=="late" and len(rig.seen)>=60:result["ready"]=False
            if issue=="stale":result["checks"][0]["events"][0]["start"]="2020-02-10T10:34:00+00:00"
            return result
        monkeypatch.setattr(run.guard,"health",health)
    if issue=="payload":rig.corrupt=True
    if issue=="invalid_ledger":rig.unknown=True
    if issue in ("changed","bypass","no_receipt"):
        call=run.agent.execute
        def wrapped(*a,**kw):
            raw=call(*a,**kw)
            if issue=="changed":rig.catalog=False
            if issue=="bypass":raw["output"]["usage"]["reserved"]=9
            if issue=="no_receipt":rig.books[-1].events=[]
            return raw
        monkeypatch.setattr(run.agent,"execute",wrapped)
    result=rig.drive()
    assert result["stop"]!="complete"
    assert len(rig.seen)==(60 if issue=="late" else 1 if issue in
                           ("changed","bypass","no_receipt","payload","invalid_ledger") else 0)
    assert all("confidential" not in p.read_text("utf8") for p in rig.folder.glob("*.jsonl"))


def test_preregister_before_work(rig,monkeypatch):
    original=run.agent.execute
    def check(*a,**kw):
        assert len(lines(rig,"started.jsonl"))==len(rig.seen)+1
        return original(*a,**kw)
    monkeypatch.setattr(run.agent,"execute",check)
    rig.denied="auth"
    assert rig.drive()["stop"]=="auth"


@pytest.mark.parametrize("index",[0,17,59,60,240,311,599])
def test_never_retry_a_bad_position(rig,monkeypatch,index):
    original=run.agent.execute
    def check(*a,**kw):
        if len(rig.seen)==index:rig.denied="quota"
        return original(*a,**kw)
    monkeypatch.setattr(run.agent,"execute",check)
    result=rig.drive()
    assert result["stop"]=="quota" and result["positions"]==index+1
    assert rig.seen==rig.plans[:index+1] and len(lines(rig,"started.jsonl"))==index+1
