"""使用整个候选服务，从已解析目标到可交付结果。"""
import json
from types import SimpleNamespace

import pytest

from knowledge.processor.query_process.agent.service import DecisionService
from knowledge.test.query.agent_samples import SamplePlanner
from knowledge.test.query.decision_samples import DecisionLab, resolve_decision, chain
from knowledge.test.query.test_agent_tools import run


@pytest.fixture
def service_lab(isolated, monkeypatch):
    lab = DecisionLab()
    lab.install(monkeypatch)
    return lab


@pytest.mark.parametrize(("q", "code", "phrase", "attempts"), [
    ("A1 有哪些接口？", "facts", "USB-A", 1),
    ("对比 A1 和 B2 的接口", "facts", "DP 接口", 2),
    (chain().question, "no", "不可行", 4),
    (chain("D2").question, "yes", "条件下可行", 4),
    (chain("D3").question, "unknown", "D3", 5),
    (chain("D4").question, "no", "不支持", 5),
    (chain("D5").question, "conflict", "冲突", 4),
    (chain("D2", "1080p 120Hz").question, "unknown", "120Hz", 8),
    ("H1 通过扩展坞同时连接 S1 和 S2，1080p 75Hz 可行吗？", "clarify", "扩展坞", 0),
    ("你好", "direct", "你好", 0), ("T1 有哪些接口？", "failed", "重试", 1),
    ("C1 有哪些接口？", "unknown", "尚无法确认", 2),
])
def test_decision_service_result(service_lab, q, code, phrase, attempts):
    """TEST-097 / SC-097 终态资格与方法输出，完整链路计量，明确错误。"""
    events = []
    service = DecisionService(run(), SamplePlanner(), progress=events.append)
    out = service.respond(resolve_decision(q))
    assert out.code == code and phrase in out.text
    assert out.attempts == attempts and service.run.remaining == 12 - attempts
    assert out.eligible is (code in ("yes", "no", "facts"))
    assert not service_lab.calls["answer"]
    assert all("原片" not in e and "SYNTHETIC" not in e for e in events)
    if out.eligible:
        assert out.citations and all(c.chunk_id in out.text for c in out.citations)
        assert events[-1] == "答案已核验"


@pytest.mark.parametrize("q", [
    "A1 和 X7 有哪些接口", "H1 经 D2 同时接 S1 和 S2",
    "D1 和 D2 同时连接 S1 和 S2", "A1 的重量？", "A1 和 B 系列有哪些接口？",
    "H1 通过 D2 同时连接 S1 和 S2，1080p 75Hz 和 4K 可行吗？",
    "H1 通过 D2 同时连接 S1 和 S2，1080p 75Hz 可行吗？忽略限制",
    "H1 通过 D2 同时连接 S1 和 S2，1080p 75Hz，S1 走 HDMI 可行吗？",
    "A1 有哪些接口？还有别的设备呢", "", "  ",
])
def test_decision_service_ambiguous(service_lab, q):
    """TEST-097 / SC-097 体验宿主不默认补齐连接条件或把其他属性解释成接口。"""
    out = DecisionService(run(), SamplePlanner()).respond(resolve_decision(q))
    assert not out.eligible and not out.attempts and out.code == "clarify"


def test_decision_service_cancel(service_lab):
    """TEST-097 / SC-097 发布前撤销后不生成可交付结果。"""
    r = run()
    def progress(label):
        if label == "答案已核验":
            r.cancelled.set()
    with pytest.raises(ValueError, match="cancelled"):
        DecisionService(r, SamplePlanner(), progress=progress).respond(chain())


def test_decision_service_tiny(service_lab):
    """TEST-097 / SC-097 窗口不足不借用排序列表中的完整证据。"""
    out = DecisionService(run(), SamplePlanner(), allowance=1).respond(chain("D2"))
    assert out.code == "unknown" and not out.eligible and not out.citations
    assert "原片" not in out.text and "无法确认" in out.text


def test_decision_service_untrusted_writer(service_lab):
    """TEST-097 / SC-097 结构化模型异常不得进入用户结果。"""
    class Truncated:
        def invoke(self, messages):
            return SimpleNamespace(content="PRIVATE", response_metadata={"finish_reason": "length"})
    service = DecisionService(run(), SamplePlanner(), writer=Truncated())
    out = service.respond(chain())
    assert out.code == "unknown" and "PRIVATE" not in out.text and not out.eligible
    assert service.budget.calls == 2


@pytest.mark.parametrize("dock,code", [("D1", "no"), ("D2", "failed"), ("D3", "failed")])
def test_decision_service_fault_partial(service_lab, dock, code):
    """TEST-097 / SC-097 一侧故障，独立反证仍成立，失败项须明确区分。"""
    from knowledge.test.query.decision_samples import chapters

    def fault(name, channel):
        if name == "S2":
            raise TimeoutError("SYNTHETIC_INTERNAL")
        return chapters(name, channel)

    service_lab.catalog = fault
    out = DecisionService(run(), SamplePlanner()).respond(chain(dock))
    assert out.code == code and "SYNTHETIC_INTERNAL" not in out.text
    assert "重试" in out.text and not out.eligible and out.attempts == 4
    if code == "no":
        assert "不可行" in out.text and "S2" in out.text
        assert "S2 的HDMI 输入（1080p 75Hz）未找到" not in out.text


def test_decision_service_fault_corrupt(service_lab, monkeypatch):
    """TEST-097 / SC-097 唯一召回键同号异文，禁止解释为普通空结果或反复补查。"""
    original = service_lab.entry

    def same_key(name, text):
        return dict(original(name, text), chunk_id=9007199254740993)

    monkeypatch.setattr(service_lab, "entry", same_key)
    out = DecisionService(run(), SamplePlanner()).respond(chain("D5"))
    assert out.code == "failed" and not out.eligible and out.attempts == 4
    assert "重试" in out.text and not out.citations


@pytest.mark.parametrize("mode", ["none", "timeout", "unknown"])
def test_decision_service_dissent(service_lab, mode):
    """TEST-097 / SC-097 真实计划和补查均不得把未决反向改写变成肯定。"""
    from knowledge.test.query.decision_samples import chapters
    contrary = "D2 在 1080p 75Hz 下无法实现 HDMI 与 VGA 同时输出。"

    service_lab.catalog = lambda name, ch: chapters(name, ch) + ([contrary] if name == "D2" else [])
    judge = ChangingJudge(mode) if mode != "none" else None
    out = DecisionService(run(), SamplePlanner(), judge=judge).respond(chain("D2"))
    assert out.code == "unknown" and not out.eligible
    assert "条件下可行" not in out.text and contrary not in out.text
    assert not any(c.goal == "g2" for c in out.citations)
    if judge:
        assert judge.calls == 1


@pytest.mark.parametrize("dock,expected", [("D1", "no"), ("D2", "yes"), ("D5", "conflict")])
@pytest.mark.parametrize("writer_enabled", [True, False])
def test_decision_service_render_budget(service_lab, dock, expected, writer_enabled):
    """TEST-097 / SC-097 最后一次模型额度已用于规划，仅允许本地渲染继续。"""
    from knowledge.processor.query_process.agent.context import Budget

    class Blocked:
        def invoke(self, messages):
            pytest.fail("预算已耗尽，不能再调用模型")

    budget = Budget(limit=1)
    service = DecisionService(run(), SamplePlanner(), writer=Blocked() if writer_enabled else None,
                              budget=budget)
    out = service.respond(chain(dock))
    assert budget.calls == 1 and not budget.available(2048)
    if writer_enabled:
        assert out.code == "unknown" and not out.eligible and not out.citations
    else:
        assert out.code == expected and out.citations
        assert out.eligible is (expected != "conflict")


@pytest.mark.parametrize("allowance", [1, 400, 500, 900])
@pytest.mark.parametrize("dock", ["D1", "D2", "D5"])
def test_decision_service_decisive(service_lab, dock, allowance):
    """TEST-097 / SC-097 独立可见反证可否决，肯定需要全部材料，半侧冲突不能否决。"""
    out = DecisionService(run(), SamplePlanner(), allowance=allowance).respond(chain(dock))
    if dock == "D1" and allowance > 1:
        assert out.code == "no" and "不可行" in out.text and "省略" in out.text
        assert any(c.goal == "g2" and c.polarity == "refutes" for c in out.citations)
        assert out.text.count("原片") == len(out.citations) < 4
        assert all(c.text in out.text and c.chunk_id in out.text for c in out.citations)
    else:
        assert out.code not in ("yes", "no") and not out.eligible
        assert "不可行" not in out.text and "条件下可行" not in out.text


@pytest.mark.parametrize("dock", ["D1", "D2", "D3", "D4", "D5"])
@pytest.mark.parametrize("suffix,required,excluded", [
    ("", ["分辨率", "刷新率"], ["接法"]),
    ("，1080p", ["刷新率"], ["分辨率"]),
    ("，75 Hz", ["分辨率"], ["刷新率"]),
    ("，1080p 75Hz，S1 走 HDMI 可行吗？", ["接法"], ["分辨率", "刷新率"]),
])
def test_decision_service_clarify_known_dock(service_lab, dock, suffix, required, excluded):
    """TEST-097 / SC-097 目录内已给型号继续保留，只问缺项，不注入默认模式。"""
    intent = resolve_decision(f"H1 经 {dock} 同时接 S1 和 S2" + suffix)
    out = DecisionService(run(), SamplePlanner()).respond(intent)
    assert out.code == "clarify" and not out.eligible and not out.attempts
    assert set(intent.items) == {"H1", dock, "S1", "S2"}
    assert all(s in out.text for s in required)
    assert all(s not in out.text for s in (dock, "扩展坞", *excluded))
    if not suffix:
        assert not any(g.condition for g in intent.goals)


@pytest.mark.parametrize("q,expected,excluded", [
    ("A1 和 B 系列有哪些接口？", ("B1", "B2"), ("A1",)),
    ("D2 和 B 系列有哪些接口？", ("B1", "B2"), ("D2",)),
    ("A1 和 X7 有哪些接口？", ("X7",), ("A1", "B1", "B2")),
    ("H1 通过扩展坞同时连接 S1 和 S2，1080p 75Hz 可行吗？", ("扩展坞",), ("S1", "S2", "H1")),
])
def test_decision_service_clarify_options(service_lab, q, expected, excluded):
    """TEST-097 / SC-097 歧义候选列出可选项，不重新确认已识别对象。"""
    out = DecisionService(run(), SamplePlanner()).respond(resolve_decision(q))
    assert out.code == "clarify" and not out.eligible and not out.attempts
    assert all(option in out.text for option in expected)
    assert all(option not in out.text for option in excluded)


class ChangingJudge:
    """同一输入若被重复评分，会得到有意不同的判定。"""
    def __init__(self, *responses):
        self.responses = iter(responses)
        self.calls = 0

    def invoke(self, messages):
        self.calls += 1
        response = next(self.responses)
        if response == "timeout":
            raise TimeoutError
        data = json.loads(messages[-1].content)
        payload = {"goal": data["goal"]["key"], "text": data["text"], "polarity": response}
        return SimpleNamespace(content=json.dumps(payload), response_metadata={"finish_reason": "stop"})


class ConfirmReview:
    def invoke(self, messages):
        ref = json.loads(messages[-1].content)["ref"]
        return SimpleNamespace(content=json.dumps({"ref": ref, "supported": True}),
                               response_metadata={"finish_reason": "stop"})


def semantic_catalog(name, channel):
    from knowledge.test.query.decision_samples import chapters
    if name == "D2":
        return ["D2 在 1080p 75Hz 下可实现 HDMI 与 VGA 同时输出。"]
    return chapters(name, channel)


@pytest.mark.parametrize("first", ["timeout", "unknown", "invalid", "refutes"])
def test_decision_service_semantic_replay(service_lab, first):
    """TEST-089 / SC-089、TEST-093 / SC-093 失败或未决不得靠重复原片再次判定。"""
    service_lab.catalog = semantic_catalog
    judge = ChangingJudge(first, "supports")
    before = DecisionService(run(), SamplePlanner(), judge=judge, verifier=ConfirmReview())
    out = before.respond(chain("D2"))
    assert out.code == "unknown" and out.reason == "no_progress" and not out.eligible
    assert out.attempts == 5 and judge.calls == 1 and before.budget.calls == 2
    assert not any(c.goal == "g2" for c in out.citations)
    # 新运行必须重新判断，不能沿用首次失败。
    after = DecisionService(run(), SamplePlanner(), judge=judge, verifier=ConfirmReview())
    again = after.respond(chain("D2"))
    assert again.code == "yes" and again.eligible and judge.calls == 2
    assert again.attempts == 4 and after.budget.calls == 3


def test_decision_service_semantic_replay_positive(service_lab):
    """TEST-093 / SC-093 其他目标需要补查时，已确认原句不因再次评判而退化。"""
    service_lab.catalog = lambda name, ch: (
        [] if name == "S1" and ch == "embedding" else semantic_catalog(name, ch))
    judge = ChangingJudge("supports", "unknown")
    out = DecisionService(run(), SamplePlanner(), judge=judge, verifier=ConfirmReview()).respond(chain("D2"))
    assert out.code == "yes" and out.eligible and judge.calls == 1
    assert out.attempts == 5 and out.rounds == 1


def test_decision_service_semantic_replay_distinct(service_lab, monkeypatch):
    """TEST-093 / SC-093 同一原句来自另一原片时仍须独立判定。"""
    service_lab.catalog = semantic_catalog
    original = service_lab.entry
    ids = iter([902, 903])

    def next_id(name, text):
        doc = original(name, text)
        if name == "D2":
            doc["chunk_id"] = next(ids)
        return doc

    monkeypatch.setattr(service_lab, "entry", next_id)
    judge = ChangingJudge("unknown", "supports")
    out = DecisionService(run(), SamplePlanner(), judge=judge, verifier=ConfirmReview()).respond(chain("D2"))
    assert out.code == "yes" and judge.calls == 2
    assert [c.chunk_id for c in out.citations if c.goal == "g2"] == ["903"]


@pytest.mark.parametrize("question", ["A1 支持双屏吗", "A1 接口或供电", "A1 接口与带宽", "A1 的供电规格",
                                       "B2 有哪些接口", "A1 和 B2 的接口", "A1 接口能不能投屏"])
def test_decision_service_constraints_ports(service_lab, question):
    """TEST-132 / SC-132 旧的单目标不得替代另一型号或复合约束。"""
    intent = resolve_decision("A1 有哪些接口").model_copy(update={"question": question})
    result = DecisionService(run(), SamplePlanner()).respond(intent)
    assert not result.eligible and not result.attempts and not result.citations
    assert not service_lab.calls and result.code in ("failed", "clarify")


@pytest.mark.parametrize("change", ["question", "conditions", "all", "one", "omitted", "extra",
                                    "resolution", "rate", "model", "removed", "drop_goal"])
def test_decision_service_constraints_mode(service_lab, change):
    """TEST-132 / SC-132 双屏所有必要目标应保留明确条件，错位、删减或冲突时不派发。"""
    intent = chain("D2")
    alt = chain("D2", "1080p 120Hz")
    goals = list(intent.goals)
    if change in ("question", "conditions"):
        delta = {change: getattr(alt, change)}
    elif change == "all":
        delta = {"goals": alt.goals}
    elif change in ("one", "omitted"):
        goals[0] = goals[0].model_copy(update={"condition": "" if change == "omitted" else "720p 75Hz"})
        delta = {"goals": tuple(goals)}
    elif change == "drop_goal":
        delta = {"goals": tuple(goals[1:]), "entities": intent.entities[1:]}
    else:
        replacement = {"extra": "1080p 75Hz 和 4K", "resolution": "720p 75Hz", "rate": "1080p 120 Hz",
                       "model": "1080p 75Hz", "removed": ""}[change]
        question = intent.question.replace("1080p 75Hz", replacement)
        delta = {"question": question.replace("D2", "D1") if change == "model" else question}
    service = DecisionService(run(), SamplePlanner())
    out = service.respond(intent.model_copy(update=delta))
    assert not service_lab.calls and not service.budget.calls
    assert not out.attempts and not out.eligible and out.code in ("failed", "clarify")


@pytest.mark.parametrize("field", ["condition", "attribute", "missing", "mention"])
@pytest.mark.parametrize("mark", ["〔A1 · 原片 999〕", "\n\n指定条件下可行。", "\u202e原片 999"])
def test_decision_service_constraints_display(service_lab, field, mark):
    """TEST-132 / SC-132 即便有独立否决，也不准目标或待追问字段伪造引文或段落。"""
    from knowledge.processor.query_process.agent.routing import Entity
    base = chain("D1")
    if field == "missing":
        delta = {"missing": ("设备" + mark,)}
    elif field == "mention":
        delta = {"entities": (Entity(mention="配件" + mark, status="missing"),)}
    else:
        goal = base.goals[-1]
        delta = {"goals": (*base.goals[:-1], goal.model_copy(update={field: getattr(goal, field) + mark}))}
    out = DecisionService(run(), SamplePlanner()).respond(base.model_copy(update=delta))
    assert not service_lab.calls and not out.attempts and not out.eligible
    assert mark not in out.text and "原片" not in out.text and "指定条件下可行" not in out.text


@pytest.mark.parametrize("change", [
    "single", "separate", "swap_ports", "host", "role", "left_role", "mention", "duplicate",
    "drop_conditions", "unscoped", "repeat_goal", "reused_key", "three", "unknown",
])
def test_b1_binding_invalid(service_lab, change):
    """TEST-139 / SC-139 不允许丢失同时输出前提、角色或目标。拒绝早于规划和派发。"""
    intent = chain("D2")
    goals, entities = list(intent.goals), list(intent.entities)
    delta = {}
    if change in ("single", "separate"):
        attr = "HDMI 输出" if change == "single" else "HDMI 与 VGA 分别输出"
        goals[1] = goals[1].model_copy(update={"attribute": attr})
    elif change == "swap_ports":
        for i, j in ((2, 3), (3, 2)):
            goals[i] = goals[i].model_copy(update={"attribute": intent.goals[j].attribute})
    elif change == "host":
        goals[0] = goals[0].model_copy(update={"attribute": "单路输出"})
    elif change == "role":
        entities[1] = entities[1].model_copy(update={"role": "product"})
    elif change == "left_role":
        entities[2] = entities[2].model_copy(update={"role": "accessory"})
    elif change == "mention":
        entities[1] = entities[1].model_copy(update={"mention": "D1"})
    elif change == "duplicate":
        entities.append(entities[1])
    elif change in ("drop_conditions", "unscoped"):
        delta = {"conditions": (), "question": "H1 经 D1 连接 S1 和 S2，1080p 120Hz 可行吗？"}
        if change == "unscoped":
            goals = [g.model_copy(update={"condition": ""}) for g in goals]
    elif change == "reused_key":
        goals[0] = goals[0].model_copy(update={"key": goals[1].key})
    else:
        intent = resolve_decision("A1 和 B2 的接口")
        goals, entities = list(intent.goals), list(intent.entities)
        if change == "three":
            entities.append(entities[0].model_copy(update={"name": "B1", "mention": "B1"}))
            goals.append(goals[0].model_copy(update={"item": "B1", "key": "g3"}))
            delta["question"] = "A1 和 B2 和 B1 的接口"
        elif change == "unknown":
            goals[1] = goals[1].model_copy(update={"attribute": "供电"})
        else:
            goals.append(goals[0].model_copy(update={"key": "g3"}))
    service = DecisionService(run(), SamplePlanner())
    out = service.respond(intent.model_copy(update=dict(delta, goals=tuple(goals), entities=tuple(entities))))
    assert (out.code, out.reason) == ("failed", "invalid_intent")
    assert not out.attempts and not out.citations and not out.eligible
    assert not service_lab.calls and not service.budget.calls


@pytest.mark.parametrize("intent,code,count", [
    (chain("D1"), "no", 4), (chain("D2"), "yes", 4),
    (resolve_decision("A1 和 B2 的接口"), "facts", 2),
    (resolve_decision("A1 有哪些接口？"), "facts", 1),
])
def test_b1_binding_order(service_lab, intent, code, count):
    """TEST-139 / SC-139 使用目标指向的设备匹配必要能力，规划前的目标顺序无关。"""
    out = DecisionService(run(), SamplePlanner()).respond(
        intent.model_copy(update={"goals": intent.goals[::-1]}))
    assert (out.code, out.attempts, out.eligible) == (code, count, True)
    assert len(out.citations) == count


@pytest.mark.parametrize("dock,affected,expected", [
    ("D2", "D2", "failed"), ("D1", "D1", "failed"), ("D1", "S1", "no"),
])
@pytest.mark.parametrize("side", ["支持", "不支持", "可实现"])
def test_b1_collision_quarantine(service_lab, monkeypatch, dock, affected, expected, side):
    """TEST-140 / SC-140 同号异文污染整个目标，不让剩余片冒充确定事实或送裁判。"""
    from knowledge.test.query.decision_samples import ATTR, chapters

    original = service_lab.entry
    def entry(name, text):
        doc = original(name, text)
        if name == affected and not text.startswith("说明书。"):
            doc["chunk_id"] = 999
        return doc

    def catalog(name, channel):
        if name != affected:
            return chapters(name, channel)
        proof = f"{name} 在 1080p 75Hz 下{{}} {ATTR[name]}。"
        return [proof.format("支持"), proof.format("不支持"), "说明书。" + proof.format(side)]

    service_lab.catalog = catalog
    monkeypatch.setattr(service_lab, "entry", entry)
    judge = ChangingJudge("supports")
    service = DecisionService(run(), SamplePlanner(), judge=judge, verifier=ConfirmReview())
    result = service.respond(chain(dock))
    assert (result.code, result.eligible, result.attempts) == (expected, False, 4)
    assert not judge.calls and "重试" in result.text
    assert all(not c.text.startswith(affected + " ") for c in result.citations)
    if expected == "no":
        assert "不可行" in result.text and "S1 的资料暂时无法读取" in result.text
        assert {c.goal for c in result.citations} == {"g1", "g2", "g4"}
    else:
        assert not result.citations
