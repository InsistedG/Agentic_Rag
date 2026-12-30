"""SC-583 / TEST-583 · 首批后的独立性复审。首批本身保持只读。"""
from itertools import product
from types import SimpleNamespace

import pytest

from knowledge.evaluation import individual_benchmark as bench
from knowledge.processor.query_process.agent.planning import Plan, Step
from knowledge.services import independent_manual as guard, individual_query as frozen
from knowledge.services.live_agent import prepare
from knowledge.test.query.test_individual_graph import A,B,ASK_A,ASK_B,observed,step


@pytest.mark.parametrize("prefix,object_",product(
    ("该","此","其","那一","这一","这种","所述","前述","上款的","上述","相同的","前面提到的"),
    ("输出","输入","电压","线缆","接 口","端口","电源","信号","协议")
))
@pytest.mark.parametrize("reverse",[False,True])
def test_ambiguous_reference_falls_back(prefix,object_,reverse):
    """TEST-583 / SC-583 · 不论哪个分句先写，指代或省略的依赖均回到完整问题。"""
    clauses=["第一款输出什么电压？","第二款能直接接收"+prefix+object_+"吗？"]
    q="".join(reversed(clauses) if reverse else clauses)
    assert guard.split_questions(q) is None


@pytest.mark.parametrize("question",[
    "第一款输出什么电压？第二款是否与其兼容？",
    "第一款的端口输出电压是多少？第二款能用该 端 口供电吗？",
    "第一款是什么接口？第二款能用那条线吗？",
    "第一款输出什么信号？第二款可以接收以上信号吗？",
    "第一款输出什么信号？第二款能直接接收前一个输出吗？",
    "第一款输出的电压是多少？第二款可以按这个值设置吗？",
    "第一款输出什么信号？第二款能接收刚才的信号吗？",
    "第一款支持什么电压？第二款的要求和前款一致吗？",
    "第一款输出什么信号？第二款能接收该输出吗？",
    "第一款能输出视频吗？第二款可以接收其视频吗？",
])
def test_reference_does_not_enter_a_plan(question):
    assert guard.split_questions(question) is None


def make_plan(intent):
    return Plan(version=1,steps=tuple(Step(key=g.key,goal=g.key,tool="embedding") for g in intent.goals))


def test_original_frozen_cases_retain_exact_terms():
    svc=SimpleNamespace(catalog=bench.inference_cases.catalog())
    paired=0
    for c in bench.cases().values():
        q=c["question"]
        assert guard.split_questions(q)==frozen.split_questions(q)
        intent=prepare(svc,c["items"],q,lambda _:None)
        plan=make_plan(intent)
        updated=guard.bind(intent,plan,6)
        assert updated==frozen.bind(intent,plan,6)
        paired+=updated is not intent
    assert paired==18


@pytest.mark.parametrize("second",["该输出","这一电压","那条线","该输入","此设备","前述信号"])
def test_explicit_plan_guard_still_rejects_bad_dag(second):
    svc=SimpleNamespace(catalog=(A,B))
    q=f"第一款支持哪些接口？第二款可以使用{second}吗？"
    intent=prepare(svc,[A,B],q,lambda _:None)
    plan=make_plan(intent)
    assert guard.bind(intent,plan,6) is intent
    with pytest.raises(ValueError):
        guard.bind(intent,plan.model_copy(update={"steps":plan.steps[:1]}),6)


@pytest.mark.parametrize("second",["该输出","其视频","这一电压","上款的信号","那一接口"])
def test_live_question_uses_original_graph_for_ambiguous_reference(monkeypatch,isolated,second):
    svc,client,lab,queries,ranked=observed(monkeypatch,[A,B])
    q=f"第一款能输出 HDMI 吗？第二款支持{second}吗？"
    client.plan=[step(1),step(2)]
    guard.query(svc,[A,B],q)
    assert sorted(queries)==sorted(item+" 手册 连接 HDMI" for item in (A,B))
    assert len(ranked)==lab.calls["embedding"]==2
    assert all(r["question"]==q for r in client.sent)


@pytest.mark.parametrize("second",[ASK_B,"端口应该怎样接线？","该怎么打开 HDMI？","可以使用其他配件吗？"])
def test_independent_calls_stay_available(monkeypatch,isolated,second):
    svc,client,lab,queries,_=observed(monkeypatch,[A,B])
    client.plan=[step(2),step(1)]
    q="第一款"+ASK_A+"第二款"+second
    guard.query(svc,[A,B],q)
    assert sorted(queries)==sorted([A+" 手册 "+ASK_A,B+" 手册 "+second])
    assert lab.calls["embedding"]==2
