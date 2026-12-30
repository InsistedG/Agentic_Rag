"""SC-607 / TEST-607 · 只接受登记的前缀，完整规划拒绝不触发服务冷却。"""
from copy import deepcopy
import json

import pytest

from knowledge.evaluation import blind_run as run
from knowledge.test import live_phase23_probe as first,live_phase23_tail as tail
from knowledge.test.query.test_blind_run import rig,event,green,lines


def test_actual_sealed_prefix():
    """TEST-607 / SC-607 · 只核实首批身份、故障和账目，不重发已开始问题。"""
    rows,starts,checks,meta,iso=tail.prefix()
    assert len(rows)==len(starts)==8 and len(checks)==2 and meta["calls"]==23
    assert meta["stop"]=="recovery_failed" and iso["removed"]
    assert [r["position"] for r in rows if r["technical"]]==[4,7,8]
    assert all(not tail.service_fault(r) for r in rows)
    assert tail.remaining()[0]["position"]==9 and len(tail.remaining())==592


@pytest.mark.parametrize("error",["plan","review","timeout","cancelled","error","tool","incomplete","status","critical"])
def test_service_fault_is_not_the_score(error):
    row=dict(state=error,technical=True,strict=False,steps=[],events=[event()])
    if error=="tool":row.update(state="ok",steps=[dict(status="error")])
    if error=="status":row.update(state="plan",events=[event("rate_limit")])
    if error=="incomplete":row.update(state="plan",events=[])
    if error=="critical":row.update(state="plan",events=[event("auth")])
    assert tail.service_fault(row)==(error not in ("plan","review"))
    assert row["technical"] and not row["strict"]


@pytest.mark.parametrize("alter",["length","dispatch","authority","answer","cash","preflight","duplicate","receipt","seal"])
def test_changed_prefix_never_authorizes_resume(monkeypatch,alter):
    values=deepcopy(tail.prefix())
    rows,started,checks,meta,iso=values
    if alter=="length":rows.pop()
    if alter=="dispatch":started.append(started[0])
    if alter=="authority":iso["removed"]=False
    if alter=="answer":rows[0]["strict"]=not rows[0]["strict"]
    if alter=="cash":meta["calls"]=22
    if alter=="preflight":checks[-1]["report"]["ready"]=True
    if alter=="duplicate":rows[-1]=rows[0]
    if alter=="receipt":rows[0]["events"].pop()
    if alter=="seal":monkeypatch.setattr(tail,"ORIGINAL","f"*64)
    else:monkeypatch.setattr(first,"load",lambda *a:values)
    with pytest.raises(ValueError):tail.prefix()


@pytest.fixture
def resume(rig,monkeypatch,tmp_path):
    rig.seen.extend(rig.plans[:8])
    # 复用正式接口，仅替换外部收据和计算。
    def act(*a,**kw):
        from knowledge.test.query.test_blind_score import sample
        job=rig.plans[len(rig.seen)]
        assert a[1]==job["arm"] and a[2]==run.cases.blind(rig.group[job["id"]])
        rig.seen.append(job)
        result,case,_=sample(job["id"])
        book=rig.books[-1]
        if rig.denied:
            book.events=[event(rig.denied)]
            if rig.denied in ("quota","auth"):book.halt=rig.denied
            return dict(result,state="error",output=None)
        book.events=[] if case["expected"] in ("invalid","clarify") else [event()]*3
        if len(rig.seen) in (9,10,11,12):
            rig.books[-1].events=[event()]
            result=dict(result,state="plan",output=None)
        return result
    monkeypatch.setattr(run.agent,"execute",act)
    svc=type("Service",(),dict(client=rig))()
    rig.go=lambda:tail.drive(tmp_path.resolve(),svc,{},"synthetic",check=lambda:True)
    return rig


def test_exact_592_and_original_failure_counts(resume):
    summary=resume.go()
    assert summary["stop"]=="complete" and summary["positions"]==592 and resume.seen==resume.plans
    assert not resume.waits and resume.checked==[8,*range(60,600,60)]
    assert [r["position"] for r in lines(resume,"started.jsonl")]==list(range(9,601))
    assert sum(r["technical"] for r in lines(resume,"rows.jsonl"))==4
    assert len(lines(resume,"health.jsonl"))==10
    with pytest.raises(FileExistsError):resume.go()


@pytest.mark.parametrize("case",["health_once","quota","closed","before","account","cap","provider"])
def test_warmup_limits_and_health_gate(resume,monkeypatch,case):
    checks=[]
    def health(model):
        checks.append(1)
        result=green()
        if case=="before" or case=="health_once" and len(checks)==1:
            result["checks"][-1]["correct"]=False
            result["ready"]=False
        return result
    monkeypatch.setattr(run.guard,"health",health)
    if case=="quota":resume.denied="quota"
    if case=="cap":monkeypatch.setattr(run,"RESERVE",run.BUDGET)
    if case=="account":resume.connected=False
    if case=="closed":resume.denied="invalid_usage"
    if case=="provider":resume.denied="connect_timeout"
    result=resume.go()
    if case=="health_once":
        assert result["positions"]==592 and len(checks)==11 and resume.waits==[60]
    else:
        assert result["positions"]=={"quota":1,"closed":1,"provider":6}.get(case,0)
        assert result["stop"]!="complete"
        assert len(checks)<=3
    assert all(t>=60 for t in resume.waits)


@pytest.mark.parametrize("fault",["same","active","occupied","file","hash","proof","write","approval"])
def test_protocol_fences(tmp_path,monkeypatch,fault):
    root=tmp_path.resolve()/"tail"
    monkeypatch.setattr(tail,"ROOT",root)
    tail.freeze()
    assert tail.check()
    if fault=="approval":
        with pytest.raises(ValueError):tail.live(None,None,paid=False,temporary_vm=True)
        return
    if fault=="same":
        with pytest.raises(FileExistsError):tail.freeze()
        return
    if fault=="active":(root/".active").touch()
    if fault=="occupied":(root/"tail").mkdir()
    if fault=="file":(root/"protocol.json").write_text("{}")
    if fault=="hash":monkeypatch.setattr(tail,"ORIGINAL","a"*64)
    if fault=="proof":monkeypatch.setattr(tail,"BINDING","9"*64)
    if fault=="write":
        with tail.reserve():pass
    with pytest.raises(ValueError):
        with tail.reserve():pytest.fail("duplicates")


def test_budget_limit_itself_is_locked(monkeypatch):
    monkeypatch.setattr(run,"BUDGET",run.BUDGET+1)
    with pytest.raises(ValueError):tail.prefix()


def test_total_expenses_and_prefix_alignment(resume):
    from knowledge.test.query.test_blind_trial import shift
    head,_,old,base,iso=tail.prefix()
    summary=resume.go()
    rows,starts,checks=(lines(resume,k) for k in run.FILES)
    for n,r in enumerate(rows):
        shift(r,r["batch"]*8)
        starts[n]["start"]=r["start"]
    from datetime import datetime,timedelta
    for check in checks:
        first_time=datetime.fromisoformat(starts[check["before"]-8]["start"])
        for j,c in enumerate(check["report"]["checks"]):
            c["events"][0]["start"]=(first_time-timedelta(seconds=3-j)).isoformat()
    summary["end"]=rows[-1]["end"]
    summary["upper_nano"]=run.meter.expenses(
        [e for r in rows for e in r["events"]]+[e for h in checks for c in h["report"]["checks"] for e in c["events"]]
    )["timed_nano"]
    result=tail.audit(rows,starts,checks,summary,iso)
    assert result["all"]["calls"]==base["calls"]+summary["calls"]
    assert result["health"]["calls"]==35 and result["positions"]==600 and result["verified"]
    assert sum(v["technical"] for v in result["arms"].values())==7
    for key in ("upper_nano","checks","calls","positions"):
        with pytest.raises(ValueError):tail.audit(rows,starts,checks,dict(summary,**{key:0}),iso)
    assert not tail.audit(rows,starts,checks,summary,dict(iso,removed=False))["verified"]
    with pytest.raises(ValueError):tail.audit(rows,starts[1:],checks,summary,iso)
    checks[0]["before"]=9
    with pytest.raises(ValueError):tail.audit(rows,starts,checks,summary,iso)
