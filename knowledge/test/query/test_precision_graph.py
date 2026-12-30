"""SPEC-159 / SC-572 / TEST-572。经真实图和发布器，仅外部边界使用替身。"""
import inspect
import json
from threading import Event

import pytest

from knowledge.processor.query_process.agent.model import structured_messages
from knowledge.services.live_scope import PROMPT, Review
from knowledge.services.precision_review import query
from knowledge.test.query.test_clause_agent import answers
from knowledge.test.query.test_live_agent import A, B, API, BODY, ORIGIN, app_with, reply, step
from knowledge.test.query.test_live_constraints import simulated


SYSTEM = structured_messages(PROMPT, {}, Review)[0].content


@pytest.mark.parametrize("question", [
    "另一台电脑的触摸板和这一台相比，多出哪些手势？",
    "与另一台设备相比较，这台电脑的续航如何？", "另一部手机跟它的接口有何区别？",
    "和另 一 台相比重量如何？", "两台电脑在充电时间上有何差异？",
    "这台和另一个型号哪个更轻？", "跟另外一台比，能多装多少内存？",
    "另一台与本机哪个更容易操作？", "另一台平板比这台支持更多手势吗？",
    "与另一部手机有什么不同？", "这台跟另一台重量一样吗？",
    "请比较这台和另一台电脑的续航", "我想比较另一部手机和本机的屏幕。",
    "这台比另一台轻吗？", "这台机器与另一台设备有何异同？",
    "比较两款接口", "对比这两台的重量", "另一款怎么打开？",
])
def test_clarify_before_dispatch(isolated, monkeypatch, question):
    """TEST-572 / SC-572 · 缺少另一款先澄清，不进入模型和工具。"""
    service, client, lab = simulated(monkeypatch, {}, answers())
    audit, progress = [], []
    result = query(service, [A], question, audit=audit, progress=progress.append)
    assert result["path"] == "clarify" and "第二款" in result["answer"]
    assert not result["eligible"] and result["steps"] == result["missing"] == result["sources"] == []
    assert result["usage"]["reserved"] == result["checked"] == result["retrieved"] == result["rounds"] == 0
    assert progress == ["识别问题"] and not audit and not client.sent and not lab.calls["embedding"]


@pytest.mark.parametrize("question", [
    "能否连接另一台电脑？", "接到另一部手机后如何设置？", "能向另一台设备复制照片吗？",
    "显示器对比度是多少？", "另一个接口有什么区别？", "另一台电脑连接时如何调节对比度？",
    "这台显示器的两个接口哪个更快？", "怎样同时连接两台电脑？", "和另一台手机配对需要什么？",
    "向另一台设备上传照片比视频快吗？", "另一台电脑与这台之间怎么传文件？",
    "能连接另一台不同品牌的电脑吗？", "另一部不同型号的手机如何配对？",
    "如何给两台电脑设置不同的主题？", "能连接两台不同分辨率的显示器吗？",
])
def test_single_device_use_still_searches(isolated, monkeypatch, question):
    svc, client, lab = simulated(monkeypatch, {A:["HDMI 接口在背面。"]}, answers("outside"))
    result = query(svc, [A], question)
    assert result["path"] in ("agentic", "fast") and client.sent and lab.calls["embedding"]
    assert not result["eligible"] and not result["sources"]


@pytest.mark.parametrize("question,text,vote,reason,check", [
    ("待机一分半钟能达到规定的最短时间吗？", "每次待机至少90秒。", "fact", "facts", "within"),
    ("待机89000毫秒够长吗？", "每次待机至少90秒。", "fact", "restriction", "beyond"),
    ("待机90秒够长吗？", "每次待机至少90秒。", "block", "verification_rejected", "inconsistent_limit"),
    ("整机最多能插几张卡？", "单个卡槽最多可放入两张卡。", "fact", "verification_rejected", "part_total"),
    ("盖上盖子一定可以打印吗？", "打印之前必须盖上盖子。", "allow", "verification_rejected", "certainty"),
    ("是否支持录音？", "本机支持录像。", "allow", "verification_rejected", "action"),
    ("HDMI 接口在哪里？", "HDMI 接口在机身左侧。", "fact", "facts", "semantic"),
])
def test_single_approved_clips_only(isolated, monkeypatch, question, text, vote, reason, check):
    svc, client, _ = simulated(monkeypatch, {A:[text]}, answers(vote), initial=lambda _:"supports")
    audit, progress, trace = [], [], []
    result = query(svc, [A], question, progress=progress.append, audit=audit, observer=lambda *x:trace.append(x))
    assert result["reason"] == reason and result["eligible"] is (reason == "facts")
    assert len(client.sent) == result["usage"]["reserved"] <= 12
    assert result["rounds"] <= 2 and len(result["steps"]) <= 6 and trace[-1][0] == "published"
    assert client.review_prompts == [SYSTEM] and "audit" not in result and "复核独立条目" not in progress
    assert len(audit) == 1 and audit[0]["check"] == check and audit[0]["model"] == vote
    if reason == "verification_rejected":
        assert result["missing"] == [A] and not result["sources"] and text not in result["answer"]
    else:
        src, = result["sources"]
        assert src["item"] == A and text[src["start"]:src["end"]] == src["text"] == text
        assert src["polarity"] == audit[0]["final"] == ("refutes" if reason == "restriction" else "supports")
        assert result["claims"][0]["refs"] == [1] and text in result["answer"]


def pick_all(client):
    original = client.invoke
    def invoke(messages):
        data = json.loads(messages[1].content)
        if "windows" not in data:
            return original(messages)
        client.sent.append(data)
        return reply(dict(groups=[dict(slot=w["slot"], picks=[
            dict(ref=r["ref"], polarity="supports") for r in w["lines"]]) for w in reversed(data["windows"])]))
    client.invoke = invoke


@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("item_order", [[A,B], [B,A]])
def test_two_independent_slots(isolated, monkeypatch, reverse, item_order):
    sources = {A:["每次待机至少90秒。"], B:["检测时间不得超过一分钟。"]}
    svc, client, _ = simulated(monkeypatch, sources, answers("fact","fact"))
    pick_all(client)
    asks = {A:"待机一分半钟能达到规定的最短时间吗？", B:"检测61秒合规吗？"}
    parts = [prefix + asks[name] for prefix,name in zip(("第一款", "第二款"), item_order, strict=True)]
    audit = []
    result = query(svc, item_order, "".join(parts[::-1] if reverse else parts), audit=audit)
    assert result["reason"] == "restriction" and not result["eligible"] and not result["missing"]
    assert len(client.sent) == 3 and client.review_prompts == [SYSTEM]
    assert [s["item"] for s in result["sources"]] == item_order and "不能证明整套" in result["summary"]
    assert [a["id"] for a in audit] == [11,21]
    for row,src in zip(audit, result["sources"], strict=True):
        assert src["text"] == sources[src["item"]][0]
        assert src["polarity"] == row["final"] == ("supports" if src["item"] == A else "refutes")


@pytest.mark.parametrize("label,reason", [("block","conflict"), ("outside","verification_rejected")])
def test_conflict_not_one_sided(isolated, monkeypatch, label, reason):
    svc, client, _ = simulated(monkeypatch, {A:["支持录音。","不支持录音。"]},
                               answers("allow",label), initial=lambda _:"supports")
    result = query(svc, [A], "是否支持录音？")
    assert result["reason"] == reason and not result["eligible"]
    assert len(result["sources"]) == (2 if label == "block" else 0)
    assert len(client.review_prompts) == 1


@pytest.mark.parametrize("early", [False, True])
def test_cancel_no_audit(isolated, monkeypatch, early):
    event = Event()
    if early:
        event.set()
    def stop(data):
        event.set()
        return answers("fact")(data)
    svc, client, _ = simulated(monkeypatch, {A:["HDMI 接口在背面。"]}, stop)
    audit = []
    with pytest.raises((RuntimeError, ValueError, TimeoutError, PermissionError)):
        query(svc, [A], "HDMI 接口在哪里？", cancelled=event, audit=audit)
    assert not audit and len(client.review_prompts) == int(not early)


@pytest.mark.parametrize("plan", [[], [step(2)], [step(1),step(2,[2])], [step(2,[1]),step(1,[2])]])
def test_plan_validation(isolated, monkeypatch, plan):
    svc, client, lab = simulated(monkeypatch, {}, answers())
    client.plan = plan
    with pytest.raises(ValueError, match="plan_rejected"):
        query(svc, [A,B], "两款分别如何连接？")
    assert len(client.sent) == 1 and not lab.calls["embedding"]


@pytest.mark.parametrize("labels", [[], [{"id":12,"effect":"allow"}], [{"id":11,"effect":"maybe"}],
                                     [{"id":11,"effect":"fact"}]*2])
def test_invalid_vote_is_error(isolated, monkeypatch, labels):
    svc, client, _ = simulated(monkeypatch, {A:["HDMI 接口在背面。"]}, dict(labels=labels))
    audit = []
    with pytest.raises(ValueError, match="invalid_review"):
        query(svc, [A], "HDMI 接口在哪里？", audit=audit)
    assert not audit and client.review_prompts == [SYSTEM]


def test_unconfirmed(isolated, monkeypatch):
    svc, client, _ = simulated(monkeypatch, {A:["HDMI 接口在背面。"]}, answers("fact"))
    svc.confirm = lambda _:set()
    result = query(svc, [A], "HDMI 接口在哪里？")
    assert not result["eligible"] and not result["sources"] and result["missing"] == [A]
    assert not any(set(d) & {"lines","review"} for d in client.sent)


def test_bound_to_original_span(isolated, monkeypatch):
    prefix = "请先阅读下列说明。\n"
    text = "HDMI 接口在机身左侧。"
    full = prefix + text + "\n更多功能请参阅目录。"
    svc, client, _ = simulated(monkeypatch, {A:[full]}, answers("fact"))
    answer = query(svc, [A], "HDMI 接口在哪里？")
    src, = answer["sources"]
    assert answer["eligible"] and src["start"] == len(prefix)
    assert full[src["start"]:src["end"]] == src["text"] == text
    assert client.sent[-1]["review"] == [dict(id=11,slot=1,text=text)]


def test_original_contract(isolated, monkeypatch):
    svc, client, _ = simulated(monkeypatch, {}, answers())
    with app_with(svc) as app:
        assert app.post(API, json={**BODY,"precision":True}, headers=ORIGIN).status_code == 400
    with pytest.raises(TypeError):
        svc.agent_query([A], "如何使用？", precision=True)
    result = query(svc, [A], "你好")
    assert result["path"] == "direct" and not result["eligible"]
    assert set(inspect.signature(query).parameters) == {
        "service","items","question","progress","cancelled","observer","audit"}
    for value in (True, 1, "", {}, [{}]):
        with pytest.raises(ValueError, match="invalid_audit"):
            query(svc, [A], "如何使用？", audit=value)
    for items, question in (([], "如何使用？"), ([A,A], "如何使用？"), ([A], "与另一台比较 a@b.com"),
                            ([A], "如何给两台电脑设置不同的密码？")):
        with pytest.raises(ValueError, match="invalid_query"):
            query(svc, items, question)
    svc.catalog = ()
    with pytest.raises(ValueError, match="invalid_query"):
        query(svc, [A], "和另一台相比如何？")
    assert not client.sent
