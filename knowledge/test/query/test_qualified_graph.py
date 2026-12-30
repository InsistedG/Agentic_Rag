"""SC-594 / TEST-594 · 原 LangGraph、原发布与隔离的模型/检索边界。"""
from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest

from knowledge.services import qualified_review as subject, passage_agent
from knowledge.test.query.test_clause_agent import answers
from knowledge.test.query.test_live_agent import A,B,step
from knowledge.test.query.test_live_constraints import simulated
from knowledge.test.query.test_precision_graph import pick_all,SYSTEM
from knowledge.test.query.test_qualified_source import T,Q,SECOND,HEADING


pytestmark=pytest.mark.usefixtures("isolated")
ASK=Q.removeprefix("这台控制器的")
STATEMENT="通常本地接收编号不能直接修改。"
SHORT="通常能直接修改本地接收编号吗？"


def joined(*lines):
    return "\n".join((HEADING,*lines))


@pytest.mark.parametrize("order",[(T,SECOND),(SECOND,T),(T,)])
@pytest.mark.parametrize("q",[ASK,"传输设置中，本地接收编号通常能否直接修改？"])
def test_real_restricted_answer_with_one_direct_quote(monkeypatch,order,q):
    """TEST-594 / SC-594 · 逐字回查发布、摘要和引用，旁证不产生结论或记忆写入。"""
    source=joined(*order)
    svc,client,lab=simulated(monkeypatch,{A:[source]},answers(*(["fact"]*len(order))),initial=lambda _:"supports")
    audit=[];trace=[]
    result=subject.query(svc,[A],q,audit=audit,observer=lambda *args:trace.append(args))
    assert result["reason"]=="restriction" and not result["missing"] and result["eligible"] is False
    assert "手册中有明确限制" in result["summary"] and result["answer"].count(T)==1
    assert SECOND not in result["answer"] and "一律" not in result["answer"]
    assert result["claims"]==[dict(item=A,status="refutes",refs=[1])]
    src,=result["sources"]
    assert src["item"]==A and src["polarity"]=="refutes" and src["channels"]==["embedding"]
    assert src["text"]==source[src["start"]:src["end"]]==T
    assert client.review_prompts==[SYSTEM] and result["usage"]["reserved"]==len(client.sent)<=12
    assert result["rounds"]==0 and lab.calls["embedding"]==1
    assert not any("standalone" in r for r in client.sent)
    assert [name for name,_,_ in trace][-2:]==["approved","published"]
    assert trace[-1][2]==[(src["chunk_id"],T)]
    assert len(audit)==len(order) and sum(r["check"]=="qualified" for r in audit)==1
    assert all("question" not in r and "text" not in r for r in audit)


@pytest.mark.parametrize("q,source",[
    (ASK,joined(T+"但授权后可以。")),(ASK,joined(T.replace("不能","并非不能"))),
    (ASK,joined(SECOND)),(ASK,joined(T.replace("直接","手动"))),(ASK,joined(T.replace("通常","一般"))),
    (ASK,joined(T.replace("本地","对端"))),(ASK,joined(T,"但维护后允许直接修改。")),
    (ASK,joined(T).replace("传输设置","网络设置")), (ASK,T),(ASK,joined("管理员模式下，"+T)),
    (Q,joined(T)),(ASK.replace("通常","一般情况下"),joined(T)),
    (SHORT,STATEMENT.replace("通常","可能")),(SHORT,STATEMENT.replace("不能","可以")),
])
def test_wrong_qualifier_or_unknown_subject_never_acquires_direction(monkeypatch,q,source):
    svc,client,_=simulated(monkeypatch,{A:[source]},lambda d:answers(*["fact" for c in d["review"]])(d),
                           initial=lambda _:"supports")
    r=subject.query(svc,[A],q)
    assert r["reason"]=="verification_rejected" and not r["sources"] and not r["eligible"]
    assert r["missing"]==[A] and len(client.review_prompts)==1


@pytest.mark.parametrize("sign",["supports","refutes"])
@pytest.mark.parametrize("vote",["allow","block","fact","unclear","outside"])
def test_model_effects_real_publisher(monkeypatch,sign,vote):
    svc,client,_=simulated(monkeypatch,{A:[STATEMENT]},answers(vote),initial=lambda _:sign)
    audit=[]
    r=subject.query(svc,[A],SHORT,audit=audit)
    accepts=vote=="block" or (sign=="supports" and vote=="fact")
    assert r["reason"]==("restriction" if accepts else "verification_rejected")
    assert bool(r["sources"])==accepts and not r["eligible"]
    assert client.review_prompts==[SYSTEM] and len(audit)==1
    if accepts:
        assert r["sources"][0]["polarity"]=="refutes" and STATEMENT in r["answer"]


@pytest.mark.parametrize("items",[[A,B],[B,A]])
@pytest.mark.parametrize("reverse",[False,True])
@pytest.mark.parametrize("prefix",[("一","二"),("1","2"),("１","２")])
def test_both_items_stay_independent(monkeypatch,items,reverse,prefix):
    src={A:[STATEMENT],B:["设备名称通常无法手动编辑。"]}
    asks={A:SHORT,B:"设备名称通常能否手动编辑？"}
    parts=["第"+tag+"款"+asks[item] for tag,item in zip(prefix,items,strict=True)]
    q="".join(parts[::-1] if reverse else parts)
    svc,client,lab=simulated(monkeypatch,src,answers("fact","fact"))
    pick_all(client)
    audit=[]
    r=subject.query(svc,items,q,audit=audit)
    assert r["reason"]=="restriction" and not r["eligible"] and not r["missing"]
    assert "不能证明整套" in r["summary"] and client.review_prompts==[SYSTEM]
    assert lab.calls["embedding"]==2 and len(client.sent)==r["usage"]["reserved"]==3
    assert [(c["item"],c["text"],c["polarity"]) for c in r["sources"]]==[(n,src[n][0],"refutes") for n in items]
    assert [a["id"] for a in audit]==[11,21] and all(a["check"]=="qualified" for a in audit)


@pytest.mark.parametrize("bad",["short","other","duplicate","malformed","late","before","plan","stale"])
def test_failure_paths_and_no_partial_audit(monkeypatch,bad):
    cancelled=Event()
    def vote(data):
        if bad=="late":cancelled.set()
        return answers(*({"short":[],"other":["allow","fact"],"malformed":["wrong"]}.get(bad,["fact"])))(data)
    svc,client,lab=simulated(monkeypatch,{A:[STATEMENT]},vote,initial=lambda _:"supports")
    if bad=="before":cancelled.set()
    if bad=="plan":client.plan=[step(2)]
    if bad=="duplicate":
        svc,client,lab=simulated(monkeypatch,{A:[STATEMENT]},
            dict(labels=[dict(id=11,effect="fact"),dict(id=11,effect="fact")]),initial=lambda _:"supports")
    if bad=="stale":
        from knowledge.services import qualified_rule
        resolve=qualified_rule.resolve
        def altered(query,grade,docs,request,version):
            clip=resolve(query,grade,docs,request,version)
            for key,doc in docs.items():docs[key]=doc.model_copy(update={"content":"变更后的手册。"})
            return clip
        monkeypatch.setattr(qualified_rule,"resolve",altered)
    audit=[]
    with pytest.raises((ValueError,RuntimeError,TimeoutError,PermissionError)):
        subject.query(svc,[A],SHORT,audit=audit,cancelled=cancelled)
    assert not audit and len(client.review_prompts)<=1
    if bad=="plan":assert not lab.calls["embedding"]


def test_previous_entry_and_payload_untouched(monkeypatch):
    svc,client,_=simulated(monkeypatch,{A:[STATEMENT]},answers("fact"),initial=lambda _:"supports")
    with pytest.raises(TypeError):svc.agent_query([A],SHORT,qualified=True)
    with pytest.raises(ValueError):subject.query(svc,[A],SHORT,audit=[{}])
    assert not client.sent
    before=passage_agent.query(svc,[A],SHORT)
    n=len(client.sent)
    after=subject.query(svc,[A],SHORT)
    last=passage_agent.query(svc,[A],SHORT)
    assert before==last and before["reason"]=="verification_rejected" and after["reason"]=="restriction"
    assert len(client.sent)==n*3 and client.sent[:n]==client.sent[n:2*n]==client.sent[2*n:]
    assert client.review_prompts==[SYSTEM]*3


def test_fallback_without_new_request(monkeypatch):
    svc,client,_=simulated(monkeypatch,{A:["每次待机至少90秒。"]},answers("fact"),initial=lambda _:"supports")
    assert subject.query(svc,[A],"你好")["path"]=="direct"
    assert subject.query(svc,[A],"这台和另一台有何区别？")["path"]=="clarify"
    assert not client.sent
    q="待机90秒能达到规定的最短时间吗？"
    assert subject.query(svc,[A],q)==passage_agent.query(svc,[A],q)


def test_concurrent_calls_do_not_transfer_refs(monkeypatch):
    svc,_,_=simulated(monkeypatch,{A:[STATEMENT],B:["通常本地接收编号可以直接修改。"]},answers("fact"),
                      initial=lambda _:"supports")
    def query(item):
        return subject.query(svc,[item],SHORT)
    with ThreadPoolExecutor(max_workers=2) as pool:
        first,second=list(pool.map(query,(A,B)))
    assert first["sources"][0]["item"]==A and first["reason"]=="restriction"
    assert not second["sources"] and second["reason"]=="verification_rejected"


@pytest.mark.parametrize("steps",[
    [step(1),step(2,[1])],[step(1,[2]),step(2)],
    [step(1,tool="hyde"),step(2)],[step(1),step(2,tool="kg")],
])
def test_dual_planner_must_confirm_independence(monkeypatch,steps):
    src={A:[STATEMENT],B:["设备名称通常无法手动编辑。"]}
    svc,client,_=simulated(monkeypatch,src,answers("fact","fact"))
    client.plan=steps
    pick_all(client)
    audit=[]
    q="第一款"+SHORT+"第二款设备名称通常能否手动编辑？"
    result=subject.query(svc,[A,B],q,audit=audit)
    assert result["reason"]=="verification_rejected" and not result["sources"]
    assert not result["eligible"] and not any(r["check"]=="qualified" for r in audit)
    assert len(client.review_prompts)==1
