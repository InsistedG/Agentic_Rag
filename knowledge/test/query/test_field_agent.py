"""SPEC-156 · TEST-550 / SC-550。真实手册编排，替换网络、模型和存储，不持久化。"""
import inspect
from threading import Event

import pytest

from knowledge.services.field_review import query
from knowledge.test.query.test_clause_agent import answers
from knowledge.test.query.test_live_agent import A,B,API,BODY,ORIGIN,app_with
from knowledge.test.query.test_live_constraints import simulated

CASES=[
    ("客户端必须安装在哪个盘符？","使用前必须安装客户端。","fact","verification_rejected"),
    ("客户端必须安装在哪个盘符？","客户端必须安装在系统盘。","fact","facts"),
    ("显示器输入电压是多少？","显示器输出电压为12V。","fact","verification_rejected"),
    ("输出电流是多少？","输出电流为 500 mA。","fact","facts"),
    ("待机时间是多少？","待机电流为 8mA。","fact","verification_rejected"),
    ("短按导航键能切换频道吗？","短按导航键可以切换频道，长按导航键不能切换频道。","fact","facts"),
    ("每款设备都支持扫描吗？","所有设备均支持扫描。","fact","facts"),
    ("每款设备都支持扫描吗？","仅部分设备支持扫描。","fact","restriction"),
    ("用0.5A档检测8秒合规吗？","在500mA档，检测时间不能超过7秒。","allow","restriction"),
    ("用0.5A档检测7秒合规吗？","在500mA档，检测时间不能超过7秒。","fact","facts"),
    ("用0.5A档检测7秒合规吗？","在500mA档，检测时间不能超过7秒。","block","verification_rejected"),
    ("用1A档检测11秒合规吗？","在500mA档，检测时间不能超过7秒。","block","verification_rejected"),
    ("应该怎么清洁屏幕？","建议使用干布清洁屏幕。","fact","facts"),
    ("设备有哪些视频输出接口？","视频输出接口包括 HDMI 和 DP。","fact","facts"),
]


@pytest.mark.parametrize("q,t,vote,reason",CASES)
def test_verified_sources_reach_publication(isolated,monkeypatch,q,t,vote,reason):
    svc,client,_=simulated(monkeypatch,{A:[t]},answers(vote),initial=lambda t:"supports")
    audit,progress,trace=[],[],[]
    result=query(svc,[A],q,audit=audit,progress=progress.append,observer=lambda *args:trace.append(args))
    assert result["reason"]==reason and result["eligible"] is (reason=="facts")
    assert len(client.sent)==result["usage"]["reserved"]<=12 and result["rounds"]<=2 and len(result["steps"])<=6
    assert len(client.review_prompts)==1 and len(audit)==1 and "audit" not in result
    assert "逐项核验原文" in progress and "复核独立条目" not in progress and trace[-1][0]=="published"
    if reason=="verification_rejected":
        assert result["missing"]==[A] and result["sources"]==[] and t not in result["answer"]
    else:
        src,=result["sources"]
        assert src["item"]==A and src["text"]==t[src["start"]:src["end"]]==t
        assert src["polarity"]==audit[0]["final"]==("refutes" if reason=="restriction" else "supports")
        assert result["claims"][0]["refs"]==[1] and t in result["answer"]


@pytest.mark.parametrize("inverse",[False,True])
def test_dual_with_one_missing_field(isolated,monkeypatch,inverse):
    a="HDMI 接口位于主机背面。"
    b="HDMI 接口支持传输音频。"
    sources={A:[a],B:[b]}
    items=[B,A] if inverse else [A,B]
    service,client,_=simulated(monkeypatch,sources,answers("fact","fact"))
    audit=[]
    r=query(service,items,"两款的 HDMI 接口分别在哪里？",audit=audit)
    assert r["missing"]==[B] and not r["eligible"]
    assert r["reason"]=="verification_rejected" and "不能证明整套" in r["summary"]
    assert r["sources"][0]["item"]==A and r["sources"][0]["text"]==a
    assert b not in r["answer"] and len(r["sources"])==1
    assert [s["final"] for s in audit]==["supports" if name==A else "unknown" for name in items]
    assert len(client.sent)==3 and len(client.review_prompts)==1


def test_two_distinct_conditions_preserve_block(isolated,monkeypatch):
    data={A:["短按HDMI键允许开始录音。"],B:["HDMI 不能传输图像。"]}
    svc,client,_=simulated(monkeypatch,data,answers("fact","block"))
    r=query(svc,[A,B],"第二款能用HDMI传输图像吗？第一款短按HDMI键能开始录音吗？")
    assert r["reason"]=="restriction" and not r["eligible"] and not r["missing"]
    assert [s["polarity"] for s in r["sources"]]==["supports","refutes"]
    assert "不能证明整套" in r["summary"] and len(client.review_prompts)==1


@pytest.mark.parametrize("early",[True,False])
def test_cancelled_before_publication(monkeypatch,isolated,early):
    stop=Event()
    if early:
        stop.set()
    def reply(data):
        stop.set()
        return answers("fact")(data)
    service,client,_=simulated(monkeypatch,{A:["HDMI 接口位于背面。"]},reply)
    audit=[]
    with pytest.raises((RuntimeError,TimeoutError,ValueError,PermissionError)):
        query(service,[A],"HDMI 接口在哪里？",audit=audit,cancelled=stop)
    assert not audit and len(client.review_prompts)==int(not early)


def test_unowned_chunks_never_reach_model(monkeypatch,isolated):
    svc,client,_=simulated(monkeypatch,{A:["HDMI 接口位于背面。"]},answers("fact"))
    svc.confirm=lambda _:set()
    audit=[]
    r=query(svc,[A],"HDMI 接口在哪里？",audit=audit)
    assert r["missing"]==[A] and not r["eligible"] and not r["sources"]
    assert not audit and not client.review_prompts


@pytest.mark.parametrize("reply",[dict(labels=[]),dict(labels=[dict(id=12,effect="fact")]),dict(labels=[dict(id=11,effect="ok")])])
def test_invalid_vote_is_technical_failure(monkeypatch,isolated,reply):
    svc,client,_=simulated(monkeypatch,{A:["HDMI 接口位于背面。"]},reply)
    audit=[]
    with pytest.raises(ValueError,match="invalid_review"):
        query(svc,[A],"HDMI 接口在哪里？",audit=audit)
    assert not audit and len(client.review_prompts)==1


def test_no_option_or_preference_added(monkeypatch,isolated):
    svc,client,_=simulated(monkeypatch,{A:["HDMI 接口位于背面。"]},answers("fact"))
    with app_with(svc) as app:
        assert app.post(API,json={**BODY,"field":True},headers=ORIGIN).status_code==400
    with pytest.raises(TypeError):
        svc.agent_query([A],"HDMI 接口在哪里？",field=True)
    for value in (1,True,"",{},[{}]):
        with pytest.raises(ValueError,match="invalid_audit"):
            query(svc,[A],"HDMI 接口在哪里？",audit=value)
    for q in ("你好","比较两款的接口"):
        result=query(svc,[A],q)
        assert result["path"] in ("direct","clarify") and not result["eligible"]
    assert "preferences" not in inspect.signature(query).parameters and not client.sent
