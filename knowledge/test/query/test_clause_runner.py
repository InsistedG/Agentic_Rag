"""SC-543 / TEST-543 · 虚拟传输经过真实客户端，授权、预检和一次性派发。"""
import json
from types import SimpleNamespace

import httpx
import pytest
from knowledge.test import live_phase15_probe as p
from knowledge.test.query.test_live_transport import client, packet


@pytest.fixture
def work(monkeypatch,tmp_path,isolated):
    monkeypatch.setattr(p,"ROOT",tmp_path)
    monkeypatch.setattr(p.pins,"PINNED",{})
    monkeypatch.setattr(p.guard,"available",lambda:True)
    return tmp_path


def response(kind):
    if type(kind) is int:
        return httpx.Response(kind)
    if kind=="missing":
        return httpx.Response(200,content=packet(usage=None))
    return httpx.Response(200,content=packet(json.dumps(kind)))


def sdk(monkeypatch,actions,requests):
    def handle(req):
        requests.append(json.loads(req.content))
        return response(actions[len(requests)-1])
    return client(monkeypatch,handle)


def valid_checks():
    return [target for _,_,target in p.guard.CHECKS]


def votes(n=1):
    return dict(labels=[dict(id=i,effect="unclear") for i in range(11,11+n)])


def test_fifth_preflight_refused_before_send(work,monkeypatch):
    reqs=[]
    with sdk(monkeypatch,[{}]*5,reqs) as (model,_):
        for i in range(4):
            name,group=p.preflight(model)
            assert name==f"{i+1:03}.json" and not group["ready"]
            path=work/"health"/name
            assert json.loads(path.read_bytes())==group
            p.pins.PINNED["health/"+name]=p.prior.fingerprint(path)
        with pytest.raises(ValueError,match="health_budget"):
            p.preflight(model)
    assert len(reqs)==4


def test_unregistered_preflight_refused(work,monkeypatch):
    requests=[]
    with sdk(monkeypatch,[402]*2,requests) as (model,_):
        p.preflight(model)
        with pytest.raises(ValueError,match="unsealed"):
            p.preflight(model)
    assert len(requests)==1


def test_duplicate_success_is_not_a_new_start(work,monkeypatch):
    requests=[]
    with sdk(monkeypatch,2*valid_checks(),requests) as (model,_):
        name,group=p.preflight(model)
        assert group["ready"]
        p.pins.PINNED["health/"+name]=p.prior.fingerprint(work/"health"/name)
        with pytest.raises(ValueError,match="already_ready"):
            p.preflight(model)
    assert len(requests)==3


@pytest.mark.parametrize("available",[False,0,None,"unknown"])
def test_account_gate(work,monkeypatch,available):
    monkeypatch.setattr(p.guard,"available",lambda:available)
    with pytest.raises(ValueError,match="account_unavailable"):
        p.preflight(None)
    assert not list(work.rglob("*.json"))


def test_guard_lock(work):
    with p.lock():
        assert (work/".active").exists()
        with pytest.raises(FileExistsError),p.lock():
            pytest.fail("duplicate lock")
        assert (work/".active").is_file()
    assert not (work/".active").exists()


@pytest.mark.parametrize("name",["../escape",None,"facts","PAIRS","a/b","pairs/",""])
def test_no_other_stage(work,name):
    with pytest.raises(ValueError):
        p.destination(name)


@pytest.mark.parametrize("auth",[False,1,"yes",None])
def test_explicit_switch_only(work,auth):
    with pytest.raises(ValueError,match="authorization_required"):
        p.run(SimpleNamespace(run_paid_live=auth))
    assert list(work.iterdir())==[]


@pytest.mark.parametrize("first,expected",[
    (401,"auth"),(402,"quota"),(429,"rate_limit"),(302,"redirect"),("missing","accounting"),
])
def test_fatal_stop_and_exclusive_rows(work,monkeypatch,first,expected):
    requests=[]
    with sdk(monkeypatch,valid_checks()+[first,votes()],requests) as (model,_):
        meta=p.batch(model,{},lambda:True)
        assert meta["stop"]==expected and not meta["complete"]
        assert meta["positions"]==meta["sent"]==1
        assert meta["expected"]==meta["limit"]==144
        assert len(requests)==4
        assert all(r["max_completion_tokens"]==128 for r in requests[:3])
        assert requests[-1]["max_completion_tokens"]==1024
        file=work/"pairs"/"rows.jsonl"
        assert json.loads((work/"pairs"/"manifest.json").read_bytes())==meta
        assert p.prior.fingerprint(file)==meta["sha256"]
        row=json.loads(file.read_bytes())
        assert row["failed"] and row["ok"] is False and row["votes"]==[]
        assert len(row["events"])==1 and row["events"][0]["sent"]
        with pytest.raises(ValueError,match="occupied"):
            p.batch(model,{},lambda:True)
        assert len(requests)==4 and p.prior.fingerprint(file)==meta["sha256"]


@pytest.mark.parametrize("first",[402,429,{},dict(ready=1),"missing"])
def test_unhealthy_not_scored(work,monkeypatch,first):
    requests=[]
    with sdk(monkeypatch,[first,*valid_checks()],requests) as (model,_):
        with pytest.raises(ValueError,match="preflight_failed"):
            p.batch(model,{},lambda:True)
    assert len(requests)==1 and not (work/"pairs").exists()
    group=json.loads((work/"health"/"001.json").read_bytes())
    assert not group["ready"] and len(group["checks"])==1


@pytest.mark.parametrize("actions,positions",[
    ([{},{}],2),([votes(2),votes(2)],2),([503,503],2),([{},votes(),{},{}],4),([503,{},votes()],2),
])
def test_consecutive_transport_or_schema_stop(work,monkeypatch,actions,positions):
    requests=[]
    with sdk(monkeypatch,valid_checks()+actions,requests) as (model,_):
        meta=p.batch(model,{},lambda:True)
    assert meta["positions"]==meta["sent"]==positions
    assert meta["stop"]=="consecutive_failures"
    assert len(requests)==3+positions


def test_every_position_and_complete_manifest(work,monkeypatch):
    requests=[]
    jobs=list(p.cases.counterfactuals())
    actions=valid_checks()+[votes(len(j["lines"])) for j in jobs]
    with sdk(monkeypatch,actions,requests) as (model,_):
        meta=p.batch(model,{"key":"fixed"},lambda:True)
    assert meta["complete"] and meta["stop"] is None and meta["postcheck"]=="verified"
    assert meta["positions"]==meta["sent"]==144 and len(requests)==147
    assert meta["identity"]=={"key":"fixed"} and meta["preflight"]=="001.json"
    rows=[json.loads(line) for line in (work/"pairs/rows.jsonl").read_bytes().splitlines()]
    for job,row in zip(jobs,rows,strict=True):
        assert row["calls"]==1 and row["failed"] is False
        assert row["votes"]==["unclear"]*len(job["lines"])
        assert row["method"]==job["method"] and row["id"]==job["id"]
        assert row["input"]==20 and row["output"]==6 and row["hit"]==5
        assert not {"question","lines","answer","raw","prompt","response"}&row.keys()


def test_recheck_preserves_first_stop(work,monkeypatch):
    with sdk(monkeypatch,valid_checks()+[402],[]) as (model,_):
        meta=p.batch(model,{},lambda:False)
    assert meta["postcheck"]=="protocol_changed" and meta["stop"]=="quota"


@pytest.mark.parametrize("action",["modify","extra","hole","replace"])
def test_registered_tamper(work,action):
    folder=work/"health"
    folder.mkdir()
    file=folder/"001.json"
    file.write_bytes(b"{}")
    p.pins.PINNED["health/001.json"]=p.prior.fingerprint(file)
    if action=="modify":
        file.write_bytes(b"{} ")
    if action=="extra":
        (folder/"002.json").write_bytes(b"{}")
    if action=="hole":
        file.rename(folder/"003.json")
    if action=="replace":
        file.unlink()
        file.mkdir()
    with pytest.raises(ValueError):
        p.registered()


def test_circuit_stops_without_second_request(work,monkeypatch):
    requests=[]
    with sdk(monkeypatch,[402,402],requests) as (model,_):
        name,group=p.preflight(model)
        assert not group["ready"] and group["checks"][0]["events"][0]["outcome"]=="quota"
        p.pins.PINNED["health/"+name]=p.prior.fingerprint(work/"health"/name)
        _,again=p.preflight(model)
        assert not again["ready"] and again["checks"][0]["events"][0]["outcome"]=="circuit_open"
    assert len(requests)==1


@pytest.mark.parametrize("n",[0,1,143,145])
def test_wrong_plan_never_sent(work,monkeypatch,n):
    monkeypatch.setattr(p.cases,"counterfactuals",lambda: [{}]*n)
    with pytest.raises(ValueError,match="invalid_plan"):
        p.batch(None,{},lambda:True)
    assert list(work.iterdir())==[]


def test_absent_protocol_prevents_sdk_creation(work,monkeypatch):
    from knowledge.api import live_manual
    monkeypatch.setattr(live_manual,"deepseek",lambda:pytest.fail("SDK before sealing"))
    with pytest.raises(ValueError,match="invalid_protocol"):
        p.run(SimpleNamespace(run_paid_live=True))
    assert not list(work.iterdir())


@pytest.mark.parametrize("usage",[None,{},dict(prompt_tokens=4)])
def test_unbilled_valid_text_not_a_usable_result(work,monkeypatch,usage):
    requests=[]
    def handle(req):
        requests.append(1)
        if len(requests)<=3:
            return response(valid_checks()[len(requests)-1])
        return httpx.Response(200,content=packet(json.dumps(votes()),usage=usage))
    with client(monkeypatch,handle) as (model,_):
        meta=p.batch(model,{},lambda:True)
    assert meta["stop"]=="accounting" and meta["positions"]==1 and len(requests)==4
    row=json.loads((work/"pairs/rows.jsonl").read_bytes())
    assert row["observed"]=="invalid" and row["failed"] and row["votes"]==[]
    assert row["calls"]==1 and row["usd"] is None and row["input"] is None
