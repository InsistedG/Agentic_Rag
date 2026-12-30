"""SC-557 / TEST-557 · 授权、批次、受控 SDK、回执和有限恢复。"""
import json
from types import SimpleNamespace

import httpx
import pytest

from knowledge.test import live_phase17_probe as p
from knowledge.test.query.test_clause_runner import sdk, valid_checks, votes
from knowledge.test.query.test_live_transport import client, packet


@pytest.fixture
def work(monkeypatch,tmp_path,isolated):
    monkeypatch.setattr(p,"ROOT",tmp_path)
    monkeypatch.setattr(p.pins,"PINNED",{})
    monkeypatch.setattr(p.guard,"available",lambda: True)
    return tmp_path


def seal(work):
    p.pins.PINNED.update({f.relative_to(work).as_posix():p.prior.fingerprint(f) for f in work.rglob("*.json*")})


@pytest.mark.parametrize("arg",[False,1,None,"yes",0])
def test_no_ambient_authorization(work,arg):
    with pytest.raises(ValueError,match="authorization_required"):
        p.run(SimpleNamespace(run_paid_live=arg))
    assert not list(work.iterdir())


@pytest.mark.parametrize("stage",["facts/","../pairs","pairs/x","FACTS",True,{},None])
def test_stage_enumeration(work,stage):
    with pytest.raises(ValueError):
        p.destination(stage)


def test_protocol_cannot_be_skipped(work):
    with pytest.raises(ValueError,match="invalid_protocol"):
        p.run(SimpleNamespace(run_paid_live=True,stage="pairs"))
    assert not list(work.rglob("*"))


def test_lock_preserves_outer_owner(work):
    with p.lock():
        with pytest.raises(FileExistsError),p.lock():
            pytest.fail("reentered")
        assert (work/".active").is_file()
    assert not (work/".active").exists()


def test_fact_requires_sealed_first_batch(work):
    with pytest.raises(ValueError,match="missing_control"):
        p.run(SimpleNamespace(run_paid_live=True,stage="facts"))


@pytest.mark.parametrize("available",[0,1,False,None,"yes"])
def test_account_proof(work,monkeypatch,available):
    monkeypatch.setattr(p.guard,"available",lambda:available)
    with pytest.raises(ValueError,match="account_unavailable"):
        p.preflight(None)
    assert not list(work.rglob("*.json"))


def test_8_preflights_max(work,monkeypatch):
    sent=[]
    with sdk(monkeypatch,[{}]*9,sent) as (model,_):
        for i in range(8):
            name,health=p.preflight(model)
            assert name==f"{i+1:03}.json" and not health["ready"]
            seal(work)
        with pytest.raises(ValueError,match="health_budget"):
            p.preflight(model)
    assert len(sent)==8


def test_unsealed_file_or_duplicate_success(work,monkeypatch):
    sent=[]
    with sdk(monkeypatch,valid_checks()*2,sent) as (model,_):
        p.preflight(model)
        with pytest.raises(ValueError,match="unsealed"):
            p.preflight(model)
        seal(work)
        with pytest.raises(ValueError,match="already_ready"):
            p.preflight(model)
    assert len(sent)==3


@pytest.mark.parametrize("content",["extra","rename","gap","changed","deleted"])
def test_registry(work,content):
    health=work/"health"
    health.mkdir()
    file=health/"001.json"
    file.write_bytes(b"{}")
    seal(work)
    p.registered()
    if content=="extra":
        (work/"pairs").mkdir()
    elif content=="rename":
        file.rename(health/"unknown.json")
    elif content=="gap":
        file.rename(health/"002.json")
        p.pins.PINNED.clear()
        seal(work)
    elif content=="changed":
        file.write_bytes(b"[]")
    else:
        file.unlink()
    with pytest.raises(ValueError):
        p.registered()


def execute(model,stage="pairs",post=lambda:True):
    from knowledge.evaluation.trial_cases import counterfactuals
    return p.batch(model,stage,list(counterfactuals()),lambda book,j:p.decision(model,book,j),{},post)


@pytest.mark.parametrize("first,stop",[(401,"auth"),(402,"quota"),(302,"redirect"),("missing","accounting")])
def test_hard_stop_and_one_shot(work,monkeypatch,first,stop):
    requests=[]
    with sdk(monkeypatch,valid_checks()+[first,votes()],requests) as (model,_):
        meta=execute(model)
        assert meta["stop"]==stop and not meta["complete"]
        assert meta["positions"]==meta["sent"]==1 and meta["expected"]==meta["limit"]==96
        assert len(requests)==4 and [r["max_completion_tokens"] for r in requests]==[128]*3+[1024]
        f=work/"pairs/rows.jsonl"
        row=json.loads(f.read_bytes())
        assert row["failed"] and not row["votes"] and row["observed"]=={}
        assert meta==json.loads((f.parent/"manifest.json").read_bytes())
        with pytest.raises(ValueError,match="occupied"):
            execute(model)
        assert len(requests)==4 and meta["sha256"]==p.prior.fingerprint(f)


@pytest.mark.parametrize("first",[401,402,{},429,dict(ready=1),"missing"])
def test_preflight_failure_no_positions(work,monkeypatch,first):
    sent=[]
    with sdk(monkeypatch,[first,*valid_checks()],sent) as (model,_):
        with pytest.raises(ValueError,match="preflight_failed"):
            execute(model)
    assert len(sent)==1 and not (work/"pairs").exists()


@pytest.mark.parametrize("usage",[None,{},dict(prompt_tokens=4)])
def test_unmetered_correct_answer_must_stop(work,monkeypatch,usage):
    sent=[]
    def handle(req):
        n=len(sent)
        sent.append(1)
        if n<3:
            return httpx.Response(200,content=packet(json.dumps(valid_checks()[n])))
        return httpx.Response(200,content=packet(json.dumps(votes()),usage=usage))
    with client(monkeypatch,handle) as (model,_):
        meta=execute(model)
    row=json.loads((work/"pairs/rows.jsonl").read_bytes())
    assert row["observed"]=={} and row["failed"] and not row["votes"]
    assert row["calls"]==1 and row["usd"] is None
    assert meta["stop"]=="accounting" and meta["positions"]==1 and len(sent)==4


@pytest.mark.parametrize("faults",[[429],[503,503],[{},{}]])
def test_cooldown_preserves_attempts(work,monkeypatch,faults):
    waits=[]
    monkeypatch.setattr(p,"sleep",waits.append)
    sent=[]
    with sdk(monkeypatch,valid_checks()+faults+[402],sent) as (model,client):
        monkeypatch.setattr(client._transport,"_clock",lambda:sum(waits))
        meta=execute(model)
    assert waits==[60] and len(sent)==4+len(faults)
    assert meta["stop"]=="recovery_failed"
    assert meta["positions"]==len(faults)
    assert meta["preflight"]==[dict(name="001.json",before=0),dict(name="002.json",before=len(faults))]
    assert len((work/"pairs/rows.jsonl").read_bytes().splitlines())==len(faults)


@pytest.mark.parametrize("tail,reason",[(True,None),(False,"corpus_changed")])
def test_complete_first_batch_and_marker(work,monkeypatch,tail,reason):
    sent=[]
    actions=valid_checks()+[votes(len(j["lines"])) for j in p.cases.counterfactuals()]
    with sdk(monkeypatch,actions,sent) as (model,_):
        meta=execute(model,post=lambda:tail)
    assert meta["stop"]==reason and meta["complete"] is tail
    assert meta["sent"]==meta["positions"]==96 and len(sent)==99
    rows=[json.loads(s) for s in (work/"pairs/rows.jsonl").read_bytes().splitlines()]
    assert all(not r["failed"] and r["calls"]==1 and len(r["events"])==1 for r in rows)
    assert [r["method"] for r in rows]==[j["method"] for j in p.cases.counterfactuals()]
    seal(work)
    p.registered()


@pytest.mark.parametrize("seconds",[0,10,29,45,59,60,61])
def test_resume_requires_both_clocks(work,monkeypatch,seconds):
    from datetime import datetime,timedelta
    requests=[]
    with sdk(monkeypatch,valid_checks(),requests) as (model,_):
        body=p.guard.health(model)
        book=p.TrialBook(model,5)
        book.suspend()
        book._paused_at=datetime.fromisoformat(body["checks"][0]["events"][0]["start"])-timedelta(seconds=seconds)
        if seconds<60:
            with pytest.raises(ValueError):
                book.resume(body)
            assert book.pause and not book.recoveries
        else:
            book.resume(body)
            assert not book.pause and book.recoveries==1


def test_premature_transport_probe_kept_local(work,monkeypatch):
    sent=[]
    monkeypatch.setattr(p,"sleep",lambda _:None)
    with sdk(monkeypatch,valid_checks()+[429,{}],sent) as (model,_):
        meta=execute(model)
    assert meta["stop"]=="recovery_failed" and len(sent)==4 and meta["positions"]==1
    health=json.loads((work/"health/002.json").read_bytes())
    assert health["checks"][0]["events"][0]["outcome"]=="circuit_open"


def test_reordered_or_changed_plan_rejected(work,monkeypatch):
    bad=list(p.cases.counterfactuals())
    bad[0],bad[1]=bad[1],bad[0]
    with pytest.raises(ValueError,match="invalid_plan"):
        p.batch(None,"pairs",bad,None,{},None)
    assert not list(work.rglob("*"))


def test_missing_meter_closes_remaining_reserve(work,monkeypatch):
    sent=[]
    with sdk(monkeypatch,["missing",votes()],sent) as (model,_):
        book=p.TrialBook(model,12)
        with book:
            book.begin(12)
            invocation=p.bounded_chat(model,14,lambda:None,output_tokens=1024)
            try:
                invocation.invoke("合成校验")
            except (ValueError,RuntimeError):
                pass
            assert book.halt=="accounting" and not book._admit()
            assert len(book.finish())==len(sent)==1
