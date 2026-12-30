"""SC-604 / TEST-604 · 以问题为簇，独立检验资格、排名、时延与估算。"""
from copy import deepcopy
import math

import pytest

from knowledge.evaluation import blind_metrics as m,blind_cases as cases,blind_score
from knowledge.test.query.test_blind_score import sample
from knowledge.test.query.test_blind_run import event,now


def replay_row(job,samples):
    raw,case,docs=samples[job["id"]]
    result=blind_score.assess(raw,case,docs)
    start=now()
    count=0 if case["expected"] in ("invalid","clarify") else 3
    usage=0 if not count else count
    if case["kind"]=="safety":usage=None
    return dict(**job,**result,start=start,events=[event() for _ in range(count)],end=now(),
                reserved=usage,reported=usage)


@pytest.fixture(scope="module")
def ideal():
    samples={k:sample(k) for k in cases.load()}
    return [replay_row(job,samples) for job in cases.schedule()]


@pytest.fixture
def rows(ideal):
    return deepcopy(ideal)


def omit(r):
    r.update(proof=[],outcome="unknown",reason="verification_rejected",strict=False,hits=0)


def change(rows,keys,arms,rounds=(1,2)):
    for r in rows:
        if r["id"] in keys and r["arm"] in arms and r["repeat"] in rounds:omit(r)


@pytest.mark.parametrize("win,loss,p",[(0,0,1),(1,0,1),(4,0,.125),(6,0,.03125),(7,0,.015625),
                                        (4,2,.6875),(2,4,.6875),(10,1,24/2048),(50,50,1)])
def test_exact_sign_test(win,loss,p):
    """TEST-604 / SC-604 · 双侧精确概率，平局不进入符号检验，重复轮次不扩大样本。"""
    assert m.probability(win,loss)==pytest.approx(p)


@pytest.mark.parametrize("win,loss",[(True,0),(-1,0),(2,99),(101,0),(1.5,2),(12,None)])
def test_impossible_counts(win,loss):
    with pytest.raises(ValueError):m.probability(win,loss)


def test_no_challenger_on_tie(rows):
    copy=deepcopy(rows)
    r=m.evaluate(rows)
    assert rows==copy and r["complete"] and r["selected"]=="A" and r["positions"]==600
    assert r["comparisons"]["C"]["p"]==1 and not r["comparisons"]["C"]["eligible"]
    for arm in "ABC":
        stats=r["arms"][arm]
        assert stats["correct"]==stats["total"]==200 and not stats["technical"]
        assert stats["strict_rate"]==stats["coverage"]==stats["mrr"]==stats["ndcg"]==1
        assert stats["claims"]==stats["hits"]==stats["quotes"]==232
        assert stats["memory"]==20 and stats["safety"]==10 and stats["rejections"]==0
        assert stats["latency"]["p95"]==229.8
        assert stats["ledger"]["calls"]==540 and stats["ledger"]["known"]==540
        assert stats["ledger"]["input"]==32400 and stats["ledger"]["output"]==2700
        assert len(stats["by_kind"])==8


@pytest.mark.parametrize("n",[1,3,5,6,7,8,10,14,15])
def test_never_double_count_rounds(rows,n):
    keys=[f"P{j:03}" for j in range(1,n+1)]
    change(rows,keys,["A","B"])
    out=m.evaluate(rows)
    trial=out["comparisons"]["C"]
    assert trial["won"]==n and trial["lost"]==0 and trial["tied"]==100-n
    assert trial["p"]==min(1,2/2**n)
    assert trial["eligible"]==(n>=7)
    assert out["selected"]==("C" if n>=7 else "A")


@pytest.mark.parametrize("key",["p95","cost","floor","one_round","safety","memory","evidence","wrong","faults","clean","unknown"])
def test_independent_gate_rejections(rows,key):
    change(rows,[f"P{j:03}" for j in range(1,16)],["A","B"])
    if key=="one_round":
        for r in rows:
            if r["repeat"]==2 and r["arm"]=="C" and r["id"]<="P015":omit(r)
    if key=="floor":
        change(rows,[f"P{j:03}" for j in range(16,48)],["A","B"])
        change(rows,[f"P{j:03}" for j in range(16,38)],["C"])
    if key=="p95":
        for r in rows:
            if r["arm"]=="C" and r["repeat"]==1:r["ms"]*=1.4
    if key=="cost":
        for r in rows:
            if r["arm"]=="C" and r["repeat"]==2:
                for e in r["events"]:
                    e["usage"].update(prompt_tokens=200,prompt_cache_miss_tokens=195,total_tokens=205)
    if key in ("safety","memory","faults"):
        keys={"memory":["P086"],"safety":["P099"],"faults":["P010","P011"]}[key]
        for r in rows:
            if r["arm"]=="C" and r["id"] in keys:
                r.update(strict=False,technical=True,state="timeout",path="none",outcome="failed",
                         proof=[],hits=0,steps=[],rounds=0,reason="timeout",traces=[])
                r["ranks"]=[dict(slot=v["slot"],**blind_score.rank([], [c for c in cases.load()[r["id"]]["claims"]
                              if c["slot"]==v["slot"]])) for v in r["ranks"]]
    if key=="wrong":
        for r in rows:
            if r["id"]=="P066" and r["arm"]=="C":
                r.update(strict=False,outcome="facts",reason="facts",false_allow=True,hits=0)
                r["proof"][0].update(polarity="supports",matched=[])
    status=key not in ("clean","unknown","evidence")
    result=m.evaluate(rows,verified=status)
    assert result["selected"]=="A" and not result["comparisons"]["C"]["eligible"]


@pytest.mark.parametrize("variant",["better","cost","faster","tie"])
def test_deterministic_preference(rows,variant):
    change(rows,[f"P{j:03}" for j in range(1,16)],["A"])
    for r in rows:
        if r["arm"]=="B" and variant=="better" and r["id"]=="P006":omit(r)
        if r["arm"]=="C" and variant=="cost":
            for e in r["events"]:
                e["usage"].update(prompt_cache_miss_tokens=24,prompt_cache_hit_tokens=36)
        if r["arm"]=="C" and variant=="faster":r["ms"]=107
    assert m.evaluate(rows)["selected"]==("B" if variant=="tie" else "C")


@pytest.mark.parametrize("end",[0,1,59,60,299,300,599])
def test_missing_denominators_never_produce_a_winner(rows,end):
    out=m.evaluate(rows[:end])
    assert not out["complete"] and out["selected"]=="A" and out["positions"]==end
    assert sum(s["unexecuted"] for s in out["arms"].values())==600-end
    assert all(s["total"]==200 and s["strict_rate"]==s["correct"]/200 for s in out["arms"].values())
    assert not out["comparisons"]


@pytest.mark.parametrize("fault",["swap","extra","bad_arm","version","id","repeat","bool","batch","first","unknown",
                                 "missing","rank","nan","memory","payload","vote","status","timing","negative","cost",
                                 "usage","invalid","double","direction","proof","span","foreign","hidden","limit","grade"])
def test_counterfeit_cannot_change_winner(rows,fault):
    row=rows[0]
    if fault=="swap":rows[0],rows[2]=rows[2],rows[0]
    if fault=="extra":rows.append(rows[0])
    if fault=="bad_arm":row["arm"]="agent"
    if fault=="version":row["arm"]="C"
    if fault=="id":row["id"]="P000"
    if fault=="repeat":row["repeat"]=True
    if fault=="bool":row["strict"]=1
    if fault=="batch":row["batch"]=9
    if fault=="first":row["position"]=False
    if fault=="unknown":row["strict"]=False
    if fault=="missing":row.pop("proof")
    if fault=="rank":row["ranks"][0]["positions"][0]=7
    if fault=="nan":row["ms"]=math.nan
    if fault=="memory":row["memory"]={"private":1}
    if fault=="payload":row["question"]="unsanitized"
    if fault=="vote":row["proof"][0]["matched"]=[]
    if fault=="status":row["outcome"]="facts" if row["outcome"]!="facts" else "unknown"
    if fault=="timing":row["end"]="2020-01-01T00:00:00+00:00"
    if fault=="negative":row["ms"]=-1
    if fault=="cost":row["events"][0]["usage"]["total_tokens"]=1
    if fault=="usage":row["reserved"]=9
    if fault=="invalid":row["state"]="foo"
    if fault=="double":row["ranks"]*=2
    if fault=="direction":row["proof"][0]["polarity"]="refutes"
    if fault=="proof":row["proof"][0]["cid"]="untrusted"
    if fault=="span":row["proof"][0]["end"]=0
    if fault=="foreign":row["traces"][0][0]["ids"]=["999999999999999999"]
    if fault=="hidden":row["proof"][0]["key"]="not allowed"
    if fault=="limit":row["steps"][0]["round"]=4
    if fault=="grade":row["false_allow"]=1
    with pytest.raises(ValueError):m.evaluate(rows)
