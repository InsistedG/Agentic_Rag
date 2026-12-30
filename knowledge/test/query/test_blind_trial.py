"""SC-605 / TEST-605 · 合成首批逐项重放、冻结依赖、隔离状态和资源退出。"""
from copy import deepcopy
from datetime import datetime,timedelta
from hashlib import sha256
import json
from types import SimpleNamespace
import pytest

from knowledge.evaluation import blind_cases as cases,blind_run as run
from knowledge.test import live_phase23_probe as probe
from knowledge.test.query.test_blind_run import green
from knowledge.test.query.test_blind_metrics import ideal


def shift(row,amount):
    for k in ("start","end"):
        row[k]=(datetime.fromisoformat(row[k])+timedelta(seconds=amount)).isoformat()
    for e in row["events"]:
        e["start"]=(datetime.fromisoformat(e["start"])+timedelta(seconds=amount)).isoformat()


@pytest.fixture(scope="module")
def sealed(ideal):
    rows=deepcopy(ideal)
    checks=[]
    for i,r in enumerate(rows):
        shift(r,(i//60+1)*8)
        if i%60==0:
            g=green()
            for j,c in enumerate(g["checks"]):
                c["events"][0]["start"]=(datetime.fromisoformat(r["start"])-timedelta(seconds=3-j)).isoformat()
            checks.append(dict(index=i//60+1,before=i,batch=i//60+1,recovery=False,report=g))
    starts=[dict(**job,start=row["start"]) for job,row in zip(cases.schedule(),rows,strict=True)]
    usage=run.meter.expenses(e for r in rows for e in r["events"])
    warm=run.meter.expenses(e for g in checks for c in g["report"]["checks"] for e in c["events"])
    start=checks[0]["report"]["checks"][0]["events"][0]["start"]
    meta=dict(stop="complete",positions=600,checks=10,calls=1650,upper_nano=usage["timed_nano"]+warm["timed_nano"],
              start=start,end=rows[-1]["end"])
    isolation=dict(original=True,post=True,index=True,removed=True,memory=True,closed=True,
                   runtime=dict(state="ready",generation=1,failures=0,rebuilds=0))
    return rows,starts,checks,meta,isolation


def test_whole_600_validates_without_network(sealed):
    """TEST-605 / SC-605 · 完整 600 位置全部复算，预检与业务费用分开再核对。"""
    result=probe.audit(*sealed)
    assert result["verified"] and result["complete"] and result["selected"]=="A"
    assert result["health"]["calls"]==30 and result["all"]["calls"]==1650 and result["all"]["known"]==1650
    assert result["production"] is False


@pytest.mark.parametrize("change",["digest","event","health","stale","later","early","recovery","unknown","drop",
                                   "start","id","batch","attempt","checks","billed","cost","window","overlap","before",
                                   "wrong","duplicate","complete","original","closed","runtime","memory","removed","post","index"])
def test_corrupt_evidence_cannot_pass(sealed,change):
    rows,started,health,meta,iso=deepcopy(sealed)
    if change=="digest":rows[1]["proof"][0]["digest"]="bad"
    if change=="event":rows[0]["events"][0]["usage"]["total_tokens"]=2
    if change=="health":health[1]["report"]["ready"]=False
    if change=="stale":health[2]["report"]["checks"][0]["events"][0]["start"]=meta["start"]
    if change=="later":health[0]["report"]["checks"][1]["events"][0]["start"]=meta["end"]
    if change=="early":health[0]["report"]["checks"][0]["events"][0]["start"]="2000-01-01T00:00:00+00:00"
    if change=="recovery":health[2]["recovery"]=True
    if change=="unknown":health[1]["private"]="bad"
    if change=="drop":health.pop(2)
    if change=="start":started[1]["start"]=meta["end"]
    if change=="id":started[0]["id"]="P001"
    if change=="batch":health[3]["batch"]=1
    if change=="attempt":started.pop()
    if change=="checks":meta["checks"]=1
    if change=="billed":meta["calls"]=False
    if change=="cost":meta["upper_nano"]=0
    if change=="window":meta["end"]=meta["start"]
    if change=="overlap":rows[2]["end"]=meta["end"]
    if change=="before":health[4]["before"]+=1
    if change=="wrong":meta["server"]="live"
    if change=="duplicate":health[1]=health[0]
    if change=="complete":rows.pop()
    if change=="runtime":iso["runtime"]["generation"]=2
    if change in iso and change!="runtime":iso[change]=False
    if change in iso:
        result=probe.audit(rows,started,health,meta,iso)
        assert not result["verified"] and result["selected"]=="A"
    else:
        with pytest.raises(ValueError):probe.audit(rows,started,health,meta,iso)


@pytest.mark.parametrize("n",[0,1,5,59,60,61,120,545,599])
def test_truncation_keeps_missing_positions(sealed,n):
    rows,started,health,meta,iso=deepcopy(sealed)
    checkpoints=[c for c in health if c["before"]<n]
    charge=run.meter.expenses([e for r in rows[:n] for e in r["events"]]+[
        e for c in checkpoints for x in c["report"]["checks"] for e in x["events"]])
    meta.update(stop="environment",positions=n,checks=len(checkpoints),calls=charge["calls"],
                upper_nano=charge["timed_nano"])
    summary=probe.audit(rows[:n],started[:n],checkpoints,meta,iso)
    assert not summary["complete"] and not summary["verified"] and summary["selected"]=="A"
    assert sum(a["unexecuted"] for a in summary["arms"].values())==600-n


@pytest.fixture
def local(tmp_path,monkeypatch):
    root=tmp_path.resolve()/"phase23"
    monkeypatch.setattr(probe,"ROOT",root)
    monkeypatch.setattr(probe,"FILES",("evaluation/blind_cases.py","evaluation/blind_score.py"))
    probe.freeze()
    return root


def save(folder,sealed):
    rows,starts,checks,meta,iso=sealed
    with probe.reserve() as dest:
        assert dest==folder/"run-1"
        for key,batch in zip(run.FILES,(rows,starts,checks),strict=True):
            with (dest/key).open("xb") as output:
                for row in batch:output.write(probe._json(row))
        probe.close(dest,meta,iso)
        return probe.seal()


def test_protocol_and_exclusion(local,sealed):
    assert probe.protocol()["questions"]==cases.QUESTIONS
    assert len(probe.protocol()["jobs"])==600
    assert probe.protocol()["cost_limit"]==3_000_000_000
    with pytest.raises(FileExistsError):probe.freeze()
    stamp=save(local,sealed)
    assert probe.replay(stamp)["verified"]
    with pytest.raises(ValueError):
        with probe.reserve():pytest.fail("overwritten trial")
    assert not (local/".active").exists()


@pytest.mark.parametrize("name",["health.jsonl","rows.jsonl","started.jsonl","manifest.json","protocol.json",
                                 "foreign","stamp","digest","duplicate","link","config"])
def test_never_replay_mutated_batch(local,sealed,name,monkeypatch):
    stamp=save(local,sealed)
    folder=local/"run-1"
    if name=="stamp":stamp="f"*64
    elif name=="foreign":(folder/"extra").write_bytes(b"unknown")
    elif name=="config":monkeypatch.setattr(probe,"FILES",probe.FILES[:1])
    elif name=="link":(local/"alias").hardlink_to(folder/"rows.jsonl")
    elif name=="digest":
        file=folder/"manifest.json"
        data=json.loads(file.read_bytes())
        data["protocol"]="bad"
        file.write_bytes(probe._json(data))
        stamp=probe.seal()
    elif name=="duplicate":
        file=folder/"rows.jsonl"
        file.write_bytes(file.read_bytes().replace(b'{"arm":',b'{"arm":"A","arm":',1))
        stamp=probe.seal()
    else:
        f=local/name if name=="protocol.json" else folder/name
        f.write_bytes(f.read_bytes()+b" ")
    with pytest.raises((ValueError,FileNotFoundError)):probe.replay(stamp)


@pytest.mark.parametrize("flag",[None,False,True,"yes",1])
def test_launch_requires_explicit_real_authority(local,flag,monkeypatch):
    monkeypatch.delenv("DEEPSEEK_API_KEY",raising=False)
    with pytest.raises(ValueError):probe.live(None,None,paid=flag,temporary_vm=True)
    monkeypatch.setenv("DEEPSEEK_API_KEY","test")
    with pytest.raises(ValueError):probe.live(None,None,paid=flag,temporary_vm=False)
    assert not (local/"run-1").exists()
