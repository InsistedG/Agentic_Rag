"""SPEC-151 用真实执行图和离线边界验证决策候选。"""
import json

import pytest

from knowledge.test.query.test_live_agent import A, B, reply, setup

QUESTION = "比较两款的 HDMI 连接方式"


def install(client, *, mutate=lambda x: x):
    old = client.invoke
    def invoke(messages):
        data = json.loads(messages[-1].content)
        if "windows" not in data:
            return old(messages)
        client.sent.append(data)
        groups = [dict(slot=w["slot"], picks=[
            dict(ref=line["ref"], polarity="supports") for line in w["lines"] if "HDMI" in line["text"]
        ]) for w in data["windows"]]
        return reply({"groups":mutate(groups)})
    client.invoke = invoke


def test_dual_batch(monkeypatch, isolated):
    """TEST-500 / SC-500 · 合并两次分级，仍走规划与独立核验。"""
    svc, client, _ = setup(monkeypatch)
    install(client, mutate=lambda groups: groups[::-1])
    old = svc.agent_query([A, B], QUESTION)
    assert len(client.sent) == 4
    client.sent.clear()
    result = svc.agent_query([A, B], QUESTION, optimized=True)
    assert [s["item"] for s in result["sources"]] == [A, B]
    assert result["answer"] == old["answer"] and result["eligible"]
    assert result["usage"]["reserved"] == len(client.sent) == 3
    assert [w["lines"][0]["ref"] for w in client.sent[1]["windows"]] == [1, 2]
    assert "review" in client.sent[-1]
    assert all(s["chunk_id"] not in str(client.sent) for s in result["sources"])


@pytest.mark.parametrize("change", [
    lambda g:g[:1], lambda g:g+g[:1], lambda g:[g[0],g[0]],
    lambda g:[g[0], dict(g[1], slot=True)], lambda g:[dict(g[0],picks=g[1]["picks"]), g[1]],
    lambda g:[g[0],dict(g[1], picks=g[1]["picks"]*2)],
    lambda g:[dict(g[0],picks=[dict(ref=True, polarity="supports")]),g[1]],
    lambda g:[g[0],dict(g[1], picks=g[1]["picks"]*4)],
    lambda g:[g[0],dict(g[1], picks=[dict(ref=3,polarity="supports")])],
])
def test_invalid_batch_no_replay(monkeypatch, isolated, change):
    """TEST-500 / SC-500 · 缺槽、错槽、重复、越权和截断不重派。"""
    svc, client, _ = setup(monkeypatch)
    install(client, mutate=change)
    with pytest.raises(ValueError):
        svc.agent_query([A,B], QUESTION, optimized=True)
    assert len(client.sent) == 2 and "windows" in client.sent[1]


def test_slot_cache(monkeypatch, isolated):
    """TEST-500 / SC-500 · 只重新判断新增证据的一款，使用当前局部行号。"""
    svc, client, lab = setup(monkeypatch)
    install(client)
    def catalog(item, tool):
        return [item+" 使用 HDMI 输入连接。"] if item==B or tool=="hyde" else [item+" 阅读安全提示。"]
    lab.catalog = catalog
    result = svc.agent_query([A,B], QUESTION, optimized=True)
    assert result["eligible"] and result["rounds"] == 1 and lab.calls["hyde"] == 1
    assert [s["item"] for s in result["sources"]] == [A,B]
    assert sum("windows" in d for d in client.sent) == 1
    assert [set(x["slot"] for x in d["lines"]) for d in client.sent if "lines" in d] == [{1}]


def test_fallback(monkeypatch, isolated):
    """TEST-500 / SC-500 · 合批预检不通过先退回独立窗口，拒绝叠加实验。"""
    from knowledge.processor.query_process.agent.context import Budget
    svc, client, _ = setup(monkeypatch)
    install(client)
    monkeypatch.setattr(Budget, "fits_with_spare_window", lambda *_:False)
    result = svc.agent_query([A,B], QUESTION, optimized=True)
    assert result["eligible"] and len(client.sent)==4 and not any("windows" in d for d in client.sent)
    for opts in ({"optimized":1}, {"optimized":True, "compact":True}):
        with pytest.raises(ValueError):
            svc.agent_query([A,B], QUESTION, **opts)
    assert len(client.sent)==4


@pytest.mark.parametrize("items", [[A],[B,A]])
def test_explicit_review(monkeypatch, isolated, items):
    """TEST-501 / SC-501 · 最少完整原句，复核时每条证据携带已核验商品名。"""
    svc, client, _ = setup(monkeypatch)
    install(client)
    old = client.invoke
    instructions = []
    def record(messages):
        instructions.append(messages[0].content)
        return old(messages)
    client.invoke = record
    answer = svc.agent_query(items, "如何用 HDMI 连接？", optimized=True)
    assert answer["eligible"]
    assert [r.get("item") for r in client.sent[-1]["review"]] == items
    assert "最少" in instructions[-2] and "独立" in instructions[-1]


def test_partial_kept_partial(monkeypatch, isolated):
    """TEST-501 / SC-501 · 不允许用保留行把复核拒绝改成完整通过。"""
    svc, client, lab = setup(monkeypatch)
    lab.catalog = lambda n, t: [n+" 应连接 HDMI 输出。",n+" 的 HDMI 线材仅供参考。"]
    install(client)
    old = client.invoke
    def review(messages):
        payload = json.loads(messages[-1].content)
        if "review" in payload:
            return reply({"approved":[1,3]})
        if "standalone" in payload:
            return reply({"independent":[1,2]})
        return old(messages)
    client.invoke = review
    result = svc.agent_query([A,B],QUESTION,optimized=True)
    assert result["reason"] == "verification_rejected" and not result["eligible"]
    assert [c["status"] for c in result["claims"]] == ["partial","partial"]


def test_conflict_and_cancel(monkeypatch, isolated):
    """TEST-501 / SC-501 · 冲突双方不可互相抵消，取消不再派发。"""
    svc, client, lab = setup(monkeypatch)
    lab.catalog = lambda n,t: [n+" 支持 HDMI 连接。", n+" 不支持 HDMI 连接。"]
    def conflict(groups):
        for g in groups:
            g["picks"][1]["polarity"] = "refutes"
        return groups
    install(client, mutate=conflict)
    result = svc.agent_query([A,B],QUESTION,optimized=True)
    assert not result["eligible"] and len(result["sources"])==4
    assert all(c["status"]=="conflict" for c in result["claims"])
    assert not result["rounds"]
    client.sent.clear()
    from threading import Event
    stop = Event()
    old = client.invoke
    def cancel_after_batch(messages):
        answer = old(messages)
        if len(client.sent) == 2:
            stop.set()
        return answer
    client.invoke = cancel_after_batch
    with pytest.raises(ValueError, match="cancelled"):
        svc.agent_query([A,B],QUESTION,optimized=True,cancelled=stop)
    assert len(client.sent)==2


def test_replan_only_one_choice(monkeypatch, isolated):
    """TEST-501 / SC-501 · 仅余一个合法动作时沿用安全检查，保留实际工具调用。"""
    svc, client, lab = setup(monkeypatch)
    install(client)
    lab.catalog = lambda n,t: [n+" 的 HDMI 接口连接计算机。" if (n,t) in ((A,"hyde"),(B,"kg")) else n+" 安全须知。"]
    result = svc.agent_query([A,B], QUESTION, optimized=True)
    assert result["rounds"] == 2 and result["eligible"]
    assert lab.calls["hyde"] == 2 and lab.calls["kg_model"] == 1
    assert not any("allowed" in r for r in client.sent)


@pytest.mark.parametrize("candidate", [False, True])
def test_decision_trace(monkeypatch, isolated, candidate):
    """TEST-502 / SC-502 · 按槽定位关键片消失的位置，不影响业务结果与外发。"""
    from knowledge.test.live_phase11_probe import Coverage
    svc, client, _ = setup(monkeypatch)
    install(client)
    old = svc.agent_query([A, B], QUESTION, optimized=candidate)
    inputs = client.sent.copy()
    client.sent.clear()
    diag = Coverage(dict(items=[A,B],gold=[s["chunk_id"] for s in old["sources"]],phrase="支持HDMI连接"))
    result = svc.agent_query([A,B],QUESTION,optimized=candidate,observer=diag)
    assert result == old and client.sent == inputs
    assert len(diag.rows)==2
    assert all(x["selected"][1] and x["visible"][1] and x["owned"][1] and x["ranked"][1]
               and x["approved"] == [1,True] and x["published"] == [1,True] for x in diag.rows)
    assert [r["slot"] for r in diag.rows]==[1,2]
    assert not any(token in str(diag.rows) for token in [QUESTION, A, B, "HDMI",old["sources"][0]["chunk_id"]])


def test_trace_loss(monkeypatch, isolated):
    """TEST-502 / SC-502 · 归属未核对的片段不能进入模型。"""
    from knowledge.test.live_phase11_probe import Coverage
    svc, client, lab = setup(monkeypatch)
    install(client)
    svc.confirm = lambda keys: {k for k in keys if k[0]==A}
    diag = Coverage(dict(items=[A,B], gold=[], phrase=""))
    result = svc.agent_query([A,B],QUESTION,optimized=True,observer=diag)
    assert result["missing"]==[B] and not result["eligible"]
    assert len(diag.rows)==4 and all(r["ranked"][0] and r["owned"]==r["visible"]==[0,False]
                                    for r in diag.rows if r["slot"]==2)
    assert diag.rows[-1]["published"]==[0,False]


@pytest.mark.parametrize("options", [{"optimized":True}, {"observer":object()}, {"compact":True}])
def test_personalized_isolation(monkeypatch, isolated, options):
    """TEST-501 / SC-501 · 评测开关在偏好召回和写入前拒绝。"""
    svc, client, lab = setup(monkeypatch)
    touched = []
    class Profile:
        def recall(self, *args):
            touched.append("read")
            return {}
        def change(self, *args, **opts):
            touched.append("write")
    with pytest.raises(ValueError, match="invalid_agent_options"):
        svc.personalized(Profile(), "test", 1, [A], "如何连接 HDMI？", agent_options=options)
    assert not touched and not client.sent and not lab.calls["embedding"]


def test_observer_isolation(monkeypatch, isolated):
    """TEST-502 / SC-502 · 观察出口故障不改变合法判定。"""
    svc, client, _ = setup(monkeypatch)
    install(client)
    def broken(*args):
        raise RuntimeError("PRIVATE")
    expected = svc.agent_query([A,B],QUESTION,optimized=True)
    actual = svc.agent_query([A,B],QUESTION,optimized=True,observer=broken)
    assert actual == expected and "PRIVATE" not in str(actual)
