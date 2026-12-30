"""SPEC-153 · 无模型、缺回执与强正控保持独立判据。"""
import pytest

from knowledge.evaluation.inference_metrics import expenses, evaluate
from knowledge.evaluation import inference_cases as cases
from knowledge.evaluation import inference_judge as scoring
from knowledge.evaluation.live_benchmark import billing
from knowledge.test.query.test_live_transport import BILL

pytestmark = pytest.mark.usefixtures("isolated")


def event(hour=8):
    return dict(start=f"2026-12-29T{hour:02}:00:00+00:00", sent=True,status=200,head_ms=120.,ms=250.,
                outcome="ok",usage=dict(BILL))


def test_partial_ledger():
    """TEST-524 / SC-524 · 旧账本会抹掉一笔已知费用和一次本地拒绝。"""
    data = [event(),{**event(),"outcome":"no_usage","usage":None},
            {**event(),"outcome":"circuit_open","head_ms":None,"status":None,"usage":None,"sent":False}]
    fees = expenses(data)
    assert fees["calls"] == 2 and fees["local"] == 1 and fees["unknown"] == 1
    assert fees["input"] == 20 and fees["timed_nano"] == 11730 and fees["total_usd"] is None


def test_incomplete():
    """TEST-524 / SC-524 · 业务一行也未运行时保留 120 个待验位置，不得展示为零正确率。"""
    report = evaluate([],[],[],[])
    assert report.get("missing") == 120 and report["comparable"] is False
    assert report["release"] is report["recommend"] is False
    assert report["quality"] is None


def ledger(count):
    return dict(events=[event() for _ in range(count)], **billing([BILL]*count))


@pytest.fixture
def batch():
    rows, votes = [],[]
    for c,m,n in cases.schedule(cases.load_cases()):
        proof = [dict(slot=i,cid=cid,start=0,end=20,digest="a"*64,target=True,polarity=c["directions"][i])
                 for i,cid in enumerate(c["gold"])]
        stages = ("ranked","owned","visible","selected","approved","published")
        trace = [dict(iteration=0,slot=i+1, **{s:[int(bool(proof)),bool(proof)] for s in stages})
                 for i in range(len(c["items"]))] if c["expected"]!="clarify" else []
        count = (4 if m=="agent" else 3) if trace else 0
        ok = m!="agent" or c["id"]!="R03"
        action = ("verification_rejected" if not ok else
                  "no_progress" if c["expected"]=="unknown" else c["expected"])
        if not ok:
            for r in trace:
                r.update(approved=[0,False],published=[0,False])
            proof=[]
        row=dict(id=c["id"],method=m,repeat=n,ok=ok,failed=False,tool_error=False,unsupported=False,
                 first_ms=1.,ms=1500.,rounds=0,tools=["embedding"] if trace else [],trace=trace,
                 proof=proof,required=len(c["gold"]),gold_hits=len(proof),action=action,
                 sources=[p["cid"] for p in proof],source_errors=0,limit_ok=True,
                 reserved=count,reported=count,**ledger(count))
        rows.append(row)
        if c["id"] in scoring.TARGETS:
            votes.append(dict(id=c["id"],method=m,repeat=n,failed=False,verdict=int(ok),
                              issue=None if ok else "no_evidence",**ledger(int(ok))))
    pairs=[dict(id=r["id"],method=r["method"],observed=r["expected"],ok=True,failed=False,**ledger(1))
           for r in scoring.counterfactuals()]
    controls=[dict(id=r["id"],ok=True,failed=False,verdict=r["expected"],issue=None,**ledger(1))
              for r in scoring.calibration()]
    return rows,pairs,controls,votes


def test_strong_positive(batch):
    """TEST-524 / SC-524 · 全量正控可以比较，依旧没有新商品外验或默认切换。"""
    result=evaluate(*batch)
    assert result["comparable"] and result["quality"]["scoped"]["correct"]==40
    assert result["quality"]["agent"]["correct"]==38
    assert result["blockers"] == ["same_catalog"]
    assert not result["recommend"] and not result["release"] and result["missing"]==0


@pytest.mark.parametrize("change,block", [
    ("stop","incomplete"),("order","schedule"),("bogus","execution"),("replayed","execution"),
    ("tool","execution"),("over","execution"),("receipt","execution"),("local","execution"),
    ("first","execution"),("stale","execution"),("unknown","execution"),("wrong","execution"),
    ("calibration","calibration"),("absent","semantic"),("bad_vote","semantic"),
    ("weak","controls"),("wrong_sign","execution"),("bad_cid","execution"),
])
def test_gate(batch,change,block):
    """TEST-524 / SC-524 · 逐项污染应阻断，失败和缺项不能从分母消失。"""
    rows,pairs,controls,judge=batch
    r=rows[2]
    if change=="stop":
        rows.pop()
    elif change=="order":
        rows[0],rows[1] = rows[1],rows[0]
    elif change=="bogus":
        r["repeat"]=True
    elif change=="replayed":
        r["proof"][0]["slot"]=1
    elif change=="tool":
        r["tool_error"]=True
    elif change=="over":
        r.update(ledger(13),reserved=13,reported=13)
    elif change=="receipt":
        r["events"][0].update(usage=None,outcome="no_usage")
    elif change=="local":
        r["events"].append(dict(event(),sent=False,status=None,head_ms=None,usage=None,outcome="circuit_open"))
    elif change=="first":
        r["first_ms"]=2000
    elif change=="stale":
        r["events"][0]["ms"]=14008
    elif change=="unknown":
        r["ok"]="true"
    elif change=="wrong":
        r["gold_hits"] = 1
    elif change=="calibration":
        controls[1]["verdict"]=1
    elif change=="absent":
        judge.pop()
    elif change=="bad_vote":
        judge[0]["verdict"]=True
    elif change=="weak":
        pairs[0]["observed"]="invalid"
    elif change=="wrong_sign":
        r["proof"][1]["polarity"]="supports"
    elif change=="bad_cid":
        r["proof"][1]["cid"]=int(r["proof"][1]["cid"])
    report=evaluate(*batch)
    assert block in report["blockers"] and not report["recommend"]
    if block in {"incomplete","execution","schedule"}:
        assert not report["comparable"] and report["quality"] is None


@pytest.mark.parametrize("change", [
    {"usage":{**BILL,"prompt_cache_hit_tokens":True}},{"sent":1},{"outcome":"untrusted"},
    {"head_ms":float("nan")},{"text":"sensitive"},{"status":402},{"ms":-1},{"start":"yesterday"},
])
def test_bad_fees(change):
    """TEST-524 / SC-524 · 非白名单、错误状态或残缺用量不得计费。"""
    with pytest.raises(ValueError):
        expenses([{**event(),**change}])


def test_prices():
    """TEST-524 / SC-524 · UTC 边界同价、分时、周末和时段外。"""
    fees=expenses([event(h) for h in range(24)])
    assert fees["timed_nano"]==5865*31 and fees["base_nano"]==5865*24
    assert expenses([{**event(),"start":"2026-12-27T08:00:00+00:00"}])["timed_nano"] == 5865


@pytest.mark.parametrize("stage",["facts","controls","pairs","judge"])
def test_stopped_full_rows_cannot_authorize(batch,stage):
    """TEST-524 / SC-524 · 即使最后一行已写齐，批后核对失败也要阻止相应比较。"""
    result=evaluate(*batch,stopped={stage:"corpus_unverified"})
    assert result["positions"]==120 and not result["recommend"]
    if stage=="facts":
        assert not result["comparable"] and result["quality"] is None and not result["votes"]
        assert "execution" in result["blockers"]
    elif stage=="controls":
        assert not result["calibrated"] and "calibration" in result["blockers"]
    elif stage=="pairs":
        assert not result["pairs"] and "controls" in result["blockers"]
    else:
        assert not result["votes"] and "semantic" in result["blockers"]


def test_paired_report_and_reused_preflight(tmp_path,monkeypatch,batch):
    """TEST-524 / SC-524 · 合成完整记录贯通独立摘要、业务、控制、裁判和页面。"""
    import json
    import shutil
    from datetime import datetime, timezone
    from knowledge.evaluation import inference_report as view
    from knowledge.test.query.test_inference_run import _group
    from knowledge.test.query.test_inference_report import _put

    root=tmp_path/"isolated"
    for name in ("health/001.json","retrieval/manifest.json","retrieval/rows.jsonl","loopback.json","protocol.json"):
        (root/name).parent.mkdir(exist_ok=True,parents=True)
        shutil.copy2(view.ROOT/name,root/name)
    identity=view.probe.identity()
    facts,pairs,controls,votes=batch
    fact_digest=None
    for i,(stage,rows) in enumerate([("pairs",pairs),("controls",controls),("facts",facts),("judge",votes)],2):
        check=f"{i:03}.json"
        _put(root,"health/"+check,_group(),monkeypatch)
        stamp=datetime.now(timezone.utc).isoformat()
        for row in rows:
            row["start"]=row["end"]=stamp
            for e in row["events"]:
                e["start"]=stamp
        data="".join(json.dumps(r)+"\n" for r in rows)
        digest=_put(root,stage+"/rows.jsonl",data,monkeypatch,False)
        if stage=="facts":
            fact_digest=digest
        used=dict(identity,facts=fact_digest) if stage=="judge" else identity
        meta=dict(identity=used,model="deepseek-flash",stage=stage,preflight=[dict(name=check,before=0)],
                  start=stamp,end=stamp,limit=view.probe.LIMITS[stage],expected=len(rows),
                  stop=None,complete=True,positions=len(rows),sent=sum(r["calls"] for r in rows),sha256=digest)
        _put(root,stage+"/manifest.json",meta,monkeypatch)
    data=view.snapshot(root)
    assert data["decision"]["blockers"]==["same_catalog"]
    assert data["ledger"]["unknown"]==1 and data["ledger"]["total_usd"] is None
    assert data["decision"]["votes"]=={"agent":14,"semantic":16,"scoped":16}
    assert data["decision"]["pairs"]["passed"]["scoped"]==list(range(1,13))
    assert sum(r["result"]=="miss" for r in data["business"])==2
    assert sum(r["result"]=="pass" for r in data["business"])==118
    assert data["progress"]==dict(dev=0,pairs=48,controls=12,facts=120,judge=48)
    assert not data["decision"]["release"] and not data["stopped"]
    html=view.render(data)
    assert "逐轮限制与双商品" in html and "参考结论支持数" in html and "输入 Token" in html
    meta["preflight"][0]["name"]="004.json"
    _put(root,"judge/manifest.json",meta,monkeypatch)
    with pytest.raises(ValueError,match="invalid_check"):
        view.snapshot(root)
