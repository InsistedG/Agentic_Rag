"""SC-579 · 可见证据分层取证。只使用既有离线检索替身。"""
import json

import pytest

from knowledge.evaluation.individual_benchmark import blind
from knowledge.test import live_phase20_probe as probe
from knowledge.test.query.test_inference_retrieval import sample, A, B


pytestmark = pytest.mark.usefixtures("isolated")
Q = "第二款的 HDMI 接口能否输出？第一款的 HDMI 可以直接连接吗？"


@pytest.fixture
def trial(monkeypatch):
    svc,client,lab,case = sample(monkeypatch)
    svc.client = svc.hyde_client = svc.kg_client = None
    case["question"] = Q
    docs = {(item,case["gold"][i]):lab.catalog(item,"embedding")[0] for i,item in enumerate((A,B))}
    yield svc,lab,case,docs
    assert not client.sent and not lab.calls["kg_load"] and not lab.calls["hyde"]


def collect(trial, *, arm="split"):
    service,_,case,docs = trial
    return probe.retrieve(service,blind(case),arm,docs,docs)


@pytest.mark.parametrize("arm", ["split","whole"])
@pytest.mark.parametrize("reverse", [False,True])
def test_measure_stage_membership_only_after_retrieval(trial,monkeypatch,arm,reverse):
    """TEST-579 / SC-579 · 原片、融合、重排、归属、窗口逐项取证，工具不接收评分字段。"""
    svc,lab,case,docs = trial
    if reverse:
        case["question"]="第一款的 HDMI 可以直接连接吗？第二款的 HDMI 接口能否输出？"
    from knowledge.tools import embedding_utils
    encode = embedding_utils.generate_hybrid_embeddings
    seen=[]
    def capture(texts):
        seen.extend(texts)
        return encode(texts)
    monkeypatch.setattr(embedding_utils,"generate_hybrid_embeddings",capture)
    trace=collect(trial,arm=arm)
    assert trace["state"]=="ok" and lab.calls["embedding"]==2
    assert trace["ms"] < trace["budget_ms"] <= 25000
    parts = ("的 HDMI 可以直接连接吗？","的 HDMI 接口能否输出？") if arm=="split" else (case["question"],)*2
    assert seen==[item+" 手册 "+part for item,part in zip(case["items"],parts,strict=True)]
    row=probe.score(trace,case)
    assert len(row["slots"])==2
    for i,slot in enumerate(row["slots"],1):
        assert slot["slot"]==i and len(slot["signature"])==64
        assert slot["counts"]==[1,1,1,1,1,1] and slot["positions"]==[1,1,1,1,1,1]
    alternative=probe.score(trace,dict(case,phrases=["其他问题","其他内容"]))
    assert [d["positions"] for d in alternative["slots"]]==[[1,1,1,1,None,None]]*2
    absent=probe.score(trace,dict(case,gold=[],phrases=[]))
    assert [d["positions"] for d in absent["slots"]]==[[None]*6]*2
    assert all(a["signature"]==b["signature"]==c["signature"]
               for a,b,c in zip(row["slots"],alternative["slots"],absent["slots"],strict=True))
    serialized=json.dumps(row,ensure_ascii=False,allow_nan=False)
    assert not any(s in serialized for s in [Q,A,B,*docs.values(),*case["gold"],*case["phrases"]])


@pytest.mark.parametrize("name",["client","kg_client","hyde_client"])
def test_no_generation_even_if_accidentally_supplied(trial,name):
    setattr(trial[0],name,object())
    assert collect(trial)["state"]=="blocked" and not trial[1].calls["embedding"]


@pytest.mark.parametrize("key",["id","gold","expected","reference","directions","phrases","arm","extra"])
def test_request_rejects_any_evaluation_payload(trial,key):
    svc,lab,case,docs = trial
    trace=probe.retrieve(svc,{**blind(case),key:"invalid"},"whole",docs,docs)
    assert trace["state"]=="blocked" and not lab.calls["embedding"]


@pytest.mark.parametrize("arm",["common","extra",None,"",1,True])
def test_wrong_branch(trial,arm):
    assert collect(trial,arm=arm)["state"]=="blocked" and not trial[1].calls["embedding"]


@pytest.mark.parametrize("item",[A,B])
@pytest.mark.parametrize("fault",["missing","other_text","unsafe","unowned","empty","timeout","network"])
def test_single_slot_failure_not_partial_success(trial,item,fault):
    svc,lab,case,docs = trial
    original = lab.catalog
    key = next(k for k in docs if k[0]==item)
    def catalog(name,channel):
        if name==item:
            if fault=="empty": return []
            if fault=="network": raise RuntimeError("internal error")
            if fault=="timeout": raise TimeoutError("internal error")
            if fault=="unsafe": return ["https://example.invalid/private"]
        return original(name,channel)
    lab.catalog=catalog
    if fault=="missing": del docs[key]
    if fault=="other_text": docs[key]="不一致"
    if fault=="unowned": svc.confirm=lambda keys:set(keys)-{key}
    if fault=="unsafe":
        t=catalog(item,"embedding")[0]
        docs[item,str(lab.entry(item,t)["chunk_id"])]=t
    trace=collect(trial)
    assert trace["state"] in ("retrieval","ranking","ownership","window","timeout")
    assert trace["slots"]==[] and "internal error" not in str(trace)
    assert probe.score(trace,case)["slots"]==[]


@pytest.mark.parametrize("name", ["corrupt_content","wrong_slot","unknown","empty","wrong_text","reused_ref"])
def test_untrusted_projection(trial,monkeypatch,name):
    from knowledge.test.live_phase13_retrieval import _Inspect
    original = _Inspect._select
    def drift(self,*args):
        result=original(self,*args)
        row,origin=self.focused[-1]
        if name=="corrupt_content": row["text"]=origin["text"]="伪造的 HDMI 证据。"
        if name=="wrong_slot": row["slot"]=1
        if name=="unknown": origin["chunk_id"]="99999"
        if name=="empty": self.focused=[]
        if name=="wrong_text": origin["text"]="不一致。"
        if name=="reused_ref": row["ref"]=1
        return result
    monkeypatch.setattr(_Inspect,"_select",drift)
    trace=collect(trial)
    assert trace["state"]=="window" and not trace["slots"]


def test_filter_non_owned_with_consistent_live_confirmation(trial):
    svc,lab,case,docs=trial
    outer=docs.copy()
    original=lab.catalog
    text="HDMI 仅供参考，请勿直接连接。"
    lab.catalog=lambda item,tool:original(item,tool)+[text]
    for item in case["items"]:
        outer[item,str(lab.entry(item,text)["chunk_id"])]=text
    svc.confirm=lambda keys:set(keys)&docs.keys()
    row=probe.score(probe.retrieve(svc,blind(case),"split",docs,outer),case)
    assert row["state"]=="ok"
    assert [s["counts"] for s in row["slots"]]==[[2,2,2,1,1,1]]*2
    assert all(s["positions"][-2:]==[1,1] for s in row["slots"])


def test_expiry_after_projection(trial,monkeypatch):
    from knowledge.test.live_phase13_retrieval import _Inspect
    original=_Inspect._select
    def expire(self,*args):
        result=original(self,*args)
        self.graph.run.authority.clock=lambda:self.graph.run.request.deadline
        return result
    monkeypatch.setattr(_Inspect,"_select",expire)
    trace=collect(trial)
    assert trace["state"]=="timeout" and not trace["slots"]


@pytest.mark.parametrize("view",["base","focused"])
@pytest.mark.parametrize("fault",["suffix","title","dropped"])
def test_incomplete_or_untraceable_window(trial,monkeypatch,view,fault):
    svc,lab,case,docs=trial
    content="本接口不支持外接输入。\n只能提供本机输出。"
    old=lab.catalog
    lab.catalog=lambda name,tool:[content] if name==B else old(name,tool)
    docs[B,str(lab.entry(B,content)["chunk_id"])]=content
    original=probe._Inspect._select
    def drift(self,*args):
        result=original(self,*args)
        window=getattr(self,view)
        row,origin=window[-2]
        if fault=="suffix":
            assert row["text"].startswith("本接口不")
            row["text"]=origin["text"]=row["text"][4:]
        if fault=="title": origin["title"]="伪造来源"
        if fault=="dropped": window.pop()
        return result
    monkeypatch.setattr(probe._Inspect,"_select",drift)
    assert collect(trial)["state"]=="window"


@pytest.mark.parametrize("change", ["question","items","role","digest"])
def test_score_binds_original_question_items_and_arm(trial,change):
    trace=collect(trial)
    case=trial[2].copy()
    assert trace["state"]=="ok"
    if change=="question": case["question"]=Q.replace("能否","是否")
    if change=="items": case["items"]=case["items"][::-1]
    if change=="role": trace["arm"]="whole"
    if change=="digest": trace["input_digest"]="0"*64
    with pytest.raises(ValueError):
        probe.score(trace,case)


@pytest.mark.parametrize("arm",["common","whole","split"])
def test_common_one_slot_only(trial,arm):
    svc,lab,case,docs=trial
    case.update(question="HDMI 能连接吗？",items=[A],gold=case["gold"][:1],phrases=case["phrases"][:1])
    result=probe.score(collect(trial,arm=arm),case)
    if arm=="common":
        assert result["state"]=="ok" and result["slots"][0]["positions"]==[1]*6
        assert lab.calls["embedding"]==1
    else:
        assert result["state"]=="blocked" and not lab.calls["embedding"]


@pytest.mark.parametrize("fault", ["skipped","invalid","order","rank_failure"])
def test_stage_count_and_order_fail_closed(trial,monkeypatch,fault):
    perform=probe.LiveRun.perform
    def change(self,*args):
        row=perform(self,*args)
        if fault=="skipped":
            candidate=row.candidates[0].model_copy(update={"rank":2})
            return row.model_copy(update={"candidates":(candidate,)})
        if fault=="invalid":
            return row.model_copy(update={"counts":dict(row.counts,invalid=1)})
        return row
    rank=probe.AgentGraph.rank
    def rerank(self,*args):
        result=rank(self,*args)
        if fault=="rank_failure":
            result["rankings"]["g1"]["reason"]="unavailable"
        if fault=="order":
            result["rankings"]["g1"]["fused"][0]["key"]=result["rankings"]["g2"]["fused"][0]["key"]
        return result
    monkeypatch.setattr(probe.LiveRun,"perform",change)
    monkeypatch.setattr(probe.AgentGraph,"rank",rerank)
    trace=collect(trial)
    assert trace["state"]==("retrieval" if fault in ("skipped","invalid") else "ranking")
    assert trace["slots"]==[]


@pytest.mark.parametrize("fault",["empty","id","mismatch","null","missing","role"])
def test_bad_target_never_counts_as_success(trial,fault):
    trace=collect(trial)
    case=trial[2]
    if fault=="empty": case["phrases"][0]=""
    if fault=="id": case["gold"][1]=""
    if fault=="mismatch": case["phrases"].pop()
    if fault=="null": case["gold"][0]=None
    if fault=="missing": case["gold"]=[]
    with pytest.raises(ValueError):
        probe.score(trace,case,arm="whole" if fault=="role" else "split")
