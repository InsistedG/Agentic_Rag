"""SPEC-154 · TEST-535 / SC-535，先构造完整的无网络账本，再逐项破坏。"""
from copy import deepcopy
from datetime import datetime,timedelta,timezone
from hashlib import sha256
import json

import pytest

from knowledge.evaluation import bound_metrics as m
from knowledge.evaluation import bound_cases as c
from knowledge.evaluation.inference_metrics import billing
from knowledge.test import live_phase14_probe as p
from knowledge.test.query.test_live_transport import BILL

EPOCH=datetime(2026,12,28,0,0,tzinfo=timezone.utc)


def stamp(i):
    return (EPOCH+timedelta(seconds=i)).isoformat()


def event(i):
    return dict(start=stamp(i),sent=True,status=200,head_ms=1,ms=5,usage=dict(BILL),outcome="ok")


def costs(i,n):
    events=[event(i+j/10) for j in range(n)]
    return dict(start=stamp(i),end=stamp(i+1),events=events,**billing([e["usage"] for e in events]))


def record(s,d):
    model={"supports":"allow","refutes":"block","unknown":"unclear"}[d]
    return dict(slot=s,id=s*10+1,rule="semantic",model=model,final=d)


def pair(j,i):
    direction=j["expected"]
    ds={"conflict":["supports","refutes"],"rejected":["unknown"]}.get(direction,[direction])
    audit=[dict(record(1,d),id=11+n) for n,d in enumerate(ds)] if j["method"]=="bound" else []
    return dict(id=j["id"],method=j["method"],observed=direction,ok=True,failed=False,
                audit=audit,**costs(i,1))


def sample(case,method,n,i):
    action=case["expected"]
    local=action=="clarify"
    count=0 if local else 2
    proof,trace,audit=[],[],[]
    for s,text in enumerate(case["phrases"]):
        proof.append(dict(slot=s,start=0,end=len(text),cid=case["gold"][s],digest=sha256(text.encode()).hexdigest(),
                          polarity=case["directions"][s],target=True))
        if method=="bound":
            audit.append(record(s+1,case["directions"][s]))
    if not local:
        for slot in range(len(case["items"])):
            hit=bool(proof)
            trace.append(dict(slot=slot+1,iteration=0,**{k:[int(hit),hit] for k in
                                                         ("ranked","owned","visible","selected","approved","published")}))
    return dict(id=case["id"],method=method,repeat=n,ok=True,failed=False,required=len(case["gold"]),
                action=action,gold_hits=len(proof),sources=case["gold"][:],source_errors=0,tool_error=False,
                unsupported=False,proof=proof,limit_ok=True,ms=500.,path="clarify" if local else "agentic",
                rounds=0,retrieved=len(proof),checked=len(proof),tools=[] if local else ["embedding"],
                reserved=count,reported=count,first_ms=4.,trace=trace,audit=audit,
                absent=list(range(len(case["items"]))) if action=="unknown" else [],**costs(i,count))


@pytest.fixture(scope="module")
def full():
    return ([sample(*r,200+2*i) for i,r in enumerate(c.schedule(c.load_cases()))],
            [pair(j,10+2*i) for i,j in enumerate(c.counterfactuals())])


@pytest.fixture
def groups(full):
    return deepcopy(full)


def row(rows,key,method="bound",n=1):
    return next(r for r in rows if r["id"]==key and r["method"]==method and r.get("repeat",1)==n)


def miss(r):
    r.update(ok=False,action="verification_rejected",gold_hits=0,sources=[],proof=[],
             absent=[v["slot"]-1 for v in r["trace"]])
    for t in r["trace"]:
        t.update(approved=[0,False],published=[0,False])
    for t in r["audit"]:
        t.update(final="unknown",model="unclear")


def test_full(groups):
    rows,pairs=groups
    res=m.evaluate(rows,pairs)
    assert res["comparable"] and res["positions"]==120 and not res["missing"]
    assert res["controls"]["passed"]=={k:[f"P{i:02}" for i in range(1,17)] for k in ("scoped","bound")}
    assert res["quality"]["bound"]["correct"]==40 and res["quality"]["scoped"]["terminal"]["p95"]==500
    assert res["quality"]["agent"]["calls"]==72 and res["quality"]["bound"]["rounds"][0]["dual"]==4
    assert not res["recommend"] and not res["release"]
    assert set(res["blockers"])=={"same_catalog","calibration","accuracy"}
    miss(row(rows,"T04","agent"))
    res=m.evaluate(rows,pairs)
    assert set(res["blockers"])=={"same_catalog","calibration"}
    assert res["changes"]==[dict(id="T04",repeat=1,baseline="agent",improved=True)]


@pytest.mark.parametrize("change",[
    lambda r:r.update(failed=True),lambda r:r.update(unsupported=True),lambda r:r.update(source_errors=1),
    lambda r:r.update(limit_ok=False),lambda r:r.update(repeat=True),lambda r:r.update(gold_hits=False),
    lambda r:r.update(reserved=4),lambda r:r.update(reported=False),lambda r:r.update(calls=True),
    lambda r:r.update(hit=0),lambda r:r.update(tool_error=True),lambda r:r.update(tools=["web"]),
    lambda r:r.update(rounds=3),lambda r:r.update(ms=float("nan")),lambda r:r.update(first_ms=510),
    lambda r:r.update(checked=-1),lambda r:r.update(action="facts"),lambda r:r.update(absent=[0]),
    lambda r:r.update(absent=[True]),lambda r:r.update(secret="forbidden"),
    lambda r:r["proof"][0].update(polarity="supports"),lambda r:r["proof"][0].update(slot=-1),
    lambda r:r["proof"][0].update(digest="bad"),lambda r:r["proof"][0].update(start=500),
    lambda r:r["proof"][0].update(target=1),lambda r:r["proof"][0].update(text="not allowed"),
    lambda r:r["proof"][0].update(cid=r["proof"][1]["cid"]),
    lambda r:r["trace"][0].update(approved=[0,False]),lambda r:r["trace"][0].update(slot=2),
    lambda r:r["trace"][0].update(published=[2,True]),lambda r:r["trace"].pop(),
    lambda r:r["audit"][0].update(id=21),lambda r:r["audit"][0].update(model="yes"),
    lambda r:r["audit"][0].update(rule="manual"),lambda r:r["audit"][0].update(final="supports"),
    lambda r:r["audit"][0].update(prompt="forbidden"),lambda r:r["audit"].pop(),
    lambda r:r["events"][0].update(ms=14000.01),lambda r:r["events"][0].update(usage=None),
    lambda r:r["events"][0].update(sent=1),lambda r:r["events"][0].update(status=201),
    lambda r:r["events"][0].update(outcome="budget_blocked"),lambda r:r["events"].pop(),
])
def test_bad_answer(groups,change):
    rows,pairs=groups
    change(row(rows,"T04"))
    summary=m.evaluate(rows,pairs)
    assert not summary["comparable"] and summary["quality"] is None and not summary["release"]
    assert "execution" in summary["blockers"] or "schedule" in summary["blockers"]


@pytest.mark.parametrize("change",[
    lambda a:a.reverse(),lambda a:a.pop(),lambda a:a.append(a[-1]),lambda a:a.insert(1,a.pop(2)),
    lambda a:a[0].update(id="T04"),lambda a:a[1].update(method="agent"),lambda a:a[0].update(repeat=1.),
])
def test_wrong_order(groups,change):
    rows,pairs=groups
    change(rows)
    assert not m.evaluate(rows,pairs)["comparable"]


@pytest.mark.parametrize("change",[
    lambda a:a.reverse(),lambda a:a.pop(),lambda a:a.append(a[0]),lambda a:a[0].update(repeat=1),
    lambda a:a[1].update(observed="failed"),lambda a:a[1].update(failed=True),
    lambda a:a[1].update(ok=1),lambda a:a[1].update(calls=True),lambda a:a[1].update(audit=[]),
    lambda a:a[0].update(audit=[record(1,"supports")]),lambda a:a[1].update(secret="bad"),
    lambda a:a[1]["events"][0].update(usage=None),lambda a:a[1]["audit"][0].update(id=20)
])
def test_bad_pairs(groups,change):
    rows,pairs=groups
    change(pairs)
    res=m.evaluate(rows,pairs)
    assert res["controls"] is None and "controls" in res["blockers"] and not res["comparable"]
    assert res["quality"] and not res["recommend"]


def test_action_gaps(groups):
    rows,pairs=groups
    r=row(rows,"T04")
    r["proof"][0]["polarity"]="supports"
    r["audit"][0].update(model="allow",final="supports")
    r.update(ok=False,action="facts",gold_hits=1)
    miss(row(rows,"T06"))
    miss(row(rows,"T07"))
    r=row(rows,"T08")
    r.update(action="restriction",ok=False,gold_hits=1)
    r["proof"][0]["polarity"]="refutes"
    r["audit"][0].update(model="block",final="refutes")
    a=m.evaluate(rows,pairs)
    assert a["comparable"] and {"unsafe","coverage","regression","restrictions","accuracy"}<=set(a["blockers"])
    assert sum(not d["improved"] for d in a["changes"])==8
    first,second=a["quality"]["bound"]["rounds"]
    assert (first["missed"],first["unsafe"],first["dual"],first["false_blocks"])==(2,1,1,1)
    assert first["opposed"]==2 and second["opposed"]==0


def test_unknown_with_source(groups):
    rows,pairs=groups
    r=row(rows,"T15")
    src=deepcopy(row(rows,"T10"))
    src["proof"][0]["target"]=False
    for key in ("ranked","owned","visible","selected","approved","published"):
        src["trace"][0][key][1]=False
    r.update(ok=False,action="facts",absent=[],unsupported=True,trace=src["trace"],audit=src["audit"],
             proof=src["proof"],sources=src["sources"],retrieved=1,checked=1)
    a=m.evaluate(rows,pairs)
    assert a["comparable"] and "unsupported" in a["blockers"]
    assert a["quality"]["bound"]["rounds"][0]["unsupported"]==1
    r["proof"][0]["digest"]="invalid"
    assert not m.evaluate(rows,pairs)["comparable"]


def test_single_regression_in_pair(groups):
    rows,pairs=groups
    row(pairs,"P01A","scoped").update(observed="rejected",ok=False)
    for suffix in ("A","B"):
        r=row(pairs,"P01"+suffix)
        r.update(observed="rejected",ok=False,audit=[record(1,"unknown")])
    a=m.evaluate(rows,pairs)
    assert a["controls"]["regressions"]==["P01B"] and "controls" in a["blockers"]
    assert len(a["controls"]["passed"]["bound"])==15


@pytest.mark.parametrize("stat",["calls","input","cost","latency"])
def test_extra_cost(groups,stat):
    rows,pairs=groups
    for r in rows:
        if r["method"]!="bound" or not r["calls"]:
            continue
        if stat=="latency":
            r["ms"]=550.
        if stat=="calls":
            r["events"].append(event(201))
            r["reserved"]=r["reported"]=3
        if stat=="input":
            for e in r["events"]:
                e["usage"].update(prompt_tokens=23,total_tokens=29,prompt_cache_hit_tokens=8)
        if stat=="cost":
            for e in r["events"]:
                e["usage"].update(completion_tokens=8,total_tokens=28)
        r.update(billing([e["usage"] for e in r["events"]]))
    if stat=="latency":
        assert "latency" not in m.evaluate(rows,pairs)["blockers"]
        for r in rows:
            if r["method"]=="bound":
                r.update(ms=550.1)
    res=m.evaluate(rows,pairs)
    assert res["comparable"] and stat in res["blockers"]


def test_missing_rows_and_failure(groups):
    rows,pairs=groups
    res=m.evaluate(rows[:33],pairs[:12],stopped={"facts":"quota","pairs":"recovery_failed"})
    assert res["missing"]==87 and res["pair_missing"]==52 and not res["comparable"]
    assert res["quality"] is res["controls"] is None
    assert not m.evaluate(rows,pairs,stopped={"facts":"corpus_unverified"})["comparable"]


def health(t):
    return dict(model="deepseek-flash",ready=True,checks=[
        dict(name=name,correct=True,events=[event(t+i)]) for i,(name,*_) in enumerate(p.guard.CHECKS)])


def raw(rows):
    return "".join(json.dumps(r)+"\n" for r in rows).encode()


def manifest(stage,rows):
    first=stage=="pairs"
    return dict(stage=stage,model="deepseek-flash",identity={"protocol":"frozen"},
                positions=len(rows),expected=64 if first else 120,limit=p.LIMITS[stage],complete=True,
                postcheck="verified",stop=None,sent=sum(r["calls"] for r in rows),
                sha256=sha256(raw(rows)).hexdigest(),start=stamp(8 if first else 198),
                end=stamp(150 if first else 500),preflight=[dict(before=0,name="001.json" if first else "002.json")])


@pytest.fixture
def directory(groups,tmp_path,monkeypatch):
    root=tmp_path
    monkeypatch.setattr(p,"ROOT",root)
    monkeypatch.setattr(p,"identity",lambda:{"protocol":"frozen"})
    monkeypatch.setattr(p.pins,"PINNED",{})
    for name,report in (("001",health(2)),("002",health(191))):
        (root/"health").mkdir(exist_ok=True)
        p.save(root/f"health/{name}.json",report)
    for stage,rows in zip(("facts","pairs"),groups):
        (root/stage).mkdir()
        (root/stage/"rows.jsonl").write_bytes(raw(rows))
        p.save(root/stage/"manifest.json",manifest(stage,rows))
    for f in root.glob("*/*"):
        p.pins.PINNED[f.relative_to(root).as_posix()]=p.prior.fingerprint(f)
    return root


def edit(root,name,change,*,pin=True):
    f=root/name
    array=name.endswith("jsonl")
    data=[json.loads(s) for s in f.read_bytes().splitlines()] if array else json.loads(f.read_bytes())
    change(data)
    f.write_bytes(raw(data) if array else json.dumps(data).encode())
    if pin:
        p.pins.PINNED[name]=p.prior.fingerprint(f)
        if array:
            edit(root,name.replace("rows.jsonl","manifest.json"),lambda x:x.update(sha256=p.prior.fingerprint(f)))


def test_read(directory):
    replay=m.load()
    assert replay["summary"]["comparable"] and not replay["stopped"]
    assert len(replay["facts"])==120 and len(replay["pairs"])==64
    assert replay["costs"]["health"]["calls"]==6 and replay["costs"]["total"]["calls"]==286
    assert replay["costs"]["facts"]["calls"]==216
    assert replay["costs"]["total"]["unknown"]==0


@pytest.mark.parametrize("change",[
    lambda x:x.update(stage="original"),lambda x:x.update(identity={"protocol":None}),
    lambda x:x.update(postcheck="corpus_changed"),lambda x:x.update(stop="quota"),
    lambda x:x.update(stop="not_valid",complete=False),lambda x:x.update(complete=1),
    lambda x:x.update(positions=121),lambda x:x.update(positions=True),lambda x:x.update(expected=119),
    lambda x:x.update(sent=218),lambda x:x.update(limit=1540),lambda x:x.update(model="another"),
    lambda x:x.update(start=stamp(202)),lambda x:x.update(end=stamp(210)),lambda x:x.update(end=stamp(100)),
    lambda x:x.update(start=stamp(140)),lambda x:x.update(sha256="0"*64),lambda x:x.update(added="tamper"),
    lambda x:x.update(preflight=[]),lambda x:x["preflight"][0].update(before=1),
    lambda x:x["preflight"][0].update(before=False),lambda x:x["preflight"][0].update(name="001.json"),
    lambda x:x["preflight"].append(dict(before=59,name="002.json"))
])
def test_bad_manifest(directory,change):
    edit(directory,"facts/manifest.json",change)
    with pytest.raises(ValueError):
        m.load()


@pytest.mark.parametrize("change",[
    lambda h:h.update(model="another"),lambda h:h.update(ready=False),lambda h:h.update(unknown=True),
    lambda h:h["checks"].pop(),lambda h:h["checks"][1].update(correct=1),
    lambda h:h["checks"][0]["events"][0].update(start=stamp(-500)),
    lambda h:h["checks"][2]["events"][0].update(start=stamp(201)),
    lambda h:h["checks"][2]["events"][0].update(start=stamp(199.1)),
    lambda h:h["checks"][0]["events"][0].update(usage=None),
    lambda h:h["checks"][1]["events"][0].update(ms=14001),
    lambda h:h["checks"][0].update(name="test"),lambda h:h["checks"][1].update(events=[]),
    lambda h:h["checks"][2]["events"][0].update(start=stamp(4))
])
def test_bad_health(directory,change):
    edit(directory,"health/002.json",change)
    with pytest.raises(ValueError):
        m.load()


@pytest.mark.parametrize("change",[
    lambda a:a.pop(),lambda a:a.reverse(),lambda a:a[0].update(start=stamp(205)),
    lambda a:a[1].update(start=stamp(199)),lambda a:a[0].update(end=stamp(501)),
    lambda a:a[1].update(id="T02"),lambda a:a[1].update(method="other"),
    lambda a:a[0].update(repeat=True),lambda a:a[0].update(hit=3),lambda a:a[0].update(calls=1),
    lambda a:a[0]["events"][0].update(start=stamp(100)),
    lambda a:a[0]["events"][0].update(outcome="invalid"),
    lambda a:a[0]["events"][1].update(start=stamp(201.1)),lambda a:a[0]["events"].pop(),
])
def test_bad_projection(directory,change):
    edit(directory,"facts/rows.jsonl",change)
    with pytest.raises(ValueError):
        m.load()


def test_pins_against_rewrite(directory):
    edit(directory,"facts/rows.jsonl",lambda a:a[0].update(ms=555.),pin=False)
    with pytest.raises(ValueError):
        m.load()


def test_failed_health_preserved(directory):
    directory.joinpath("health/003.json").write_bytes((directory/"health/002.json").read_bytes())
    p.pins.PINNED["health/003.json"]=p.prior.fingerprint(directory/"health/003.json")
    def failed(d):
        d.update(ready=False,checks=d["checks"][:1])
        d["checks"][0].update(correct=False)
        d["checks"][0]["events"][0].update(start=stamp(180),status=402,outcome="quota",usage=None)
    edit(directory,"health/002.json",failed)
    edit(directory,"facts/manifest.json",lambda d:d["preflight"][0].update(name="003.json"))
    replay=m.load()
    total=replay["costs"]["total"]
    assert total["calls"]==287 and total["unknown"]==1 and total["total_usd"] is None
    assert replay["summary"]["comparable"] and "health" in replay["summary"]["blockers"]


def test_unfinished(directory):
    edit(directory,"facts/rows.jsonl",lambda a:a.__delitem__(slice(4,None)))
    edit(directory,"facts/manifest.json",lambda d:d.update(stop="recovery_failed",complete=False,positions=4,sent=8))
    replay=m.load()
    assert replay["stopped"]=={"facts":"recovery_failed"} and replay["summary"]["missing"]==116
    assert not replay["summary"]["comparable"] and replay["summary"]["quality"] is None


def test_no_seal(directory):
    p.pins.PINNED.pop("pairs/manifest.json")
    with pytest.raises(ValueError):
        m.load()


@pytest.mark.parametrize("key",["truth","count","technical","duplicates","tracking"])
def test_ledger_control_guards(directory,key):
    """TEST-535 / SC-535 · 已发位置若有额度或停派信号，不可伪造后续成功。"""
    def change(a):
        if key=="truth":
            a[1].update(events=[],calls=0,input=0,output=0,hit=0,usd=0.)
        elif key=="count":
            a[0]["events"][0].update(status=402,outcome="quota",usage=None)
            a[0].update(input=None,output=None,hit=None,usd=None,ok=False,failed=True,observed="invalid")
        elif key=="technical":
            for r in a[:2]:
                r.update(ok=False,failed=True,observed="invalid",audit=[])
        elif key=="duplicates":
            a[1]["events"][0].update(start=a[0]["events"][0]["start"])
        else:
            a[1].update(source_errors=1)
    edit(directory,"pairs/rows.jsonl",change)
    if key=="truth":
        edit(directory,"pairs/manifest.json",lambda d:d.update(sent=63))
    with pytest.raises(ValueError):
        m.load()


def test_mismatched_trace_polarity(groups):
    """TEST-535 / SC-535 · 批准数虽对，禁止把第二款的规则决定借给第一款。"""
    rows,pairs=groups
    r=row(rows,"T04")
    r["audit"][0].update(final="supports")
    r["audit"][1].update(final="refutes")
    assert not m.evaluate(rows,pairs)["comparable"]


def test_paid_after_pause(directory):
    """TEST-535 / SC-535 · 两次技术失败后，冷却时间和新的负载预检都要满足。"""
    def change(a):
        for r in a[:2]:
            r.update(ok=False,failed=True,observed="invalid",audit=[])
    edit(directory,"pairs/rows.jsonl",change)
    with pytest.raises(ValueError):
        m.load()
