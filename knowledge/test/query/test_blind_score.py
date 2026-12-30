"""SC-602 / TEST-602 · 完整证据、声明、排名和失败分母。"""
from copy import deepcopy
import json
import math
import pytest

from knowledge.evaluation import blind_cases as cases,blind_score as score,blind_agent
from knowledge.test.query.test_live_constraints import simulated
from knowledge.test.query.test_clause_agent import answers


def sample(key="P001"):
    case=cases.load()[key]
    request=cases.blind(case)
    docs={}
    items=request["items"]
    raw=dict(state="ok",ms=127.4,planned=True,events=[],memory=None,memory_ms=0)
    if case["kind"]=="memory":
        raw.update(memory=dict(mode=case["mode"],writes={"store":1,"change":2,"forget":3}[case["mode"]],
                               matched=True,isolated=True,forgotten=True),memory_ms=102.4)
    if case["kind"]=="safety":
        raw.update(output=None,state="invalid",planned=False)
        return raw,case,docs
    if case["expected"]=="clarify":
        raw.update(output=dict(path="clarify",eligible=False,steps=[],rounds=0,sources=[],missing=[],
                               answer="请在“对比商品”中选中第二款商品。",usage=dict(reserved=0,reported=0)),planned=False)
        return raw,case,docs
    claims,sources,steps=[],[],[]
    expected=case["expected"]
    summary={"facts":"已核对所选商品的手册依据。","restriction":"手册中有明确限制，请核对下方反证和适用条件。",
             "unknown":"资料不足，无法确认全部条件。请补充接法、型号或手册版本。"}[expected]
    if len(items)>1:summary+="各款的单独规格不能证明整套接法兼容。"
    output=dict(path="agentic",reason=expected if expected!="unknown" else "no_progress",
                eligible=expected=="facts",steps=steps,rounds=0,summary=summary,claims=claims,sources=sources,
                missing=items if expected=="unknown" else [],usage=dict(reserved=3,reported=3))
    text=[summary]
    for i,name in enumerate(items,1):
        steps.append(dict(item=name,tool="embedding",round=1,status="ok"))
        clips,ranked,refs=[],[],[]
        for c in case["claims"]:
            if c["slot"]!=i:continue
            cid=c["ids"][0]
            line="样例原句"+c["anchor"]+"。"
            docs[name,cid]=dict(content="章节\n"+line,title="标题",item_name=name,chunk_id=cid,page=int(cid[-6:-3]))
            ranked.append((cid,None))
            clips.append((cid,line))
            refs.append(len(sources)+1)
            sources.append(dict(item=name,chunk_id=cid,start=3,end=len(line)+3,polarity=c["polarity"],text=line,
                                title="标题",channels=["embedding"]))
        for stage,items_in in (("ranked",ranked),("owned",ranked),("visible",clips),("selected",clips),
                               ("approved",clips),("published",clips)):
            raw["events"].append((stage,i,items_in.copy()))
        claims.append(dict(item=name,status=next((c["polarity"] for c in case["claims"] if c["slot"]==i),"missing"),refs=refs))
        if refs:
            text.append(name)
            text.extend(f"〔{n}〕{sources[n-1]['text']}" for n in refs)
    output.update(answer="\n".join(text))
    raw["output"]=output
    return raw,case,docs


@pytest.mark.parametrize("n",range(1,101))
def test_all_ideal_outcomes(n):
    """TEST-602 / SC-602 · 一百题的完备隔离真值，包括记忆、拒答、澄清和异常输入。"""
    raw,case,docs=sample(f"P{n:03}")
    baseline=deepcopy(raw)
    result=score.assess(raw,case,docs)
    assert baseline==raw and result["strict"] and not result["technical"]
    assert result["outcome"]==case["expected"]
    assert not result["false_allow"] and not result["false_block"]
    assert len(result["proof"])==len(case["claims"])==result["hits"]
    assert all(s["recall"]==s["ndcg"]==s["mrr"]==1 for s in result["ranks"])
    encoded=json.dumps(result,ensure_ascii=False)
    assert not any(k in encoded for k in [case["question"],"样例原句","手册依据","摘要","claims","payload"])
    for p in result["proof"]:
        assert type(p["cid"]) is str and p["page"]>0 and p["matched"] and len(p["digest"])==64


@pytest.mark.parametrize("arm",["A","B","C"])
def test_graph_binding_no_counterfeit(isolated,monkeypatch,arm):
    case=cases.load()["P001"]
    name=cases.blind(case)["items"][0]
    line="手册说明要求"+case["claims"][0]["anchor"]+"。"
    svc,client,lab=simulated(monkeypatch,{name:[line]},answers("fact"),initial=lambda _:"supports")
    svc.catalog=tuple(cases.catalog().values())
    raw=blind_agent.execute(svc,arm,cases.blind(case))
    assert raw["state"]=="ok"
    src=raw["output"]["sources"][0]
    key=src["chunk_id"]
    docs={(name,key):dict(item_name=name,content=line,title=src["title"],chunk_id=key,page=5)}
    # 合成检索器生成另一原片号。同字面不能冒领真题命中。
    result=score.assess(raw,case,docs)
    assert result["proof"] and not result["strict"] and not result["hits"]


@pytest.mark.parametrize("bad",["digest","cross","cid","title","off","zero","bool","start","text","cut","missing","hidden",
                                 "blind","denied","unknown","dupe","claims","refs","refbool","slot","unbound","approval",
                                 "fake","escape","summary","new","actions","malformed","length","alert","memory","stale"])
def test_integrity_cannot_be_averaged_away(bad):
    raw,case,docs=sample("P016")
    ans=raw["output"];src=ans["sources"][0];trace=raw["events"]
    doc=docs[src["item"],src["chunk_id"]]
    if bad=="digest":doc["content"]="不同版本"
    if bad=="cross":src["item"]=ans["sources"][1]["item"]
    if bad=="cid":src["chunk_id"]=int(src["chunk_id"])
    if bad=="title":src["title"]="另一标题"
    if bad=="off":src["end"]+=1
    if bad=="zero":src["start"]=-1
    if bad=="bool":src["end"]=True
    if bad=="start":src["start"]=0
    if bad=="text":src["text"]+="猜测"
    if bad=="cut":trace[3][2].clear()
    if bad=="missing":trace.pop()
    if bad=="hidden":trace[2][2].clear()
    if bad=="blind":trace[1][2].clear()
    if bad=="denied":trace[4][2].clear()
    if bad=="unknown":trace.append(("foreign",1,[]))
    if bad=="dupe":trace[0][2].extend(trace[0][2][:])
    if bad=="claims":ans["claims"][0]["item"]="other"
    if bad=="refs":ans["claims"][0]["refs"]=[2]
    if bad=="refbool":ans["claims"][0]["refs"]=[True]
    if bad=="slot":trace[0]=("ranked",3,[])
    if bad=="unbound":raw["events"]=[]
    if bad=="approval":trace[5][2].clear()
    if bad=="fake":src["polarity"]="other"
    if bad=="escape":ans["answer"]+="应当支持"
    if bad=="summary":ans["summary"]="确认可以。"
    if bad=="new":ans["sources"].append(src.copy())
    if bad=="actions":ans["steps"][0]["item"]="wrong"
    if bad=="malformed":ans["steps"][0]["round"]=False
    if bad=="length":ans["rounds"]=3
    if bad=="alert":ans["steps"][0]["tool"]="web"
    if bad=="memory":raw["memory"]={"matched":True}
    if bad=="stale":ans["missing"]=[src["item"]]
    with pytest.raises(ValueError):score.assess(raw,case,docs)


@pytest.mark.parametrize("caseid",["P001","P016","P031","P066"])
def test_wrong_direction_is_a_business_error(caseid):
    raw,case,docs=sample(caseid)
    answer=raw["output"]
    claim=case["claims"][0]
    claim["polarity"]="supports" if claim["polarity"]=="refutes" else "refutes"
    case["expected"]="facts" if claim["polarity"]=="supports" else "restriction"
    result=score.assess(raw,case,docs)
    assert not result["strict"] and not result["technical"]
    assert result["false_allow"]==(answer["reason"]=="facts")
    assert result["false_block"]==(answer["reason"]=="restriction")


@pytest.mark.parametrize("caseid",["P001","P016","P031","P066","P086"])
def test_loss_of_one_required_condition_fails_whole_task(caseid):
    raw,case,docs=sample(caseid)
    case["claims"][-1]["anchor"]="不曾出现的条件"
    result=score.assess(raw,case,docs)
    assert not result["strict"] and not result["technical"]
    assert result["hits"]==len(case["claims"])-1


@pytest.mark.parametrize("n",[1,2,3,6,11])
def test_binary_gain_and_rank(n):
    targets=[dict(ids=["a","other"]),dict(ids=["b"])]
    values=score.rank([str(i) for i in range(n-1)]+["a","other"],targets)
    assert values["positions"]==[n,None]
    assert values["recall"]==.5 and values["mrr"]==pytest.approx(1/n)
    assert values["ndcg"]==pytest.approx((1/math.log2(n+1))/(1+1/math.log2(3)))


@pytest.mark.parametrize("issue",["timeout","plan","cancelled","error","review"])
def test_fault_not_a_correct_abstention(issue):
    raw,case,docs=sample("P076")
    raw.update(state=issue,output=None)
    r=score.assess(raw,case,docs)
    assert not r["strict"] and r["technical"] and r["outcome"]=="failed"


@pytest.mark.parametrize("key",["P086","P088","P095"])
@pytest.mark.parametrize("name",["isolated","matched","forgotten","writes","mode"])
def test_memory_mismatch_is_hard_failure(key,name):
    raw,case,docs=sample(key)
    raw["memory"][name]=False
    with pytest.raises(ValueError):score.assess(raw,case,docs)
