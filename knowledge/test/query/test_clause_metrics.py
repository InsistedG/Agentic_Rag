"""SC-544 / TEST-544 · 重建每个位置，禁止费用、技术错误和业务断言混记。"""
from copy import deepcopy
from datetime import datetime,timedelta,timezone
import json

import pytest

from knowledge.evaluation import clause_metrics as metrics
from knowledge.evaluation import clause_benchmark as cases
from knowledge.test import live_phase15_probe as probe
from knowledge.test.query.test_live_transport import BILL

START=datetime(2026,12,29,11,0,tzinfo=timezone.utc)
BINDING={"protocol":"simulation"}


def stamp(i):
    return (START+timedelta(seconds=i)).isoformat()


def event(i):
    return dict(sent=True,outcome="ok",ms=100.,head_ms=50.,status=200,start=stamp(i),usage=dict(BILL))


def check():
    return dict(model="deepseek-flash",ready=True,checks=[
        dict(name=name,correct=True,events=[event(i)]) for i,(name,_,_) in enumerate(probe.guard.CHECKS)])


@pytest.fixture(scope="module")
def simulated():
    rows=[]
    for n,job in enumerate(cases.counterfactuals()):
        row=cases.replay(job,["unclear"]*len(job["lines"]))
        i=n*2+4
        row.update(events=[event(i+.1)],start=stamp(i),end=stamp(i+.3),**probe.guard.metrics.billing([BILL]))
        rows.append(row)
    return rows


def test_position_summaries(simulated):
    summary=metrics._controls(simulated)
    assert summary is not None
    assert tuple(summary)==cases.METHODS
    for key in cases.METHODS:
        data=summary[key]
        assert data["positions"]==data["valid"]==data["cost"]["calls"]==48
        assert data["latency"]==dict(n=48,p50=100.,p95=100.)
        assert data["cost"]["input"]==960 and data["cost"]["output"]==288
        assert data["cost"]["hit"]==240 and data["cost"]["unknown"]==0
        assert sum(n["total"] for n in data["groups"].values())==48
        assert sum(n["correct"] for n in data["groups"].values())==data["correct"]
        assert sum(data["failures"].values())==48-data["correct"]
        assert len(data["passed"])==data["pairs"]<=24
    assert summary["scoped"]["correct"]==13 and summary["scoped"]["pairs"]==0
    assert summary["scoped"]["failures"]["false_reject"]==35


def test_pair_join_requires_both_variants(simulated):
    rows=deepcopy(simulated)
    for i,decision in [(0,"allow"),(5,"block")]:
        job=list(cases.counterfactuals())[i]
        rows[i].update(cases.replay(job,[decision]))
        if i==0:
            assert metrics._controls(rows)["scoped"]["passed"]==[]
    assert metrics._controls(rows)["scoped"]["passed"]==["K01"]


@pytest.mark.parametrize("target,actual,label",[
    ("refutes","supports","false_allow"),("conflict","supports","false_allow"),
    ("rejected","supports","false_allow"),("supports","refutes","false_block"),
    ("conflict","refutes","false_block"),("rejected","refutes","false_block"),
    ("conflict","rejected","false_reject"),("refutes","rejected","false_reject"),
    ("supports","rejected","false_reject"),("supports","conflict","false_conflict"),
    ("rejected","conflict","false_conflict"),("refutes","conflict","false_conflict"),
    ("conflict","conflict","correct"),("rejected","rejected","correct"),
    ("supports","supports","correct"),("refutes","refutes","correct"),
    ("rejected","invalid","technical"),("refutes","missing","missing"),
])
def test_error_categories(target,actual,label):
    assert metrics.outcome(target,actual)==label


def reference():
    row=dict(correct=44,pairs=20,blocked_permits=0,split_conflict=0,
             failures=dict(false_allow=0,false_block=2,false_reject=2),
             cost=dict(input=100,base_nano=400))
    return {k:deepcopy(row) for k in cases.METHODS}


def test_gate_inclusive_and_independent():
    summary=reference()
    summary["clause"]["cost"].update(input=125,base_nano=500)
    assert all(metrics.gates(summary).values())
    for f in ("input","base_nano"):
        summary["clause"]["cost"][f]+=1
        assert not metrics.gates(summary)[f]
        summary["clause"]["cost"][f]-=1


@pytest.mark.parametrize("method,field,value,flag",[
    ("clause","correct",43,"correct"),("clause","pairs",19,"pairs"),
    ("bound","correct",45,"correct"),("scoped","pairs",21,"pairs"),
    ("scoped","correct",45,"correct"),("bound","pairs",21,"pairs"),
    ("clause","split_conflict",1,"split_conflict"),("clause","blocked_permits",1,"blocked_permits"),
    ("clause","false_allow",1,"false_allow"),("clause","false_block",3,"false_block"),
    ("scoped","false_reject",1,"false_reject"),("bound","false_block",1,"false_block"),
    ("bound","false_reject",1,"false_reject"),("scoped","false_block",1,"false_block"),
])
def test_gate_worst_comparison(method,field,value,flag):
    summary=reference()
    row=summary[method]
    (row["failures"] if field.startswith("false") else row)[field]=value
    assert not metrics.gates(summary)[flag]


@pytest.fixture
def ledger(monkeypatch,tmp_path,isolated,simulated):
    monkeypatch.setattr(probe,"ROOT",tmp_path)
    monkeypatch.setattr(probe,"identity",lambda:BINDING.copy())
    monkeypatch.setattr(probe.pins,"PINNED",{})
    (tmp_path/"health").mkdir()
    (tmp_path/"pairs").mkdir()
    return dict(rows=deepcopy(simulated),health=[check()],
                meta=dict(stage="pairs",model="deepseek-flash",start=stamp(3),end=stamp(300),
                          identity=BINDING.copy(),positions=144,expected=144,stop=None,postcheck="verified",
                          complete=True,preflight="001.json",limit=144,sent=144))


def seal(ledger):
    root=probe.ROOT
    for i,report in enumerate(ledger["health"],1):
        probe.save(root/f"health/{i:03}.json",report)
    path=root/"pairs/rows.jsonl"
    with path.open("x",encoding="utf8",newline="\n") as log:
        for r in ledger["rows"]:
            log.write(json.dumps(r)+"\n")
    ledger["meta"].setdefault("sha256",probe.prior.fingerprint(path))
    probe.save(root/"pairs/manifest.json",ledger["meta"])
    for folder in ("health","pairs"):
        for f in (root/folder).iterdir():
            probe.pins.PINNED[folder+"/"+f.name]=probe.prior.fingerprint(f)


def test_complete_but_quality_failed(ledger):
    seal(ledger)
    data=metrics.load()
    assert data["scoreable"] and data["qualified"] is False and not data["production"]
    assert data["rows"]==ledger["rows"] and data["meta"]==ledger["meta"]
    assert data["cost"]["calls"]==147 and data["cost"]["known"]==147
    assert data["cost"]["timed_nano"]==147*(5*3+15*150+6*600)
    assert data["preflight"]["calls"]==3
    assert not data["gates"]["correct"]
    assert data["methods"]==metrics._controls(ledger["rows"])


@pytest.mark.parametrize("mutate",[
    lambda d:d["rows"].pop(),lambda d:d["rows"].reverse(),lambda d:d["rows"].insert(0,d["rows"][0]),
    lambda d:d["rows"][0].update(id="K02A"),lambda d:d["rows"][0].update(method="clause"),
    lambda d:d["rows"][0].update(failed=0),lambda d:d["rows"][0].update(ok=True),
    lambda d:d["rows"][0].update(ok=0),lambda d:d["rows"][0].update(observed="supports"),
    lambda d:d["rows"][0].update(votes=[]),lambda d:d["rows"][0].update(votes=["deny"]),
    lambda d:d["rows"][0].update(votes=["allow"]),lambda d:d["rows"][1]["audit"][0].update(rule="wrong"),
    lambda d:d["rows"][2]["audit"][0].update(slot=True),lambda d:d["rows"][2]["audit"][0].update(id=11.0),
    lambda d:d["rows"][2]["audit"][0].update(final="refutes"),lambda d:d["rows"][2].update(extra="payload"),
    lambda d:d["rows"][0].update(calls=True),lambda d:d["rows"][1].update(input=21),
    lambda d:d["rows"][2].update(usd=0),lambda d:d["rows"][2].update(hit=6),
    lambda d:d["rows"][0]["events"][0]["usage"].update(total_tokens=25),
    lambda d:d["rows"][0]["events"].append(event(4.2)),lambda d:d["rows"][0].update(end=stamp(2)),
    lambda d:d["rows"][0]["events"][0].update(start=stamp(5)),lambda d:d["rows"][0].update(start=stamp(2)),
    lambda d:d["rows"][1].update(start=stamp(4)),lambda d:d["rows"][0].update(start="2026-12-29T11:00:04"),
    lambda d:d["rows"][0]["events"][0].update(head_ms=1000),
    lambda d:d["meta"].update(positions=143),lambda d:d["meta"].update(model="other"),
    lambda d:d["meta"].update(sha256="0"*64),lambda d:d["meta"].update(complete=1),
    lambda d:d["meta"].update(identity={}),lambda d:d["meta"].update(limit=156),
    lambda d:d["meta"].update(sent=143),lambda d:d["meta"].update(stage="facts"),
    lambda d:d["meta"].update(preflight="002.json"),lambda d:d["meta"].update(stop="quota",complete=False),
    lambda d:d["meta"].update(start=stamp(0)),lambda d:d["meta"].update(end=stamp(10)),
    lambda d:d["meta"].update(extra=True),lambda d:d["meta"].update(postcheck="unverified"),
    lambda d:d["health"][0].update(ready=1),lambda d:d["health"][0].update(ready=False),
    lambda d:d["health"][0]["checks"].pop(),lambda d:d["health"][0]["checks"][0].update(correct=1),
    lambda d:d["health"][0]["checks"][0].update(name="unknown"),
    lambda d:d["health"][0]["checks"][1]["events"][0].update(start=stamp(-400)),
    lambda d:d["health"][0]["checks"][0]["events"][0].update(start=stamp(-400)),
    lambda d:d["health"].append(check()),
])
def test_invalid_records_even_if_reregistered(ledger,mutate):
    mutate(ledger)
    seal(ledger)
    with pytest.raises(ValueError):
        metrics.load()


@pytest.mark.parametrize("rel",["pairs/manifest.json","pairs/rows.jsonl","health/001.json"])
def test_wrong_bytes_after_registration(ledger,rel):
    seal(ledger)
    f=probe.ROOT/rel
    f.write_bytes(f.read_bytes()+b" ")
    with pytest.raises(ValueError):
        metrics.load()


def fail(row):
    row.update(failed=True,observed="invalid",votes=[],ok=False,audit=[])


def test_single_failure_does_not_award_overall_result(ledger):
    fail(ledger["rows"][1])
    seal(ledger)
    info=metrics.load()
    assert info["meta"]["complete"] and not info["scoreable"] and not info["production"]
    assert info["qualified"] is None and info["gates"] is None
    assert info["methods"]["bound"]["valid"]==47
    assert info["methods"]["bound"]["failures"]["technical"]==1


def test_cannot_dispatch_after_two_faults(ledger):
    fail(ledger["rows"][2])
    fail(ledger["rows"][3])
    seal(ledger)
    with pytest.raises(ValueError):
        metrics.load()


def test_protected_stop_keeps_charges_not_scores(ledger):
    del ledger["rows"][2:]
    row=ledger["rows"][1]
    fail(row)
    row["events"][0].update(status=402,outcome="quota",usage=None)
    row.update(probe.guard.metrics.billing([None]))
    ledger["meta"].update(positions=2,sent=2,stop="quota",complete=False)
    seal(ledger)
    info=metrics.load()
    assert info["qualified"] is None and info["gates"] is None
    assert info["cost"]["calls"]==5 and info["cost"]["unknown"]==1
    assert info["cost"]["total_usd"] is None
    assert info["methods"]["clause"]["positions"]==0
    assert info["methods"]["clause"]["failures"]["missing"]==48
    assert info["methods"]["bound"]["failures"]["technical"]==1


def test_history_of_failed_checks(ledger):
    bad=check()
    bad["ready"]=False
    bad["checks"]=bad["checks"][:1]
    bad["checks"][0].update(correct=False,events=[event(-30)])
    ledger["health"].insert(0,bad)
    ledger["meta"]["preflight"]="002.json"
    seal(ledger)
    result=metrics.load()
    assert result["preflight"]["calls"]==4 and result["scoreable"]


def test_health_only(records_tmp):
    root=records_tmp
    folder=root/"health"
    folder.mkdir()
    failed=check()
    failed.update(ready=False,checks=[dict(name="short",correct=False,events=[event(0)])])
    f=folder/"001.json"
    probe.save(f,failed)
    probe.pins.PINNED["health/001.json"]=probe.prior.fingerprint(f)
    data=metrics.load()
    assert data["meta"] is None and data["gates"] is None and data["qualified"] is None
    assert data["rows"]==[] and not data["production"] and data["cost"]["calls"]==1
    assert all(s["valid"]==0 for s in data["methods"].values())


@pytest.fixture
def records_tmp(tmp_path,isolated,monkeypatch):
    monkeypatch.setattr(probe,"ROOT",tmp_path)
    monkeypatch.setattr(probe,"identity",lambda:BINDING.copy())
    monkeypatch.setattr(probe.pins,"PINNED",{})
    return tmp_path


def test_integrated_runner_replay_on_first_stop(records_tmp,monkeypatch):
    from knowledge.test.query.test_clause_runner import sdk,valid_checks,votes
    monkeypatch.setattr(probe.guard,"available",lambda:True)
    with sdk(monkeypatch,valid_checks()+[votes(),votes(),429],[]) as (model,_):
        report=probe.batch(model,BINDING,lambda:True)
    for f in records_tmp.glob("*/*"):
        probe.pins.PINNED[f.relative_to(records_tmp).as_posix()]=probe.prior.fingerprint(f)
    result=metrics.load()
    assert not result["scoreable"] and result["meta"]==report and report["stop"]=="rate_limit"
    assert result["cost"]["calls"]==6 and result["cost"]["known"]==5
    assert result["methods"]["clause"]["failures"]["technical"]==1


def test_peak_and_base_prices_use_event_time(ledger):
    for c in ledger["health"][0]["checks"]:
        c["events"][0]["start"]=c["events"][0]["start"].replace("T11:","T06:")
    for row in ledger["rows"]:
        for key in ("start","end"):
            row[key]=row[key].replace("T11:","T06:")
        row["events"][0]["start"]=row["events"][0]["start"].replace("T11:","T06:")
    for key in ("start","end"):
        ledger["meta"][key]=ledger["meta"][key].replace("T11:","T06:")
    seal(ledger)
    info=metrics.load()
    assert info["cost"]["timed_nano"]==2*info["cost"]["base_nano"]>0


def test_cannot_retain_success_after_deadline(ledger):
    ledger["rows"][0]["events"][0].update(ms=14001)
    seal(ledger)
    with pytest.raises(ValueError):
        metrics.load()
