"""SC-558 / TEST-558 · 独立核对票据、时序、分母、逐句证据与质量界限。"""
from copy import deepcopy
from hashlib import sha256
import json

import pytest

from knowledge.evaluation import trial_cases as cases, trial_metrics as metrics
from knowledge.test import live_phase17_probe as probe
from knowledge.test.query.test_inference_metrics import ledger


def fact(c,m,n,pass_case=True):
    target=c["expected"]
    fail=not pass_case
    proof=[dict(slot=i,cid=k,digest=sha256(c["phrases"][i].encode()).hexdigest(),start=0,
                end=len(c["phrases"][i]),target=True,polarity=c["directions"][i]) for i,k in enumerate(c["gold"])]
    links=[dict(id=11+i*10,cid=p["cid"],digest=p["digest"],accepted=not fail,start=p["start"],end=p["end"])
           for i,p in enumerate(proof)]
    tags=[dict(slot=i+1,id=link["id"],intent="action",rule="semantic",model="allow" if p["polarity"]=="supports" else "block",
               before=p["polarity"],final=p["polarity"],check="unchanged")
          for i,(link,p) in enumerate(zip(links,proof))] if m=="field" else []
    trace=[] if target=="clarify" else [
        dict(iteration=0,slot=i+1,**{k:[int(bool(proof)),bool(proof)] for k in
            ("ranked","owned","visible","selected","approved","published")}) for i in range(len(c["items"]))]
    if fail:
        for t in trace:
            t["approved"]=t["published"]=[0,False]
        for a in tags:
            a.update(model="unclear",before="unknown",final="unknown")
        proof=[]
    calls=(4 if m=="agent" else 3) if trace else 0
    return dict(id=c["id"],method=m,repeat=n,path="agentic" if trace else "clarify",ok=pass_case,failed=False,
                action="verification_rejected" if fail else "no_progress" if target=="unknown" else target,
                proof=proof,trace=trace,sources=[p["cid"] for p in proof],audit=tags,links=links,link_errors=0,
                required=len(c["gold"]),gold_hits=len(proof),source_errors=0,tool_error=False,unsupported=False,
                absent=list(range(len(c["items"]))) if fail or target=="unknown" else [],rounds=0,retrieved=len(links),
                checked=len(links),tools=["embedding"] if trace else [],reserved=calls,reported=calls,limit_ok=True,
                first_ms=1.,ms=1250.,start="2026-12-29T07:59:59+00:00",end="2026-12-29T08:00:01+00:00",
                **ledger(calls))


@pytest.fixture(scope="module")
def group():
    return cases.load_cases()


@pytest.fixture(scope="module")
def good(group):
    return [fact(c,m,n,m!="agent" or c["id"]!="U01") for c,m,n in cases.schedule(group)]


def test_before_any_dispatch():
    out=metrics.evaluate([],[])
    assert not out["comparable"] and out["missing"]==120 and out["pair_missing"]==96
    assert not out["release"] and not out["recommend"]
    assert out["quality"] is None and out["controls"] is None


def test_passing_fact_rows_and_missing_controls(good):
    out=metrics.evaluate(good,[])
    assert out["quality"]["agent"]["correct"]==38 and out["quality"]["field"]["correct"]==40
    assert out["quality"]["field"]["cost"]["unknown"]==0
    assert out["quality"]["field"]["rounds"][0]["by_kind"]["unknown"]==4
    assert out["quality"]["field"]["rounds"][0]["dual"]==4
    assert out["quality"]["field"]["consistent"]==20
    assert out["blockers"]==["controls"] and not out["release"]
    assert len(out["changes"])==2 and all(d["gain"] for d in out["changes"])


@pytest.mark.parametrize("mutation",[
    lambda r:r.update(ok=False),lambda r:r.update(unsupported=True),lambda r:r.update(gold_hits=True),
    lambda r:r.update(calls=13),lambda r:r.update(repeat=True),lambda r:r.update(limit_ok=False),
    lambda r:r.update(checked=-1),lambda r:r.update(absent=[0]),lambda r:r.update(user="noise"),
    lambda r:r.update(reported=2),lambda r:r.update(links=[]),lambda r:r.update(link_errors=1),
    lambda r:r.update(link_errors=False),lambda r:r.update(audit=[]),lambda r:r.update(source_errors=1),
    lambda r:r.update(rounds=True),lambda r:r.update(path="other"),lambda r:r.update(ms=-1),
    lambda r:r.update(first_ms=1300.),lambda r:r["audit"][0].update(model="content"),
    lambda r:r["audit"][0].update(id=21),lambda r:r["audit"][0].update(rule="private"),
    lambda r:r["audit"][0].update(intent="manual"),lambda r:r["audit"][0].update(extra="raw"),
    lambda r:r["audit"][0].update(check="unregistered"),lambda r:r["audit"][0].update(final="supports"),
    lambda r:r["audit"][0].update(before="supports"),lambda r:r["audit"][0].update(slot=True),
    lambda r:r["links"][0].update(id=12),lambda r:r["links"][0].update(digest="a"*64),
    lambda r:r["links"][0].update(accepted=1),lambda r:r["links"][0].update(cid="9"*18),
    lambda r:r["links"][0].update(accepted=False),lambda r:r["links"][0].update(extra=None),
    lambda r:r["links"].append(dict(r["links"][0])),
    lambda r:r["proof"][0].update(polarity="supports"),lambda r:r["proof"][0].update(end=0),
    lambda r:r["proof"][0].update(target=False),lambda r:r["trace"][0].update(selected=[0,False]),
    lambda r:r["trace"][0].update(approved=[0,False]),lambda r:r["trace"][0].update(slot=2),
    lambda r:r["events"][0].update(ms=14001),lambda r:r["events"][0].update(usage=None),
    lambda r:r["events"][0].update(status=503),lambda r:r["events"][0].update(sent=False),
])
def test_per_position_corruption(group,mutation):
    r=fact(group[0],"field",1)
    assert metrics.valid_fact(r,group[0])
    mutation(r)
    assert not metrics.valid_fact(r,group[0])


@pytest.mark.parametrize("broken",["missing","duplicate","method","order","round","position"])
def test_partial_or_substituted_business_cannot_pass(good,broken):
    rows=deepcopy(good)
    if broken=="missing":rows.pop()
    if broken=="duplicate":rows.append(rows[-1])
    if broken=="method":rows[2]["method"]="bound"
    if broken=="order":rows[2],rows[5]=rows[5],rows[2]
    if broken=="round":rows[2]["repeat"]=2
    if broken=="position":rows[2]["ok"]=False
    out=metrics.evaluate(rows,[])
    assert out["quality"] is None and not out["recommend"] and not out["comparable"]


@pytest.mark.parametrize("field,num,expected",[
    ("p95",1375,True),("p95",1375.01,False),("calls",108,True),("calls",109,False),
    ("input",2376,True),("input",2377,False),("base_nano",696762,True),("base_nano",696763,False)
])
def test_cost_and_latency_edges(good,group,field,num,expected):
    quality=metrics.compare(good,group)[0]
    if field=="p95":
        quality["field"]["terminal"]["p95"]=num
    else:
        quality["field"]["cost"][field]=num
    assert metrics.fact_gates(quality,[])[field] is expected


def test_stable_pair_and_no_lost_baseline(good,group):
    rows=deepcopy(good)
    i=next(i for i,r in enumerate(rows) if r["id"]=="U07" and r["method"]=="field")
    rows[i]=fact(group[6],"field",1,False)
    out=metrics.evaluate(rows,[])
    current=out["quality"]["field"]
    assert current["correct"]==39 and current["consistent"]==19
    assert current["rounds"][0]["dual"]==3
    assert {"regression","coverage","accuracy"}<=set(out["blockers"])
    assert sum(not d["gain"] for d in out["changes"])==2


@pytest.fixture(scope="module")
def pairs():
    values=[]
    for j in cases.counterfactuals():
        row=probe.reviews.replay(j,["unclear"]*len(j["lines"]))
        values.append(dict(row,start="2026-12-29T07:59:59+00:00",end="2026-12-29T08:00:01+00:00",**ledger(1)))
    return values


def test_complete_single_voting_round(good,pairs):
    out=metrics.evaluate(good,pairs)
    assert out["comparable"] and not out["release"]
    control=out["controls"]
    assert set(control["arms"])=={"scoped","field","clause"}
    assert control["cost"]["calls"]==96 and control["cost"]["known"]==96
    assert all(sum(a["counts"].values())==48 for a in control["arms"].values())
    assert control["arms"]["field"]["pairs"]<20 and "controls" in out["blockers"]
    assert control["arms"]["field"]["correct"]==sum(
        r["observed"]["field"]==t["expected"]
        for r,t in zip((r for r in pairs if r["method"]=="shared"),
                       (t for c in cases.controls() for t in c["tests"]),strict=True))


@pytest.mark.parametrize("key,value",[
    ("correct",43),("pairs",19),("false_allow",1),("false_block",1),("split",1)
])
def test_control_floor_and_comparators(key,value):
    arms={m:dict(correct=44,pairs=20,counts=dict(false_allow=0,false_block=0),split=0)
          for m in ("field","scoped","clause")}
    assert all(metrics.control_gates(arms,[]).values())
    assert not all(metrics.control_gates(arms,[dict(gain=False,baseline="clause")]).values())
    assert all(metrics.control_gates(arms,[dict(gain=False,baseline="scoped")]).values())
    arms["scoped"]["pairs"]=21
    assert not all(metrics.control_gates(arms,[]).values())
    arms["scoped"]["pairs"]=20
    if key in ("false_allow","false_block"):
        arms["field"]["counts"][key]=value
    else:
        arms["field"][key]=value
    assert not all(metrics.control_gates(arms,[]).values())


@pytest.mark.parametrize("mutation",[
    lambda p:p.reverse(),lambda p:p.pop(),lambda p:p.append(p[-1]),lambda p:p[0].update(id="N02B"),
    lambda p:p[0].update(method="field"),lambda p:p[0].update(request="b"*64),
    lambda p:p[0].update(failed=0),lambda p:p[0].update(calls=True),
    lambda p:p[1]["observed"].update(field="supports"),lambda p:p[1]["observed"].pop("clause"),
    lambda p:p[1]["audit"]["field"][0].update(slot=True),lambda p:p[1].update(votes=["allow"]),
    lambda p:p[0].update(unknown="extra"),lambda p:p[0].update(start=p[0]["end"]),
    lambda p:p[0]["events"][0].update(ms=14000.1),lambda p:p[0]["events"][0].update(usage=None),
    lambda p:p[0]["events"].append(p[0]["events"][0]),
])
def test_real_request_not_counted_twice_or_with_new_labels(pairs,mutation):
    data=deepcopy(pairs)
    mutation(data)
    assert metrics.evaluate([],data)["controls"] is None


@pytest.fixture
def work(monkeypatch,tmp_path,isolated):
    from knowledge.test.query.test_clause_runner import sdk,valid_checks,votes
    from knowledge.test.query.test_trial_runner import execute,seal
    monkeypatch.setattr(probe,"ROOT",tmp_path)
    monkeypatch.setattr(probe.pins,"PINNED",{})
    monkeypatch.setattr(probe.pins,"EVIDENCE",None)
    monkeypatch.setattr(probe,"identity",lambda:{})
    monkeypatch.setattr(probe.guard,"available",lambda:True)
    sent=[]
    with sdk(monkeypatch,valid_checks()+[votes(len(j["lines"])) for j in cases.counterfactuals()],sent) as (model,_):
        execute(model)
    seal(tmp_path)
    return tmp_path


def test_first_batch_does_not_claim_qa(work):
    data=metrics.load()
    assert data["control_ready"] and not data["summary"]["comparable"]
    assert data["summary"]["controls"] and data["summary"]["quality"] is None
    assert data["costs"]["total"]["calls"]==99 and data["costs"]["facts"]["calls"]==0
    assert data["stopped"]=={"facts":"not_started"}
    assert not data["summary"]["release"] and not data["summary"]["recommend"]


def test_invalid_even_with_updated_hashes(work):
    from knowledge.test.query.test_trial_runner import seal
    m=work/"pairs/manifest.json"
    f=work/"pairs/rows.jsonl"
    check=work/"health/001.json"
    originals=[x.read_bytes() for x in (m,f,check)]
    for target,change in [
        (m,lambda x:x.update(sent=95)),(m,lambda x:x.update(positions=True)),
        (m,lambda x:x.update(complete=False)),(m,lambda x:x.update(end=x["start"])),
        (m,lambda x:x.update(identity=dict(fake="x"))),(m,lambda x:x.update(preflight=[])),
        (m,lambda x:x.update(preflight=[dict(name="001.json",before=True)])),
        (m,lambda x:x.update(postcheck="corpus_changed")),(m,lambda x:x.update(stage="facts")),
        (check,lambda x:x.update(ready=False)),(check,lambda x:x["checks"].reverse()),
        (check,lambda x:x["checks"][0].update(correct=False)),
        (check,lambda x:x["checks"][0]["events"][0].update(ms=16000)),
        (f,lambda x:x[0].update(failed=True)),(f,lambda x:x[1]["audit"]["field"][0].update(rule="extra")),
        (f,lambda x:x[0].update(method="shared")),(f,lambda x:x[0].update(end=x[-1]["end"])),
        (f,lambda x:x[0].update(usd=0)),(f,lambda x:x[0]["events"][0].update(usage={})),
        (f,lambda x:x[0].update(start=x[0]["end"])),(f,lambda x:x.reverse()),
    ]:
        if target==f:
            rows=[json.loads(l) for l in f.read_bytes().splitlines()]
            change(rows)
            f.write_bytes(b"".join(json.dumps(x).encode()+b"\n" for x in rows))
            m.write_bytes(json.dumps(dict(json.loads(m.read_bytes()),sha256=probe.prior.fingerprint(f))).encode())
        else:
            data=json.loads(target.read_bytes())
            change(data)
            target.write_bytes(json.dumps(data).encode())
        seal(work)
        with pytest.raises(ValueError):
            metrics.load()
        for path,raw in zip((m,f,check),originals):
            path.write_bytes(raw)
        seal(work)
    assert metrics.load()["control_ready"]
