"""SPEC-152 · 真实执行图，替身只负责给出可控的检索、初选和核验结果。"""
import json

import pytest

from knowledge.test.query.test_live_agent import A, B, reply, setup
from knowledge.test.query.test_live_decisions import install


def experiment(service, items, question, **kw):
    return service.agent_query(items, question, semantic=True, **kw)


def verdict(grounded, *, allows=(), blocks=()):
    return dict(grounded=grounded, allows=allows, blocks=blocks)


def simulated(monkeypatch, rows, vote, *, initial=None, fallback=None):
    service, client, lab = setup(monkeypatch)
    lab.catalog = lambda item, tool: rows.get(item, [])
    install(client)
    invoke = client.invoke
    client.review_prompts = []

    def respond(messages):
        data = json.loads(messages[1].content)
        if "review" in data:
            client.sent.append(data)
            client.review_prompts.append(messages[0].content)
            if "polarity" in data["review"][0]:
                return reply({"approved": [r["id"] for r in data["review"]]})
            return reply(vote(data) if callable(vote) else vote)
        if "standalone" in data:
            client.sent.append(data)
            return reply(dict(independent=fallback or []))
        if "lines" in data and initial is not None:
            client.sent.append(data)
            return reply(dict(findings=[dict(slot=r["slot"], ref=r["ref"], polarity=initial(r["text"]))
                                        for r in data["lines"]]))
        return invoke(messages)

    client.invoke = respond
    return service, client, lab


@pytest.mark.parametrize("question,quote,vote,reason", [
    ("省电模式下可以调 HDMI 亮度吗？", "省电模式下，HDMI 亮度无法设置。", verdict([11], blocks=[11]), "restriction"),
    ("是不是不能同时接两台 HDMI 显示器？", "HDMI 最多同时连接一台显示器。", verdict([11], blocks=[11]), "restriction"),
    ("是否不用驱动就能接 HDMI？", "无需另装驱动即可接入 HDMI。", verdict([11], allows=[11]), "facts"),
    ("关闭节能后还能用 HDMI 吗？", "节能时 HDMI 不可用，退出后可正常使用。", verdict([11], allows=[11]), "facts"),
    ("如何关闭 HDMI 提示？", "按提示键关闭 HDMI 通知。", verdict([11]), "facts"),
    ("电池供电时能使用 HDMI 吗？", "外接电源时可使用 HDMI。", verdict([]), "verification_rejected"),
])
def test_condition_direction(monkeypatch, isolated, question, quote, vote, reason):
    """TEST-506 / SC-506 · 方向独立于是否出现否定词。保留缺证，不能推断反面。"""
    service, client, _ = simulated(monkeypatch, {A:[quote]}, vote)
    answer = experiment(service, [A], question)
    assert answer["reason"] == reason
    assert answer["eligible"] is (reason == "facts")
    if reason == "verification_rejected":
        assert answer["missing"] == [A] and not answer["sources"]
    else:
        source, = answer["sources"]
        assert source["polarity"] == ("refutes" if reason == "restriction" else "supports")
        assert source["text"] == quote and source["item"] == A
        assert quote[source["start"]:source["end"]] == quote
    assert len(client.review_prompts) == 1


def test_review_blind(monkeypatch, isolated):
    """TEST-507 / SC-507 · 不把初选方向和草稿发给独立判定器，引用限定逐槽。"""
    service, client, _ = simulated(monkeypatch, {A:["HDMI 可以直连。"], B:["HDMI 不能直连。"]},
                                   verdict([21,11], allows=[11], blocks=[21]))
    result = experiment(service, [A,B], "分别能否用 HDMI 直连？")
    assert client.sent[-1]["review"] == [dict(id=11, slot=1, text="HDMI 可以直连。"),
                                         dict(id=21, slot=2, text="HDMI 不能直连。")]
    assert client.sent[-1]["products"] == [A,B]
    assert len(client.sent) == 3
    assert "否定" in client.review_prompts[0] and "条件" in client.review_prompts[0]
    assert result["reason"] == "restriction" and not result["eligible"]
    assert [c["status"] for c in result["claims"]] == ["supports", "refutes"]
    assert [x["polarity"] for x in result["sources"]] == ["supports", "refutes"]
    assert result["claims"][1]["refs"] == [2] and "限制" in result["summary"]


@pytest.mark.parametrize("vote", [
    verdict([11,11]), verdict([11], blocks=[11,11]), verdict([11], allows=[11,11]),
    verdict([11], blocks=[11], allows=[11]), verdict([11], blocks=[21]),
    verdict([11], allows=[12]), verdict([11,13,22]), verdict([11,True]),
    verdict([11,"12"]), verdict([11], blocks=[11.0]), verdict([11], allows=[False]),
    dict(grounded=[11], blocks=[]), {**verdict([11]), "reason": "无关文本"},
    verdict([11,12,13,14,15,16,17]), verdict([11,-1]), verdict([11,0]),
])
def test_bad_reference(monkeypatch, isolated, vote):
    """TEST-506 / SC-506 · 错槽、重复、错型、方向互斥或方向缺依据均拒绝整批。"""
    service, client, _ = simulated(monkeypatch, {A:["允许 HDMI 输入。"]}, vote)
    ans = experiment(service, [A], "能用 HDMI 输入吗？")
    assert ans["reason"] == "verification_rejected" and not ans["sources"] and not ans["eligible"]
    assert len(client.review_prompts) == 1


@pytest.mark.parametrize("vote,expected", [
    (verdict([11,12], allows=[11], blocks=[12]), "conflict"),
    (verdict([11,12], allows=[11,12]), "verification_rejected"),
    (verdict([11,12], blocks=[11,12]), "verification_rejected"),
    (verdict([11,12], allows=[12], blocks=[11]), "verification_rejected"),
    (verdict([11,12]), "verification_rejected"),
    (verdict([11], allows=[11]), "verification_rejected"),
    (verdict([12], blocks=[12]), "verification_rejected"),
    (verdict([]), "verification_rejected"),
])
def test_preserve_counterevidence(monkeypatch, isolated, vote, expected):
    """TEST-508 / SC-508 · 不把被拒反证提升为肯定，不可用一侧概括冲突。"""
    samples = ["允许 HDMI 输入。", "禁止 HDMI 输入。"]
    def initial(text):
        return "refutes" if "禁止" in text else "supports"
    service, client, _ = simulated(monkeypatch, {A:samples}, vote, initial=initial)
    ans = experiment(service, [A], "支持 HDMI 输入吗？")
    assert ans["reason"] == expected and not ans["eligible"]
    assert len(ans["sources"]) == (2 if expected=="conflict" else 0)
    assert len(client.review_prompts) == 1


@pytest.mark.parametrize("vote", [verdict([11]), verdict([11], allows=[11]), verdict([])])
def test_rejected_objection(monkeypatch, isolated, vote):
    """TEST-508 / SC-508 · 单一反证若未独立证实就拒绝，不能保留为限制或改标为肯定。"""
    service, _, _ = simulated(monkeypatch, {A:["禁止 HDMI 输入。"]}, vote, initial=lambda t:"refutes")
    result = experiment(service, [A], "能用 HDMI 输入吗？")
    assert result["reason"]=="verification_rejected" and not result["sources"] and not result["eligible"]


def test_discovered_conflict(monkeypatch, isolated):
    """TEST-508 / SC-508 · 初选均为普通依据，终审补出相反方向后重新核验两条。"""
    def classify(payload):
        rows = payload["review"]
        return verdict([11,12], allows=[r["id"] for r in rows if "允许" in r["text"]],
                       blocks=[r["id"] for r in rows if "禁止" in r["text"]])
    service, _, _ = simulated(monkeypatch, {A:["允许 HDMI 输入。","禁止 HDMI 输入。"]}, classify)
    ans = experiment(service, [A], "能用 HDMI 输入吗？")
    assert ans["reason"]=="conflict" and not ans["eligible"] and "冲突" in ans["answer"]
    assert {(r["text"],r["polarity"]) for r in ans["sources"]} == {
        ("允许 HDMI 输入。","supports"), ("禁止 HDMI 输入。","refutes")}
    assert ans["claims"][0]["refs"] == [1,2]


def test_neutral_is_not_opposition(monkeypatch, isolated):
    """TEST-508 / SC-508 · 普通背景不是相反能力，方向不完整不能拼成冲突。"""
    service, _, _ = simulated(monkeypatch, {A:["HDMI 标注在左侧。","禁止 HDMI 输入。"]},
                               verdict([11,12], blocks=[12]))
    ans = experiment(service, [A], "能用 HDMI 输入吗？")
    assert ans["reason"]=="verification_rejected" and not ans["sources"] and not ans["eligible"]


def test_separate_slot_on_objection(monkeypatch, isolated):
    """TEST-508 / SC-508 · 第一款反证未确认不得影响其他完整商品或覆盖全组。"""
    service, client, _ = simulated(monkeypatch, {A:["HDMI 不可输入。"], B:["HDMI 可以输入。"]},
                                   verdict([11,21], allows=[11,21]))
    previous = client.invoke
    def first_negative(messages):
        result = previous(messages)
        if "windows" in json.loads(messages[-1].content):
            data = json.loads(result.content)
            data["groups"][0]["picks"][0]["polarity"] = "refutes"
            return reply(data)
        return result
    client.invoke = first_negative
    result = experiment(service,[A,B],"分别能用 HDMI 输入吗？")
    assert result["reason"]=="verification_rejected" and not result["eligible"]
    assert result["missing"] == [A] and [s["item"] for s in result["sources"]] == [B]
    assert result["claims"][1]["refs"] == [1]


@pytest.mark.parametrize("options", [
    {"semantic":1}, {"semantic":0}, {"semantic":None}, {"semantic":"yes"},
    {"semantic":True,"optimized":True}, {"semantic":True,"compact":True},
    {"semantic":True,"preferences":{"port":"HDMI"}}, {"semantic":True,"preferences":{}}
])
def test_bad_mode(monkeypatch, isolated, options):
    """TEST-509 / SC-509 · 混用、类型混淆或偏好入参在识别和调用前拒绝。"""
    service, client, lab = setup(monkeypatch)
    events = []
    with pytest.raises(ValueError, match="invalid_strategy"):
        service.agent_query([A],"你好",progress=events.append,**options)
    assert not client.sent and not lab.calls["embedding"] and not events


def test_http_and_profile(monkeypatch, isolated):
    """TEST-509 / SC-509 · 两个公开入口均不透传语义候选或写入偏好。"""
    from knowledge.test.query.test_live_agent import API, BODY, ORIGIN, app_with
    service, client, lab = setup(monkeypatch)
    with app_with(service) as api:
        assert api.post(API,json={**BODY,"semantic":True},headers=ORIGIN).status_code == 400
    with pytest.raises(ValueError, match="invalid_agent_options"):
        service.personalized(object(), "test", 1, [A], "如何连接 HDMI？", agent_options={"semantic":True})
    assert not client.sent and not lab.calls["embedding"]


@pytest.mark.parametrize("optimized", [False,True])
def test_controls_unchanged(monkeypatch, isolated, optimized):
    """TEST-509 / SC-509 · 原有模型载荷和动作未被方向复核覆盖。"""
    svc, client, _ = simulated(monkeypatch,{A:["HDMI 禁止直连。"]},verdict([11], blocks=[11]))
    result = svc.agent_query([A],"能用 HDMI 直连吗？",optimized=optimized)
    assert result["reason"] == "facts" and client.sent[-1]["review"][0]["polarity"] == "supports"
    assert len(client.review_prompts)==1


def test_cancel_at_review(monkeypatch, isolated):
    """TEST-508 / SC-508 · 复核回包前取消，禁止结果及重试。"""
    from threading import Event
    cancelled = Event()
    def stop(data):
        cancelled.set()
        return verdict([11], blocks=[11])
    svc, client, _ = simulated(monkeypatch, {A:["HDMI 不能直连。"]}, stop)
    with pytest.raises(ValueError,match="cancelled"):
        experiment(svc,[A],"HDMI 能直连吗？",cancelled=cancelled)
    assert len(client.review_prompts)==1


def test_omitted(monkeypatch, isolated):
    """TEST-508 / SC-508 · 上下文装不下全部原文时不让模型以单侧原文裁决。"""
    from knowledge.processor.query_process.agent.context import ContextManager
    original = ContextManager.prepare
    def limit(window, grades, **kwargs):
        return original(window, grades, allowance=380)
    monkeypatch.setattr(ContextManager,"prepare",limit)
    svc, client, _ = simulated(monkeypatch, {A:["HDMI 可以使用。","HDMI 不能使用。"]},
                               verdict([11],allows=[11]))
    result = experiment(svc,[A],"能用 HDMI 吗？")
    assert not client.review_prompts and not result["eligible"] and not result["sources"]
    assert result["reason"]=="verification_rejected"


def test_missing_and_rejected(monkeypatch, isolated):
    """TEST-508 / SC-508 · 仅部分支持不得成为完整答复，独立复核仅见剩余原文。"""
    svc, client, _ = simulated(monkeypatch,{A:["HDMI 先连接输出。","HDMI 另一端连接输入。"]},
                               verdict([11]),fallback=[1])
    result = experiment(svc,[A],"HDMI 如何连接？")
    assert result["reason"] == "verification_rejected" and not result["eligible"]
    assert result["claims"][0]["status"]=="partial" and len(result["sources"])==1
    assert [r["text"] for r in client.sent[-1]["standalone"]] == [result["sources"][0]["text"]]


def test_unavailable_no_review(monkeypatch, isolated):
    """TEST-508 / SC-508 · 空召回不产生反证。"""
    service, client, _ = simulated(monkeypatch, {}, verdict([11],blocks=[11]))
    result = experiment(service,[A],"HDMI 能直连吗？")
    assert not client.review_prompts and result["reason"] in ("exhausted","no_progress","round_limit")
    assert not result["eligible"] and not result["sources"] and result["missing"]==[A]


def test_direction_invariants(isolated):
    """TEST-508 / SC-508 · 冻结后特征复核。遍历每款 1 至 3 行的初选与核验组合。"""
    from itertools import product
    from knowledge.processor.query_process.agent.grading import Citation, Grade
    from knowledge.processor.query_process.agent.routing import Goal
    from knowledge.services.live_constraints import Assessment

    goal = Goal(key="g1", item="测试款", attribute="手册功能")
    seen = valid = 0
    for count in range(1, 4):
        for signs in product(("supports", "refutes"), repeat=count):
            clips = tuple(Citation(goal=goal.key, key=f"e{i}", chunk_id=str(100+i), start=0, end=1,
                                   digest="0"*64, text="例", polarity=sign) for i, sign in enumerate(signs))
            grade = Grade(goal=goal, citations=clips)
            ids = {c.ref:11+i for i,c in enumerate(clips)}
            # 第一位表示有直接依据，第二位表示允许，第三位表示限制。
            for flags in product(range(8), repeat=count):
                seen += 1
                def rows(bit):
                    return tuple(11+i for i,value in enumerate(flags) if value & bit)
                check = Assessment(grounded=rows(1), allows=rows(2), blocks=rows(4))
                legal = all(v in (0, 1, 3, 5) for v in flags)
                assert check.bound(ids.values()) == legal
                if not legal:
                    continue
                valid += 1
                revised, approved = check.apply(grade, ids)
                assert revised.goal == goal and approved <= {c.ref for c in revised.citations}
                for before, after, flag in zip(clips, revised.citations, flags, strict=True):
                    assert before.model_dump(exclude={"polarity"}) == after.model_dump(exclude={"polarity"})
                    if after.ref in approved:
                        assert flag and (after.polarity == "refutes") == (flag == 5)
                    if before.polarity == "refutes":
                        assert after.polarity == "refutes"
                        if flag != 5:
                            assert not approved
                if approved and ("refutes" in signs or 5 in flags):
                    assert len(approved) == count and all(v in (3, 5) for v in flags)
                    assert revised.status == ("conflict" if 3 in flags else "refutes")
                if grade.status == "conflict" and approved:
                    assert revised.status == "conflict"
    assert (seen, valid) == (4368, 584)
