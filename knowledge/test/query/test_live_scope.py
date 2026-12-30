"""SPEC-153 · 条件一致性走真实核验与发布，模型和资料为离线替身。"""
import pytest

from knowledge.test.query.test_live_constraints import A, B, simulated


def _experiment(service, items, question, **kw):
    return service.agent_query(items, question, scoped=True, **kw)


def labels(data, by_text):
    return dict(labels=[dict(id=r["id"], effect=by_text[r["text"]]) for r in data["review"]])


@pytest.mark.parametrize("question", ["按待机键，能否直接关闭 HDMI 输出？",
                                      "按待机键，是不是不能直接关闭 HDMI 输出？"])
def test_alternative_is_not_permission(monkeypatch, isolated, question):
    """TEST-519 / SC-519 · 原问法与反问下都不能把另一种操作误作正证。"""
    rows = {"单按待机键不能关闭 HDMI 输出。":"block","从设置菜单可以关闭 HDMI 输出。":"outside"}

    def respond(data):
        return labels(data, rows)

    service, client, _ = simulated(monkeypatch, {A:list(rows)}, respond)
    answer = _experiment(service, [A], question)
    assert answer["reason"] == "restriction"
    assert not answer["eligible"] and len(answer["sources"]) == 1
    assert answer["sources"][0]["polarity"] == "refutes"
    assert "单按" in answer["sources"][0]["text"] and "菜单" not in answer["answer"]
    assert len(client.review_prompts) == 1


@pytest.mark.parametrize("opts", [
    dict(scoped=True, semantic=True), dict(scoped=True, compact=True),
    dict(scoped=True, optimized=True), dict(scoped=True, preferences={}),
    dict(scoped=True, preferences={"unused": "x"}), dict(scoped=1), dict(scoped=0),
    dict(scoped="true"), dict(scoped=None), dict(scoped=True, compact=None),
])
def test_protected_strategy(monkeypatch, isolated, opts):
    """TEST-520 / SC-520 · 禁止策略混用和有偏好的调用，在直接返回前也要检查。"""
    service, client, _ = simulated(monkeypatch, {}, {})
    with pytest.raises(ValueError, match="invalid_strategy"):
        service.agent_query([A], "你好", **opts)
    assert not client.sent


@pytest.mark.parametrize("value", [
    [], [(11,"allow"),(11,"block")], [(11,"allow"),(12,"block")], [(21,"allow")],
    [(10,"allow")], [(True,"allow")], [(11.0,"allow")], [("11","allow")],
    [(11,"missing")], [(11,"unclear")], [(11,"outside")], [(11,"fact")],
])
def test_ambiguous_capability(monkeypatch, isolated, value):
    """TEST-519 / SC-519 · 不能把方向缺失当作该能力可用。"""
    vote = dict(labels=[dict(id=i, effect=k) for i,k in value])
    service, client, _ = simulated(monkeypatch, {A:["HDMI 仅在桌面模式可接入。"]}, vote)
    result = _experiment(service, [A], "便携模式能否接入 HDMI？")
    assert result["reason"] == "verification_rejected" and not result["sources"]
    assert not result["eligible"] and len(client.review_prompts) == 1


@pytest.mark.parametrize("effect,reason", [
    ("allow","facts"), ("block","restriction"), ("fact","verification_rejected"),
    ("outside","verification_rejected"), ("unclear","verification_rejected"),
])
def test_mixed_targets(monkeypatch, isolated, effect, reason):
    """TEST-520 / SC-520 · 两款商品逐槽判断。失败不可借用，原文不含草稿方向。"""
    service, client, _ = simulated(monkeypatch, {A:["HDMI 支持直连。"], B:["HDMI 请检查直连设置。"]},
                                   {"labels":[dict(id=21,effect=effect),dict(id=11,effect="allow")]})
    result = _experiment(service, [A,B], "分别能否用 HDMI 直连？")
    assert result["reason"] == reason
    assert [s["item"] for s in result["sources"]] == ([A] if "rejected" in reason else [A,B])
    assert len(client.sent) == 3 and result["usage"]["reserved"] == 3
    assert set(client.sent[-1]) == {"review","question","products"}
    assert all(set(r) == {"id","slot","text"} for r in client.sent[-1]["review"])
    assert result["eligible"] is (effect == "allow")


@pytest.mark.parametrize("first,second,expected", [
    ("block","allow","conflict"), ("allow","block","verification_rejected"),
    ("outside","allow","verification_rejected"), ("block","outside","verification_rejected"),
    ("block","unclear","verification_rejected"), ("block","block","verification_rejected"),
    ("block","fact","verification_rejected"),
])
def test_initial_conflict(monkeypatch, isolated, first, second, expected):
    """TEST-519 / SC-519 · 原有反证不能改极性，双侧冲突不可缩为一个方向。"""
    rows = {"HDMI 禁止输入。":first,"HDMI 允许输入。":second}
    service, client, _ = simulated(monkeypatch, {A:list(rows)}, lambda data: labels(data, rows),
                                   initial=lambda t:"refutes" if "禁止" in t else "supports")
    answer = _experiment(service, [A], "HDMI 能否输入？")
    assert answer["reason"] == expected and not answer["eligible"]
    assert len(answer["sources"]) == (2 if expected == "conflict" else 0)
    assert len(client.review_prompts) == 1


@pytest.mark.parametrize("question,quote,effect", [
    ("HDMI 如何退出省电？","在 HDMI 菜单关闭省电功能。","fact"),
    ("关闭省电后能否使用 HDMI？","省电时不能使用，关闭后 HDMI 可用。","allow"),
    ("HDMI 是不是不用另装驱动？","使用 HDMI 无需安装驱动。","allow"),
])
def test_controls(monkeypatch, isolated, question, quote, effect):
    """TEST-519 / SC-519 · 例外、操作和免配置均有正控。"""
    service, client, _ = simulated(monkeypatch, {A:[quote]}, dict(labels=[dict(id=11,effect=effect)]))
    answer = _experiment(service, [A], question)
    assert answer["reason"] == "facts" and answer["sources"][0]["text"] == quote
    assert answer["sources"][0]["polarity"] == "supports"
    assert len(client.review_prompts) == 1


@pytest.mark.parametrize("question", ["第一款能否使用 HDMI？第二款 HDMI 接口在什么位置？",
                                      "第2款 HDMI 接口在什么位置？第1款能否使用 HDMI？"])
def test_per_product_kind(monkeypatch, isolated, question):
    """TEST-519 / SC-519 · 分款提问时能力与位置不能共用一次疑问类型判定。"""
    service, client, _ = simulated(monkeypatch, {A:["不能使用 HDMI。"],B:["HDMI 在右侧。"]},
                                   dict(labels=[dict(id=11,effect="block"),dict(id=21,effect="fact")]))
    answer = _experiment(service, [A,B], question)
    assert answer["reason"] == "restriction" and not answer["missing"]
    assert [s["polarity"] for s in answer["sources"]] == ["refutes","supports"]


def test_no_public_switch(monkeypatch, isolated):
    """TEST-520 / SC-520 · 公开入口、恢复和记忆均不接收实验选项。"""
    from knowledge.test.query.test_live_agent import API, BODY, ORIGIN, app_with
    service, client, _ = simulated(monkeypatch, {}, {})
    with app_with(service) as api:
        assert api.post(API, json={**BODY,"scoped":True}, headers=ORIGIN).status_code == 400
    with pytest.raises(ValueError, match="invalid_agent_options"):
        service.personalized(object(), "sim", 1, [A], "如何连接 HDMI？", agent_options={"scoped":True})
    assert not client.sent


def test_omitted(monkeypatch, isolated):
    """TEST-519 / SC-519 · 证据被截断时整组拒绝，无二次核验或隐式补发。"""
    from knowledge.processor.query_process.agent.context import ContextManager
    original = ContextManager.prepare
    monkeypatch.setattr(ContextManager, "prepare", lambda w,g,**kw: original(w,g,allowance=380))
    service, client, _ = simulated(monkeypatch, {A:["HDMI 可以使用。","HDMI 不能使用。"]},
                                   dict(labels=[dict(id=11,effect="allow")]))
    answer = _experiment(service, [A], "能用 HDMI 吗？")
    assert not client.review_prompts and not answer["eligible"] and not answer["sources"]
    assert answer["reason"] == "verification_rejected"
