"""SC-586 / TEST-586 · 在 LangGraph 和控制器真实派发点验证二次评分与发布隔离。"""
from concurrent.futures import ThreadPoolExecutor
import json
from threading import Event

import pytest

from knowledge.processor.query_process.exceptions import QueryProcessError
from knowledge.processor.query_process.nodes.rerank import RerankNode
from knowledge.services import passage_agent as subject, precision_review
from knowledge.test.query.test_individual_graph import A,B,ASK_A,ASK_B,Q,observed,step,TEXT
from knowledge.test.query.test_live_agent import reply
from knowledge.tools import reranker_utils


@pytest.fixture
def env(monkeypatch,isolated):
    svc,client,lab,queries,ranked=observed(monkeypatch,[A,B])
    client.plan=[step(1),step(2)]
    source={name:["产品外观和包装说明。","甲"*450+"\n"+TEXT[name][0]] for name in (A,B)}
    lab.catalog=lambda name,tool:source[name]
    data=dict(service=svc,client=client,lab=lab,queries=queries,ranked=ranked,raw=source,owners=[],short=[])
    def full(self,question,docs):
        ranked.append((question,tuple(x["content"] for x in docs)))
        return docs[:1],""
    def short(self,pairs):
        data["short"].append(pairs)
        return [1.]*len(pairs)
    def confirm(keys):
        data["owners"].append(keys)
        return set(keys)
    svc.confirm=confirm
    monkeypatch.setattr(RerankNode,"rank_task",full)
    monkeypatch.setattr(reranker_utils,"get_reranker_model",lambda:type("Local",(),dict(compute_score=short))())
    return data


@pytest.mark.parametrize("order",[[1,2],[2,1]])
@pytest.mark.parametrize("rev",[False,True])
@pytest.mark.parametrize("tags",[("一","二"),("１","２"),("1","2")])
def test_keep_planner_and_rescue_real_sources(env,order,rev,tags):
    """TEST-586 / SC-586 · 完整图先保留原计划、原片与授权，再追加本地短句评分，仍需独立复核。"""
    clauses=["第"+tags[0]+"款"+ASK_A,"第"+tags[1]+"款"+ASK_B]
    q="".join(clauses[::-1] if rev else clauses)
    env["client"].plan=[step(i) for i in order]
    audit=[]
    result=subject.query(env["service"],[A,B],q,audit=audit)
    assert len(env["short"])==2
    assert sorted(env["short"])==sorted([[[ASK_A,TEXT[A][0]]],[[ASK_B,TEXT[B][0]]]])
    assert sorted(env["queries"])==[s+" 手册 连接 HDMI" for s in sorted((A,B))]
    assert sorted(env["ranked"])==sorted((s+" 手册 连接 HDMI",tuple(env["raw"][s])) for s in (A,B))
    assert len(env["owners"])==3 and list(map(len,env["owners"]))==[2,2,4]
    assert env["lab"].calls["embedding"]==2 and result["rounds"]==0
    assert result["reason"]=="restriction" and not result["eligible"]
    assert [s["item"] for s in result["sources"]]==[A,B]
    assert [s["polarity"] for s in result["sources"]]==["refutes","supports"]
    assert len(audit)==2 and len(env["client"].sent)==3
    for i,s in enumerate(result["sources"]):
        item=(A,B)[i]
        assert s["text"]==TEXT[item][0]
        assert env["raw"][item][1][s["start"]:s["end"]]==s["text"]
    assert all(x["question"]==q for x in env["client"].sent)
    assert len(env["client"].review_prompts)==1


@pytest.mark.parametrize("q,plan",[
    ("两款分别有哪些 HDMI 接口？",[step(1),step(2)]),
    ("第一款允许 HDMI 输出吗？第二款能接收该输出吗？",[step(1),step(2)]),
    (Q,[step(1,[2]),step(2)]),(Q,[step(2,[1]),step(1)]),
    ("先关机，"+Q,[step(1),step(2)]),
])
def test_fallback_does_not_invent_a_passage(env,q,plan):
    env["client"].plan=plan
    for item in (A,B):env["raw"][item].reverse()
    result=subject.query(env["service"],[A,B],q)
    assert not env["short"] and len(env["owners"])==1
    sent=env["client"].sent.copy()
    env["client"].sent.clear()
    baseline=precision_review.query(env["service"],[A,B],q)
    assert result==baseline and env["client"].sent==sent


@pytest.mark.parametrize("plan",[
    [],[step(1)],[step(1),step(1)],[step(2),step(2)],[step(1,[2]),step(2,[1])],
    [step(1),step(2,[2])],[step(1),step(3)],[step(1),dict(step(2),terms="   ")],
    [step(1),dict(step(2),terms="test@example.org")],[step(1),dict(step(2),tool="web")],
])
def test_rejected_model_plan_still_fails_before_effects(env,plan):
    env["client"].plan=plan
    with pytest.raises(ValueError,match="plan_rejected"):
        subject.query(env["service"],[A,B],Q)
    assert not env["short"] and not env["owners"] and not env["queries"]


@pytest.mark.parametrize("failure",["owner_throw","owner_withdrawn","owner_extra","owner_added",
                                    "expire","bad_scores","stop","broken_rerank"])
def test_no_changed_or_unchecked_evidence_published(env,monkeypatch,failure):
    svc=env["service"]
    hits=[]
    audit=[]
    cancelled=Event()
    def confirm(keys):
        hits.append(list(keys))
        if failure=="owner_throw": raise RuntimeError("should not leak")
        if failure=="owner_extra": return set(keys)|{(B,"abc")}
        if failure=="owner_withdrawn" and len(hits)==3: return set(keys[1:])
        if failure=="owner_added" and len(hits)==1: return set(keys[1:])
        if failure=="stop":cancelled.set()
        return set(keys)
    svc.confirm=confirm
    if failure=="bad_scores":
        monkeypatch.setattr(reranker_utils,"get_reranker_model",lambda:None)
    if failure=="broken_rerank":
        monkeypatch.setattr(RerankNode,"rank_task",lambda self,q,rows:(rows[:1],"rerank_failed"))
    if failure=="expire":svc.confirm=lambda keys:(_ for _ in ()).throw(TimeoutError())
    with pytest.raises((QueryProcessError,ValueError,RuntimeError,TimeoutError,PermissionError)):
        subject.query(svc,[A,B],Q,cancelled=cancelled,audit=audit)
    assert not audit and not env["client"].review_prompts
    if failure in ("owner_extra","owner_throw","stop","expire","broken_rerank"):assert not env["short"]


def test_same_service_default_unchanged(env):
    svc=env["service"]
    for item in (A,B):env["raw"][item].reverse()
    with pytest.raises(TypeError):svc.agent_query([A,B],Q,passage=True)
    assert not env["client"].sent
    first=precision_review.query(svc,[A,B],Q)
    assert not env["short"]
    result=subject.query(svc,[A,B],Q)
    assert result==first and len(env["short"])==2
    last=precision_review.query(svc,[A,B],Q)
    assert result==last and len(env["short"])==2


def test_no_evidence_or_second_round_replay(env):
    env["service"].confirm=lambda _:set()
    result=subject.query(env["service"],[A,B],Q)
    assert not result["sources"] and not result["eligible"] and result["rounds"]<=2
    assert not env["short"] and len(env["client"].sent)<=12


def test_parallel_graphs_are_independent(env):
    expressions=[(ASK_A,ASK_B),(ASK_A.replace("录像","录音"),ASK_B.replace("一侧","一边"))]
    def ask(parts):
        return subject.query(env["service"],[A,B],"第一款"+parts[0]+"第二款"+parts[1])
    with ThreadPoolExecutor(max_workers=2) as executor:
        results=list(executor.map(ask,expressions))
    assert all(r["sources"] and not r["eligible"] for r in results)
    assert sorted(p[0][0] for p in env["short"])==sorted(t for pair in expressions for t in pair)


def test_audit_rejected_inputs_and_no_public_expansion(env):
    svc,client=env["service"],env["client"]
    with pytest.raises(TypeError):subject.query(svc,[A,B],Q,preferences={})
    with pytest.raises(ValueError,match="invalid_audit"):subject.query(svc,[A,B],Q,audit=[1])
    assert subject.query(svc,[A],"这台和另一台有什么不同？")["path"]=="clarify"
    assert subject.query(svc,[A],"你好")["path"]=="direct"
    assert not client.sent and not env["queries"]


@pytest.mark.parametrize("first,second",[("hyde","embedding"),("embedding","hyde"),("kg","embedding"),("hyde","kg")])
def test_other_channels_retain_previous_behavior(env,first,second):
    env["client"].plan=[step(1,tool=first),step(2,tool=second)]
    for item in (A,B):env["raw"][item].reverse()
    output=subject.query(env["service"],[A,B],Q)
    assert not env["short"] and len(env["owners"])==1
    assert [s["tool"] for s in output["steps"]]==[first,second]
    assert output["reason"]=="restriction"


def test_no_extra_scoring_during_replanning(env):
    svc=env["service"]
    def confirm(keys):
        return {p for p in keys if p[0]==A}
    svc.confirm=confirm
    # 保留 A 的证据，B 缺依据，检查控制器确实执行了后续轮次。
    original=env["client"].invoke
    def review(messages):
        data=json.loads(messages[-1].content)
        if "review" in data:
            env["client"].sent.append(data)
            assert [r["slot"] for r in data["review"]]==[1]
            return reply(dict(labels=[dict(id=data["review"][0]["id"],effect="block")]))
        return original(messages)
    env["client"].invoke=review
    result=subject.query(svc,[A,B],Q)
    assert 0<result["rounds"]<=2 and len(result["steps"])>2
    assert len(env["short"])==1 and not result["eligible"] and B in result["missing"]
