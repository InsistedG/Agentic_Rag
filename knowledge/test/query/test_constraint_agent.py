"""SPEC-154 · 实际 LiveGraph，替换检索依赖和模型应答。"""
import inspect
from threading import Event

import pytest

from knowledge.services.constraint_review import query
from knowledge.test.query.test_live_agent import A,B,ORIGIN,API,app_with
from knowledge.test.query.test_live_constraints import simulated


def allow(payload):
    return dict(labels=[dict(id=row["id"],effect="allow") for row in reversed(payload["review"])])


@pytest.mark.parametrize("q,text,reason,rule",[
    ("所有版本是否都支持 HDMI 录制？","仅部分版本支持 HDMI 录制。","restriction","subset"),
    ("HDMI 能连续运行2分钟吗？","HDMI 运行时间不能超过100秒。","restriction","beyond"),
    ("HDMI 能连续运行100秒吗？","HDMI 运行时间不能超过100秒。","facts","within"),
    ("HDMI 设备是否可以输入视频？","HDMI 不支持输入视频。","restriction","prohibition"),
    ("在便携模式下 HDMI 能用吗？","桌面模式下 HDMI 可以使用。","verification_rejected","condition"),
    ("通过 HDMI 可以录制视频吗？","支持通过 HDMI 录制音频。","verification_rejected","topic"),
])
def test_full_path(isolated,monkeypatch,q,text,reason,rule):
    """TEST-532 / SC-532 · 真实选证、复核、重建 Manifest 和核验后发布。"""
    service,client,_=simulated(monkeypatch,{A:[text]},allow)
    audit,steps,trace=[],[],[]
    answer=query(service,[A],q,audit=audit,progress=steps.append,observer=lambda *a:trace.append(a))
    assert answer["reason"]==reason
    assert answer["eligible"] is (reason=="facts")
    assert len(client.review_prompts)==1 and len(client.sent)==answer["usage"]["reserved"]<=12
    assert "逐项核验原文" in steps and trace[-1][0]=="published"
    assert audit[0]["rule"]==rule and "audit" not in answer
    if reason=="verification_rejected":
        assert not answer["sources"] and answer["missing"]==[A]
    else:
        source,=answer["sources"]
        assert source["polarity"]==("refutes" if reason=="restriction" else "supports")
        assert text[source["start"]:source["end"]]==source["text"]==text
        assert answer["claims"][0]["refs"]==[1]


def test_paired_path(isolated,monkeypatch):
    """TEST-532 / SC-532 · 一个批次两槽，单款修正不允许组合推断。"""
    text="HDMI 运行时间不能超过60秒。"
    service,client,_=simulated(monkeypatch,{A:[text],B:[text]},allow)
    audit=[]
    answer=query(service,[A,B],"第二款 HDMI 能运行61秒吗？第一款 HDMI 能运行1分钟吗？",audit=audit)
    assert len(client.sent)==3 and answer["reason"]=="restriction"
    assert [s["polarity"] for s in answer["sources"]]==["supports","refutes"]
    assert [s["item"] for s in answer["sources"]]==[A,B]
    assert [r["id"] for r in audit]==[11,21]
    assert "不能证明整套" in answer["summary"] and not answer["eligible"]


@pytest.mark.parametrize("q,path",[("比较两款的接口","clarify"),("你好","direct")])
def test_local_answer(isolated,monkeypatch,q,path):
    """TEST-532 / SC-532 · 缺对象和问候不调用模型。"""
    service,client,_=simulated(monkeypatch,{},allow)
    audit=[]
    result=query(service,[A],q,audit=audit)
    assert not audit and not client.sent and result["path"]==path and not result["eligible"]


def test_invisible(isolated,monkeypatch):
    """TEST-532 / SC-532 · 无公开开关、偏好或恢复入口，默认策略未改。"""
    service,client,_=simulated(monkeypatch,{A:["HDMI 不能运行。"]},allow)
    assert not {"compact","preferences","scoped","optimized","semantic"} & inspect.signature(query).parameters.keys()
    with app_with(service) as api:
        from knowledge.test.query.test_live_agent import BODY
        assert api.post(API,json={**BODY,"bound":True}, headers=ORIGIN).status_code==400
    with pytest.raises(TypeError):
        service.agent_query([A],"怎样使用 HDMI？",bound=True)
    with pytest.raises(ValueError,match="invalid_agent_options"):
        service.personalized(object(),"sim",1,[A],"怎样使用 HDMI？",agent_options={"bound":True})
    assert not client.sent
    assert service.agent_query([A],"HDMI 能否运行？",scoped=True)["reason"]=="facts"


def test_invalid_review_is_not_missing(isolated,monkeypatch):
    """TEST-532 / SC-532 · 非法模型输出要与资料缺失区分。"""
    service,client,_=simulated(monkeypatch,{A:["HDMI 不能启动。"]},{"labels":[]})
    with pytest.raises(ValueError,match="invalid_review"):
        query(service,[A],"HDMI 可以启动吗？")
    assert len(client.review_prompts)==1


def test_cancel_before_model(isolated,monkeypatch):
    """TEST-532 / SC-532 · 取消后不再发送请求。"""
    service,client,_=simulated(monkeypatch,{A:["HDMI 不能启动。"]},allow)
    cancelled=Event()
    cancelled.set()
    with pytest.raises((ValueError,RuntimeError,TimeoutError,PermissionError)):
        query(service,[A],"HDMI 可以启动吗？",cancelled=cancelled)
    assert not client.sent


def test_unchanged_prior_protocol():
    """TEST-532 / SC-532 · 原始服务、评测器和题集哈希不可漂移。"""
    from knowledge.test.live_phase13_probe import identity
    assert identity()["protocol"]=="3ca27c6a5c008370531e5da2331a17a4cb5f0f9c6265a293e772898e6ca4d8c8"

@pytest.mark.parametrize("prior",[["earlier"],{},set(),True,0])
def test_no_audit_reuse(isolated,monkeypatch,prior):
    """TEST-532 / SC-532 · 新旧请求不得共用同一条审计记录。"""
    service,client,_=simulated(monkeypatch,{A:["HDMI 支持输出。"]},allow)
    with pytest.raises(ValueError,match="invalid_audit"):
        query(service,[A],"HDMI 能否输出？",audit=prior)
    assert not client.sent


def test_unverified_ownership(isolated,monkeypatch):
    """TEST-532 / SC-532 · 归属不能核实时，禁止通过确定性规则从原始召回复活。"""
    service,client,_=simulated(monkeypatch,{A:["HDMI 不能输出。"]},allow)
    service.confirm=lambda keys:set()
    audit=[]
    answer=query(service,[A],"HDMI 能输出吗？",audit=audit)
    assert not answer["sources"] and answer["missing"]==[A]
    assert not audit and not answer["eligible"] and not client.review_prompts
    assert answer["reason"]!="restriction"


def test_telemetry_failure_isolated(isolated,monkeypatch):
    """TEST-532 / SC-532 · 外部观察器失效不阻断核验。"""
    service,client,_=simulated(monkeypatch,{A:["HDMI 只允许输出视频。"]},allow)
    def broken(*args):
        raise RuntimeError("observer_failed")
    result=query(service,[A],"HDMI 是否允许输出视频？",observer=broken)
    assert result["reason"]=="facts" and len(result["sources"])==1


def test_aborted_model_review(isolated,monkeypatch):
    """TEST-532 / SC-532 · 核验发出时取消，禁止返回任何已组装答案。"""
    cancelled=Event()
    def abort(payload):
        cancelled.set()
        return allow(payload)
    service,client,_=simulated(monkeypatch,{A:["HDMI 支持输出视频。"]},abort)
    audit=[]
    with pytest.raises((ValueError,RuntimeError,TimeoutError,PermissionError)):
        query(service,[A],"HDMI 可以输出视频吗？",audit=audit,cancelled=cancelled)
    assert not audit and len(client.review_prompts)==1
