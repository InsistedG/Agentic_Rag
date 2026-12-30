"""SC-577 · 真实执行图，只替换依赖边界。"""
from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest

from knowledge.processor.query_process.exceptions import QueryProcessError
from knowledge.services import individual_query as subject, precision_review
from knowledge.test.query.test_live_agent import A, B, step
from knowledge.test.query.test_live_constraints import simulated
from knowledge.test.query.test_clause_agent import answers


ASK_A = "外接 HDMI 设备时允许录像吗？"
ASK_B = "的 HDMI 输出端子在哪一侧？"
Q = "第一款" + ASK_A + "第二款" + ASK_B
TEXT = {A:["外接 HDMI 设备时不能录像。"], B:["HDMI 输出端子位于背面。"]}


def observed(monkeypatch, items):
    from knowledge.tools import embedding_utils
    from knowledge.processor.query_process.nodes.rerank import RerankNode

    svc, client, lab = simulated(monkeypatch, TEXT, answers(*["block" if i==A else "fact" for i in items]))
    queries, ranked = [], []
    encode, score = embedding_utils.generate_hybrid_embeddings, RerankNode.rank_task
    def capture(texts):
        queries.extend(texts)
        return encode(texts)
    def rank(self, question, docs):
        ranked.append((question, tuple(r["item_name"] for r in docs)))
        return score(self, question, docs)
    monkeypatch.setattr(embedding_utils, "generate_hybrid_embeddings", capture)
    monkeypatch.setattr(RerankNode, "rank_task", rank)
    return svc,client,lab,queries,ranked


@pytest.mark.parametrize("items", [[A,B],[B,A]])
@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("plan_order", [[1,2],[2,1]])
def test_complete_plan_then_bind_correct_slot(monkeypatch, isolated, items, reverse, plan_order):
    """TEST-577 / SC-577 · 两个实际检索向量与重排问题均为对应商品的原分问。"""
    svc,client,lab,queries,ranked = observed(monkeypatch, items)
    parts = [prefix + (ASK_A if item==A else ASK_B) for prefix,item in zip(("第一款","第二款"),items,strict=True)]
    q = "".join(reversed(parts) if reverse else parts)
    client.plan = [step(i) for i in plan_order]
    audit = []
    result = subject.query(svc, items, q, audit=audit)
    expected = {A:A+" 手册 "+ASK_A,B:B+" 手册 "+ASK_B}
    assert sorted(queries) == sorted(expected.values())
    assert sorted(ranked) == sorted((v,(k,)) for k,v in expected.items())
    assert [r["item"] for r in result["sources"]] == items
    assert [r["polarity"] for r in result["sources"]] == ["refutes" if item==A else "supports" for item in items]
    assert [r["id"] for r in audit] == [11,21]
    assert all(d["question"] == q and d["products"] == items for d in client.sent)
    assert len(client.sent) == result["usage"]["reserved"] == 3
    assert len(client.review_prompts) == 1 and lab.calls["embedding"] == len(result["steps"]) == 2
    assert not result["eligible"] and result["reason"] == "restriction" and not result["missing"]


@pytest.mark.parametrize("q,plan", [
    ("两款分别支持 HDMI 输入吗？", [step(1),step(2)]),
    ("第一款可以输出 HDMI 吗？第二款能接它的输出吗？", [step(1),step(2)]),
    (Q, [step(1,[2]),step(2)]), (Q,[step(2,[1]),step(1)]),
    ("室内操作时，"+Q,[step(2),step(1)]),
])
def test_original_terms_for_dependent_or_shared(monkeypatch, isolated, q, plan):
    svc,client,_,queries,_ = observed(monkeypatch,[A,B])
    client.plan = plan
    result = subject.query(svc,[A,B],q)
    assert sorted(queries) == sorted(item+" 手册 连接 HDMI" for item in [A,B])
    sent = client.sent.copy()
    client.sent.clear()
    previous = precision_review.query(svc,[A,B],q)
    assert result == previous and client.sent == sent and not result["eligible"]


@pytest.mark.parametrize("plan", [
    [], [step(1)], [step(1),step(1)], [step(2),step(2)], [step(1,[2]),step(2,[1])],
    [step(1),step(2,[2])], [step(1),step(3)], [step(1),dict(step(2),terms="   ")],
    [step(1),dict(step(2),terms="test@example.org")], [step(1),dict(step(2),tool="web")],
])
def test_model_plan_still_must_pass(monkeypatch, isolated, plan):
    svc,client,lab,queries,_ = observed(monkeypatch,[A,B])
    client.plan = plan
    with pytest.raises(ValueError, match="plan_rejected"):
        subject.query(svc,[A,B],Q)
    assert len(client.sent) == 1 and not queries and not lab.calls["embedding"]


@pytest.mark.parametrize("when", ["start","after_plan","selection","review"])
def test_cancel_has_no_released_result(monkeypatch, isolated, when):
    svc,client,lab,queries,_ = observed(monkeypatch,[A,B])
    event = Event()
    if when == "start":
        event.set()
    original = client.invoke
    def stop(messages):
        packet = original(messages)
        if len(client.sent) == {"start":0,"after_plan":1,"selection":2,"review":3}[when]:
            event.set()
        return packet
    client.invoke = stop
    audit = []
    with pytest.raises(QueryProcessError if when=="after_plan" else (RuntimeError,TimeoutError,ValueError,PermissionError)):
        subject.query(svc,[A,B],Q,audit=audit,cancelled=event)
    assert not audit and event.is_set()
    if when in ("start","after_plan"):
        assert not queries and not lab.calls["embedding"]


def test_no_promotion_no_new_public_options(monkeypatch,isolated):
    svc,client,_,_,_ = observed(monkeypatch,[A,B])
    with pytest.raises(TypeError):
        svc.agent_query([A,B],Q,individual=True)
    for extra in (dict(preferences={}),dict(rules=()),dict(force=True)):
        with pytest.raises(TypeError):
            subject.query(svc,[A,B],Q,**extra)
    for invalid in (1,[None],{}):
        with pytest.raises(ValueError,match="invalid_audit"):
            subject.query(svc,[A,B],Q,audit=invalid)
    for items,q in (([A,A],Q),([A,B],Q+" a@example.org"),(["unknown",B],Q)):
        with pytest.raises(ValueError,match="invalid_query"):
            subject.query(svc,items,q)
    assert subject.query(svc,[A],"这台和另一台相比有什么差异？")["path"]=="clarify"
    assert subject.query(svc,[A],"你好")["path"]=="direct"
    assert not client.sent


def test_ownership_withdrawal(isolated, monkeypatch):
    svc,client,_ = simulated(monkeypatch, TEXT, answers())
    svc.confirm = lambda _:set()
    answer = subject.query(svc,[A,B],Q)
    assert not answer["eligible"] and not answer["sources"] and answer["missing"] == [A,B]
    assert len(client.sent)<=12 and len(answer["steps"])<=6 and answer["rounds"]<=2 and not client.review_prompts


def test_concurrent_requests_do_not_share_questions(isolated,monkeypatch):
    svc,_,_,queries,_ = observed(monkeypatch,[A,B])
    first,second = Q,Q.replace("外接","未外接")
    with ThreadPoolExecutor(max_workers=2) as pool:
        replies = list(pool.map(lambda q:subject.query(svc,[A,B],q), (first,second)))
    assert all(r["reason"]=="restriction" and not r["eligible"] for r in replies)
    assert sorted(queries) == sorted([A+" 手册 "+ASK_A, A+" 手册 未"+ASK_A, *[B+" 手册 "+ASK_B]*2])


def approved(q=Q):
    from types import SimpleNamespace
    from knowledge.services.live_agent import prepare
    from knowledge.processor.query_process.agent.planning import Plan, Step
    intent = prepare(SimpleNamespace(catalog=[A,B]), [A,B], q, lambda _:None)
    assert not isinstance(intent,dict)
    plan = Plan(version=1,steps=tuple(Step(key=g.key,goal=g.key,tool="embedding") for g in intent.goals))
    return intent,plan


@pytest.mark.parametrize("case",["kg","hyde","global","local","dependent"])
def test_no_other_tools_or_condition_rewritten(case):
    intent,plan = approved()
    a,b = intent.goals
    s,t = plan.steps
    if case in ("kg","hyde"):
        plan=plan.model_copy(update={"steps":(s,t.model_copy(update={"tool":case}))})
    if case=="global":
        intent=intent.model_copy(update={"conditions":("室内",)})
    if case=="local":
        intent=intent.model_copy(update={"goals":(a,b.model_copy(update={"condition":"开机"}))})
    if case=="dependent":
        plan=plan.model_copy(update={"steps":(s,t.model_copy(update={"after":("g1",)}))})
    assert subject.bind(intent,plan,6) is intent


@pytest.mark.parametrize("limit", [0,1,-1,False,1.0])
def test_budget_before_rewrite(limit):
    intent,plan = approved()
    with pytest.raises(ValueError):
        subject.bind(intent,plan,limit)


def test_binding_has_no_effect_on_inputs():
    intent,plan = approved()
    original = intent.model_dump(),plan.model_dump()
    revised = subject.bind(intent,plan,2)
    assert revised is not intent and (intent.model_dump(),plan.model_dump()) == original
    assert revised.question == Q and revised.items == (A,B)
    assert [g.attribute for g in revised.goals] == ["手册 "+ASK_A,"手册 "+ASK_B]
    assert subject.bind(revised,plan,2) == revised
    swapped = intent.model_copy(update={"goals":intent.goals[::-1]})
    with pytest.raises(ValueError,match="inconsistent_slot"):
        subject.bind(swapped,plan,2)


@pytest.mark.parametrize("model", [B,"B5-440","b5-440","Ｂ５－４４０","B3-241H"])
def test_explicit_model_could_change_the_referent(model):
    intent,plan = approved("第一款"+model+"的 HDMI 输入如何调节？第二款"+ASK_B)
    assert subject.bind(intent,plan,2) is intent


@pytest.mark.parametrize("generation",["Gen 2","gen2","GEN２"])
def test_usb_generation_is_not_a_model(generation):
    intent,plan = approved("第一款怎么外接电源？第二款的 USB-C 3.2 "+generation+" 接口数量是多少？")
    name = "测试平板 F6-721 Gen2"
    new = intent.model_copy(update={
        "goals":(intent.goals[0],intent.goals[1].model_copy(update={"item":name})),
        "entities":(intent.entities[0],intent.entities[1].model_copy(update={"name":name,"mention":name})),
    })
    revised = subject.bind(new,plan,2)
    assert revised is not new and revised.goals[1].attribute == "手册 的 USB-C 3.2 "+generation+" 接口数量是多少？"
