"""SPEC-155 · TEST-541 / SC-541。区分真实编排和模拟外部边界。"""
import inspect
from threading import Event
import pytest

from knowledge.services.clause_review import query
from knowledge.test.query.test_live_agent import A,B,ORIGIN,API,BODY,app_with
from knowledge.test.query.test_live_constraints import simulated


def answers(*labels):
    def vote(payload):
        assert set(payload)=={"products","question","review"}
        assert len(labels)==len(payload["review"])
        assert all(set(c)=={"id","slot","text"} for c in payload["review"])
        return dict(labels=[dict(id=c["id"],effect=l) for c,l in zip(payload["review"],labels)][::-1])
    return vote


@pytest.mark.parametrize("q,t,effect,reason,rule",[
    ("怎样查看 HDMI 状态？","建议在设置中心查看 HDMI 状态。","fact","facts","source_fact"),
    ("HDMI 可以采样500毫秒吗？","HDMI 采样时间不能超过0.4秒。","allow","restriction","beyond"),
    ("HDMI 采样400毫秒符合时间要求吗？","HDMI 采样时间不能超过0.4秒。","fact","facts","within"),
    ("所有产品都能输出 HDMI 视频吗？","仅部分产品支持 HDMI 视频输出。","allow","restriction","subset"),
    ("哪些型号可以输出 HDMI 视频？","仅部分产品支持 HDMI 视频输出。","unclear","verification_rejected","source_fact"),
    ("所有产品都能输出 HDMI 视频吗？","部分产品支持 HDMI 视频输出。","allow","verification_rejected","scope"),
    ("HDMI 端口能连续传输吗？","连接期间不得切换 HDMI 端口。","block","verification_rejected","condition"),
    ("可以用 HDMI 传送文档吗？","HDMI 可能可以传送文档。","fact","verification_rejected","tentative"),
    ("HDMI 能输出音频吗？","HDMI 可以输出音频。","allow","facts","permission"),
    ("能用 HDMI 输出视频吗？","HDMI 禁止输出视频。","allow","restriction","prohibition"),
])
def test_real_graph(isolated,monkeypatch,q,t,effect,reason,rule):
    """TEST-541 / SC-541 · 真实编排、归属回查、极性重绑和最终发布。"""
    svc,client,_=simulated(monkeypatch,{A:[t]},answers(effect))
    audit,progress,trace=[],[],[]
    result=query(svc,[A],q,audit=audit,observer=lambda *args:trace.append(args),progress=progress.append)
    assert result["reason"]==reason and result["eligible"]==(reason=="facts")
    assert "逐项核验原文" in progress and "audit" not in result
    assert len(client.review_prompts)==1 and len(client.sent)==result["usage"]["reserved"]<=12
    assert trace[-1][0]=="published" and audit[0]["rule"]==rule and "intent" in audit[0]
    if reason=="verification_rejected":
        assert result["missing"]==[A] and not result["sources"]
    else:
        src,=result["sources"]
        assert src["text"]==t[src["start"]:src["end"]]==t
        assert src["polarity"]==audit[0]["final"] and result["claims"][0]["refs"]==[1]


def test_distinct_targets(monkeypatch,isolated):
    """TEST-541 / SC-541 · 第一款反证与第二款事实不合并为整套许可。"""
    rows={A:["HDMI 检测时间必须小于1分钟。"], B:["建议在控制面板查看 HDMI 模式。"]}
    question="第二款的 HDMI 模式怎么查看？第一款 HDMI 检测60秒超限吗？"
    svc,client,_=simulated(monkeypatch,rows,answers("allow","fact"))
    audit=[]
    result=query(svc,[A,B],question,audit=audit)
    assert [(c["item"],c["polarity"]) for c in result["sources"]]==[(A,"refutes"),(B,"supports")]
    assert [a["intent"] for a in audit]==["action","fact"]
    assert result["reason"]=="restriction" and not result["eligible"]
    assert len(client.review_prompts)==1 and len(client.sent)==3
    assert "不能证明整套" in result["summary"]


def test_agent_boundary(monkeypatch,isolated):
    """TEST-541 / SC-541 · 未确认的资料不得进入复核或发布。"""
    svc,client,_=simulated(monkeypatch,{A:["HDMI 不能连接。"]},answers("block"))
    svc.confirm=lambda _:set()
    audit=[]
    result=query(svc,[A],"能连接 HDMI 吗？",audit=audit)
    assert result["missing"]==[A] and not result["sources"] and not audit
    assert not client.review_prompts


@pytest.mark.parametrize("q,path",[("你好","direct"),("对比两款的接口","clarify")])
def test_local(monkeypatch,isolated,q,path):
    """TEST-541 / SC-541 · 本地响应不耗用预算。"""
    svc,client,_=simulated(monkeypatch,{},answers())
    audit=[]
    result=query(svc,[A],q,audit=audit)
    assert result["path"]==path and not client.sent and not result["eligible"] and not audit


def test_failure(monkeypatch,isolated):
    """TEST-541 / SC-541 · 结构出错不能写成缺证。"""
    svc,client,_=simulated(monkeypatch,{A:["HDMI 可投屏。"]},dict(labels=[]))
    audit=[]
    with pytest.raises(ValueError,match="invalid_review"):
        query(svc,[A],"HDMI 能投屏吗？",audit=audit)
    assert not audit and len(client.review_prompts)==1


@pytest.mark.parametrize("early",[True,False])
def test_cancel(monkeypatch,isolated,early):
    """TEST-541 / SC-541 · 取消不能发布问答或复核审计。"""
    cancelled=Event()
    if early:
        cancelled.set()
    def abort(payload):
        cancelled.set()
        return answers("allow")(payload)
    svc,client,_=simulated(monkeypatch,{A:["HDMI 支持录屏。"]},abort)
    audit=[]
    with pytest.raises((RuntimeError,TimeoutError,ValueError,PermissionError)):
        query(svc,[A],"HDMI 能录屏吗？",audit=audit,cancelled=cancelled)
    assert not audit and len(client.review_prompts)==int(not early)
    if early:
        assert not client.sent


def test_closed(monkeypatch,isolated):
    """TEST-541 / SC-541 · 新策略无公开参数，无偏好或历史贯通。"""
    svc,client,_=simulated(monkeypatch,{A:["HDMI 支持录屏。"]},answers("allow"))
    with app_with(svc) as app:
        assert app.post(API,json={**BODY,"clause":True},headers=ORIGIN).status_code==400
    with pytest.raises(TypeError):
        svc.agent_query([A],"能录屏吗？",clause=True)
    for audit in [True,{},[0],0,""]:
        with pytest.raises(ValueError,match="invalid_audit"):
            query(svc,[A],"能录屏吗？",audit=audit)
    assert not client.sent and "preferences" not in inspect.signature(query).parameters
    from knowledge.test.live_phase14_probe import identity
    assert identity()["protocol"]=="c66b5346839f8de8c451b616fa97c230dc7f9274b3098d0aa9131abe2a4db76a"
