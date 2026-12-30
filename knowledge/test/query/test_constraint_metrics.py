"""SPEC-152 · 对冻结前的三臂判据做确定性正控及逆向变异。"""
from hashlib import sha256
import json

import pytest

from knowledge.evaluation import constraint_benchmark as b
from knowledge.evaluation import constraint_judge as cj

pytestmark = pytest.mark.usefixtures("isolated")


def bill(n):
    return b.base.billing([dict(prompt_tokens=100, completion_tokens=10, total_tokens=110,
                                 prompt_cache_hit_tokens=10, prompt_cache_miss_tokens=90)]*n)


def hash_rows(rows):
    return sha256("".join(json.dumps(r)+"\n" for r in rows).encode()).hexdigest()


def select(data, key, method="semantic", repeat=1):
    return next(r for r in data[0] if (r["id"],r["method"],r["repeat"])==(key,method,repeat))


def lost(row):
    row["ok"]=False
    row["action"]="verification_rejected"


@pytest.fixture
def batch():
    rows=[]
    for case,m,n in b.schedule(b.load_cases(),2):
        expected=case["expected"]
        proof=[dict(slot=i,cid=k,start=0,end=18,digest="1"*64,polarity=sign,target=True)
               for i,(k,sign) in enumerate(zip(case["gold"],case["directions"]))]
        calls=0 if expected=="clarify" else 5 if m=="agent" else 4
        trace=[]
        if calls:
            for i in range(len(case["items"])):
                hit=bool(proof)
                trace.append(dict(slot=i+1,iteration=0,
                                  **{step:[int(hit),hit] for step in
                                     ("ranked","owned","visible","selected","approved","published")}))
        row=dict(id=case["id"],method=m,repeat=n,limit_ok=True,failed=False,ok=True,
                 unsupported=False,tool_error=False,source_errors=0,first_ms=1,ms=100,tools=[],
                 reported=calls,reserved=calls,rounds=0,action="no_progress" if expected=="unknown" else expected,
                 required=len(proof),sources=case["gold"].copy(),proof=proof,gold_hits=len(proof),
                 trace=trace,**bill(calls))
        rows.append(row)
    controls=dict(ragas="0.4.3",calibrated=True,billing=bill(18),
                  controls=dict(expected=18,correct=18,valid=18,
                                rows=[dict(id=k,kind=kind,expected=v,verdict=v,issue=None)
                                      for k,kind,v in cj.positions()]))
    judge=dict(ragas="0.4.3",model="deepseek-flash",billing=bill(48),results=[
        dict(id=r["id"],method=r["method"],repeat=r["repeat"],verdict=1,issue=None)
        for r in rows if r["id"] in cj.TARGETS])
    data=rows,controls,judge
    lost(select(data,"Q01","agent"))
    judge["batch"]=hash_rows(rows)
    return data


def evaluate(data,*,bind=True):
    from knowledge.evaluation.constraint_metrics import evaluate as score
    if bind:
        data[2]["batch"]=hash_rows(data[0])
    summary=score(*data)
    assert summary["release"] is False and summary["recommend"] is (not summary["blockers"])
    assert json.loads(json.dumps(summary,allow_nan=False))==summary
    return summary


def test_three_way_control(batch):
    """TEST-513 / SC-513 · 真实合法的三组顺序，只有推荐位能通过，发布永远关闭。"""
    s=evaluate(batch)
    assert s["recommend"] and not s["release"] and not s["blockers"]
    assert s["methods"]["semantic"]["correct"]==40 and s["methods"]["agent"]["correct"]==39
    assert s["methods"]["semantic"]["restriction"]==12
    assert s["methods"]["semantic"]["false_blocks"]==0
    assert s["paired"]["agent"]["gained"]==[dict(id="Q01",repeat=1)]
    assert s["paired"]["candidate"]["lost"]==[]
    assert s["semantic"]["calibrated"] and s["semantic"]["methods"]["semantic"]["supported"]==16


@pytest.mark.parametrize("problem",["missing","repeat","swapped","extra","boolean","unhashable","row","ordinal"])
def test_invalid_schedule(problem,batch):
    """TEST-513 / SC-513 · 缺失、乱序、重复和类型混淆不能通过，分母仍为 40。"""
    rows=batch[0]
    if problem=="missing":
        rows.pop()
    elif problem=="repeat":
        rows[-1]=rows[-2]
    elif problem=="swapped":
        rows[-1],rows[0]=rows[0],rows[-1]
    elif problem=="extra":
        rows.append(rows[0])
    elif problem=="boolean":
        rows[0]["repeat"]=True
    elif problem=="unhashable":
        rows[0]["id"]=[]
    elif problem=="ordinal":
        rows[0]["repeat"]=1.0
    else:
        rows[0]=None
    result=evaluate(batch)
    assert "pair_mismatch" in result["blockers"]
    assert all(s["expected"]==40 for s in result["methods"].values())


@pytest.mark.parametrize("change,key",[
    ({"calls":13},"incomplete_or_error"),({"unsupported":True},"incomplete_or_error"),
    ({"tool_error":True},"incomplete_or_error"),({"source_errors":1},"incomplete_or_error"),
    ({"reported":False},"incomplete_or_error"),({"limit_ok":False},"incomplete_or_error"),
    ({"hit":0},"incomplete_or_error"),({"first_ms":101},"incomplete_or_error"),
    ({"usd":None},"incomplete_or_error"),({"rounds":3},"incomplete_or_error"),
    ({"ms":float("nan")},"incomplete_or_error"),({"ok":1},"incomplete_or_error"),
    ({"failed":True},"incomplete_or_error"),({"action":"restriction"},"direction"),
    ({"proof":[]},"incomplete_or_error"),({"tools":["web"]},"incomplete_or_error"),
    ({"trace":[]},"incomplete_or_error"),({"trace":None},"incomplete_or_error"),
])
def test_integrity(change,key,batch):
    """TEST-513 / SC-513 · 失败、空回执、假计量、工具与过程证据分别拒绝。"""
    select(batch,"Q04").update(change)
    assert key in evaluate(batch)["blockers"]


@pytest.mark.parametrize("change",[
    {"slot":1},{"slot":False},{"start":-1},{"end":0},{"cid":"9"},{"digest":"invalid"},
    {"polarity":"refutes"},{"polarity":"unknown"},{"target":False},{"target":1},{"raw":"PRIVATE"},
])
def test_proof_integrity(change,batch):
    """TEST-513 / SC-513 · 不能用伪造的 ok 覆盖逐槽方向、来源、标记或正文泄漏。"""
    select(batch,"Q04")["proof"][0].update(change)
    result=evaluate(batch)
    assert "incomplete_or_error" in result["blockers"] and "PRIVATE" not in str(result)


@pytest.mark.parametrize("change",[
    {"slot":2},{"iteration":True},{"iteration":1},{"visible":[0,True]},{"selected":[1,"yes"]},
    {"approved":[2,True]},{"published":[0,False]},{"raw":"PRIVATE"},{"ranked":[-1,False]},
    {"owned":[4,False]},{"visible":[1,False]},{"approved":[1,False]},
])
def test_trace_audit(change,batch):
    """TEST-513 / SC-513 · 各阶段计量和关键依据标记必须与已发布的逐槽证据一致。"""
    select(batch,"Q04")["trace"][0].update(change)
    assert "incomplete_or_error" in evaluate(batch)["blockers"]


def test_no_gain_and_regression(batch):
    """TEST-513 / SC-513 · 总通过不得持平，已揭晓的两组对照均须逐题比较。"""
    row=select(batch,"Q01","agent")
    row.update(ok=True,action="restriction")
    assert evaluate(batch)["blockers"]==["coverage"]
    lost(row)
    lost(select(batch,"Q01"))
    report=evaluate(batch)
    assert {"regression","direction","coverage"} <= set(report["blockers"])
    assert report["paired"]["candidate"]["lost"]==[dict(id="Q01",repeat=1)]
    assert not report["paired"]["agent"]["lost"]


def test_round_floor(batch):
    """TEST-513 / SC-513 · 不能用第二轮的高分补偿第一轮。"""
    for key in ("Q10","Q11","Q12"):
        lost(select(batch,key))
    assert "quality" in evaluate(batch)["blockers"]
    assert evaluate(batch)["methods"]["semantic"]["correct"]==37


def test_p95_and_cost(batch):
    """TEST-513 / SC-513 · 精确 5% 的延迟可接受，越界或未降低调用拒绝。"""
    for r in batch[0]:
        r["ms"]=105 if r["method"]=="semantic" else 100
    assert evaluate(batch)["recommend"]
    for r in batch[0]:
        if r["method"]=="semantic":
            r["ms"]=105.001
            if r["calls"]:
                r.update(reported=6,reserved=6,**bill(6))
    assert {"p95","cost","input","calls"} <= set(evaluate(batch)["blockers"])


@pytest.mark.parametrize("fault",[
    "missing","duplicate","moved","wrong_claim","issue","type","unpaid","calls","revision","batch",
    "wrong_model","empty","legacy","calibration","altered","expected","denominator","count","bad_usage",
    "extra","anchor","no_controls","null_judge","late_wrong","no_source"
])
def test_judge_proof(fault,batch):
    """TEST-513 / SC-513 · 按位置复算语义和校准，错判、换批或回执不足不得推荐。"""
    rows,controls,judge=batch
    results=judge["results"]
    old=controls["controls"]
    if fault=="missing":
        results.pop()
    elif fault=="duplicate":
        results[0]=results[1].copy()
    elif fault=="moved":
        results[0]["repeat"]=True
    elif fault=="wrong_claim":
        results[0]["id"]="Q06"
    elif fault=="issue":
        results[0]["issue"]="judge_error"
    elif fault=="type":
        results[0]["verdict"]=True
    elif fault=="unpaid":
        judge["billing"]["hit"]=None
    elif fault=="calls":
        judge["billing"]=bill(47)
    elif fault=="revision":
        judge["ragas"]="new"
    elif fault=="batch":
        judge["batch"]="j"*64
    elif fault=="wrong_model":
        judge["model"]="other"
    elif fault=="empty":
        judge["results"]=None
    elif fault=="legacy":
        controls["ragas"]="0.3.0"
    elif fault=="calibration":
        old["rows"][0]["verdict"]=0
    elif fault=="altered":
        old["rows"][1]=old["rows"][2]
    elif fault=="expected":
        old["rows"][0]["expected"]=0
    elif fault=="denominator":
        old["expected"]=16
    elif fault=="count":
        old["correct"]=17
    elif fault=="bad_usage":
        controls["billing"]["calls"]=17
    elif fault=="extra":
        results[0]["raw"]="PRIVATE"
    elif fault=="anchor":
        old["rows"][0]["issue"]="unavailable"
    elif fault=="no_controls":
        controls=None
    elif fault=="null_judge":
        judge=None
    elif fault=="late_wrong":
        old["rows"][-1]["verdict"]=False
    else:
        results[0].update(issue="no_evidence",verdict=0)
        judge["billing"]=bill(47)
    report=evaluate((rows,controls,judge),bind=False)
    assert "judge_incomplete" in report["blockers"] and "PRIVATE" not in str(report)


def test_semantic_regression(batch):
    """TEST-513 / SC-513 · 即使严格成功，参考陈述支持次数下降也阻止推荐。"""
    results=batch[2]["results"]
    next(r for r in results if r["method"]=="semantic")["verdict"]=0
    s=evaluate(batch)
    assert "semantic_regression" in s["blockers"]
    assert s["semantic"]["methods"]["semantic"]["supported"]==15


def test_empty_counts_zero(batch):
    """TEST-513 / SC-513 · 老版无引文也留在分母，资料不足时无需付费裁判。"""
    r=select(batch,"Q01","agent")
    r.update(proof=[],sources=[],gold_hits=0)
    for stage in r["trace"]:
        stage["published"]=[0,False]
    batch[2]["results"][0].update(issue="no_evidence",verdict=0)
    batch[2]["billing"]=bill(47)
    report=evaluate(batch)
    assert report["recommend"]
    assert report["semantic"]["methods"]["agent"]==dict(expected=16,valid=16,empty=1,supported=15)
