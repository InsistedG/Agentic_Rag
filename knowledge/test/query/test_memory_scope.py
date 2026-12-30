"""真实 Session 控制与合成身份。"""
import pytest
from fastapi import HTTPException

from knowledge.api.query_access import Session, session_for
from knowledge.processor.query_process.memory.contracts import Access, Consent, Working


def test_memory_scope_owner(controls):
    """TEST-101 / SC-101 每次访问前后校验归属，凭证变更后拒绝结果。"""
    a = session_for("alice", None)
    with Access(a).guard() as scope:
        assert scope.key == a.scope and scope.layer == "session"
        assert scope.principal != "alice" and len(scope.principal) == 64
    with pytest.raises(HTTPException):
        with Access(Session("bob", a.sid, 1)).guard():
            pytest.fail("forged actor reached content")
    with pytest.raises(HTTPException):
        with Access(a).guard():
            controls.docs[a.sid]["generation"] += 1
    with pytest.raises(HTTPException):
        with Access(a).guard():
            pytest.fail("late write")


@pytest.mark.parametrize("layer", ["user", "working", "system", "", None])
def test_memory_scope_anonymous(controls, layer):
    """TEST-101 / SC-101 未签发 User 权限，禁止默认降级为其他作用域。"""
    with pytest.raises(PermissionError):
        with Access(session_for("alice", None)).guard(layer):
            pytest.fail("unexpected grant")


def test_memory_scope_user(controls):
    """TEST-101 / SC-101 相同同意版本才可跨会话，主体变化或授权失效即拒绝。"""
    a, b = session_for("alice", None), session_for("alice", None)
    rights = [Consent(actor="alice", user="trusted", revision=1)]
    def bind(s):
        return Access(s, consent=lambda actor: rights[0])

    with bind(a).guard() as x, bind(b).guard() as y:
        assert x.key != y.key and x.principal == y.principal
    with bind(a).guard("user") as first, bind(b).guard("user") as other:
        assert first == other and first.key not in (a.scope, b.scope)
        assert "trusted" not in repr(first) and "alice" not in repr(first)
    with pytest.raises(PermissionError):
        with bind(session_for("bob", None)).guard("user"):
            pytest.fail("mismatched grant")
    with pytest.raises(PermissionError):
        with bind(a).guard("user"):
            rights[0] = Consent(actor="alice", user="trusted", revision=2)
    with bind(a).guard("user") as fresh:
        assert fresh.key != first.key
    rights[0] = None
    with pytest.raises(PermissionError):
        with bind(a).guard("user"):
            pytest.fail("revoked")


@pytest.mark.parametrize("fail", [True, False])
def test_memory_scope_working(controls, fail):
    """TEST-101 / SC-101 成功和异常出口均丢弃工作值，不允许同一对象重复使用。"""
    w = Working(Access(session_for("alice", None)))
    try:
        with w:
            w.value = "A1"
            assert w.value == "A1"
            if fail:
                raise TimeoutError
    except TimeoutError:
        assert fail
    assert w.value is None
    with pytest.raises(RuntimeError):
        with w:
            pytest.fail("reuse")

@pytest.mark.parametrize("change", [
    {"item": "支持 HDMI"}, {"item": ""}, {"item": "A1\n"}, {"condition": "可用"},
    {"host": "H1"}, {"item": "A" * 65}, {"item": "A1", "mode": "1080p 75Hz"},
    {"kind": "setup"}, {"kind": "pending"}, {"item": "设备甲"}, {"item": "X;delete"},
])
def test_memory_eligibility_fields(change):
    """TEST-102 / SC-102 记忆只接受明确定义的目标，不保存任意原文和判断。"""
    from knowledge.processor.query_process.memory.contracts import Target
    with pytest.raises(ValueError):
        Target(**dict({"kind": "single", "item": "A1"}, **change))


@pytest.mark.parametrize("edit", [{"mode": "4K"}, {"item": ""}, {"left": "S2"},
                                  {"item": "D1", "kind": "pending"}, {"host": "H 1"}])
def test_memory_eligibility_setup(edit):
    """TEST-102 / SC-102 暂存追问不得暗填扩展坞，组合必须完整。"""
    from knowledge.processor.query_process.memory.contracts import Target
    base = dict(kind="setup", item="D1", host="H1", left="S1", right="S2", mode="1080p 75Hz")
    with pytest.raises(ValueError):
        Target(**{**base, **edit})


@pytest.mark.parametrize("user,assistant", [("", "a"), ("u", ""), ("x", "x"), ("\n", "a")])
def test_memory_eligibility_source(user, assistant):
    """TEST-102 / SC-102 两个独立的来源消息键不可缺失。"""
    from knowledge.processor.query_process.memory.contracts import Source
    with pytest.raises(ValueError):
        Source(user=user, assistant=assistant)


def test_memory_eligibility_outcomes(isolated, monkeypatch):
    """TEST-102 / SC-102 合格终态才能更新，追问只保存短期会话目标。"""
    from dataclasses import replace
    from knowledge.processor.query_process.memory.contracts import Target, qualifies
    from knowledge.processor.query_process.agent.service import DecisionService, Outcome
    from knowledge.test.query.agent_samples import SamplePlanner
    from knowledge.test.query.decision_samples import DecisionLab, chain, resolve_decision
    from knowledge.test.query.test_agent_tools import run
    DecisionLab().install(monkeypatch)
    one = Target(kind="single", item="A1")
    setup = Target(kind="setup", item="D1", host="H1", left="S1", right="S2", mode="1080p 75Hz")
    pending = Target(**{**setup.model_dump(), "kind": "pending", "item": ""})
    question = Outcome("clarify", "请补充扩展坞", "clarify")
    assert qualifies(pending, question, explicit=True)
    assert not qualifies(pending, question, explicit=True, layer="user")
    assert not qualifies(one, question, explicit=True)
    facts = DecisionService(run(), SamplePlanner()).respond(resolve_decision("A1 有哪些接口"))
    decision = DecisionService(run(), SamplePlanner()).respond(chain())
    for value, good in [(one, facts), (setup, decision)]:
        assert qualifies(value, good, explicit=True)
        assert not qualifies(value, good, explicit=False)
        assert not qualifies(value, good, explicit=1)
        assert not qualifies(value, good, explicit=True, layer="unknown")
        for bad in [replace(good, code="failed"), replace(good, eligible=False),
                    replace(good, citations=()), replace(good, text=""), replace(good, text="残稿")]:
            assert not qualifies(value, bad, explicit=True)
    assert not qualifies(one.model_copy(update={"item": "B1"}), facts, explicit=True)
    assert not qualifies(setup.model_copy(update={"mode": "1080p 60Hz"}), decision, explicit=True)
    assert not qualifies(setup.model_copy(update={"item": "D2"}), decision, explicit=True)
    assert not qualifies(setup, facts, explicit=True)
    assert not qualifies(one, decision, explicit=True)


@pytest.fixture
def b1_outcome(isolated, monkeypatch):
    from knowledge.processor.query_process.memory.contracts import Target
    from knowledge.processor.query_process.agent.service import DecisionService
    from knowledge.test.query.agent_samples import SamplePlanner
    from knowledge.test.query.decision_samples import DecisionLab, chain, resolve_decision
    from knowledge.test.query.test_agent_tools import run

    DecisionLab().install(monkeypatch)

    def evaluate(item="D2", *, reverse=False):
        if item == "A1":
            target = Target(kind="single", item=item)
            intent = resolve_decision("A1 的接口")
        else:
            target = Target(kind="setup", item=item, host="H1", left="S1", right="S2", mode="1080p 75Hz")
            intent = chain(item)
        if reverse:
            intent = intent.model_copy(update={"goals": intent.goals[::-1]})
        result = DecisionService(run(), SamplePlanner()).respond(intent)
        assert result.eligible and result.citations
        return target, result

    return evaluate


@pytest.mark.parametrize("item,code", [("D1", "no"), ("D2", "yes"), ("D4", "no"), ("A1", "facts")])
def test_b1_eligibility_verdict(b1_outcome, item, code):
    """TEST-144 / SC-144 允许等价目标换序，禁止反转已核验的结论。"""
    from dataclasses import replace
    from knowledge.processor.query_process.memory.contracts import qualifies
    target, outcome = b1_outcome(item, reverse=True)
    assert outcome.code == code and qualifies(target, outcome, explicit=True)
    for altered in {"facts", "yes", "no"} - {code}:
        assert not qualifies(target, replace(outcome, code=altered), explicit=True)


@pytest.mark.parametrize("mutation", ["host", "screens", "attribute", "polarity", "goal", "semantic"])
def test_b1_eligibility_assignment(b1_outcome, mutation):
    """TEST-144 / SC-144 同一设备集合也必须按角色、能力、目标和支持方向核实。"""
    from dataclasses import replace
    from knowledge.processor.query_process.memory.contracts import qualifies

    target, outcome = b1_outcome()
    if mutation == "host":
        target = target.model_copy(update={"host": target.item, "item": target.host})
    elif mutation == "screens":
        target = target.model_copy(update={"left": target.right, "right": target.left})
    else:
        dock = next(c for c in outcome.citations if c.text.startswith("D2 "))
        changed = dock.model_copy(update={
            "attribute": {"text": dock.text.replace("同时输出", "分别输出")},
            "polarity": {"polarity": "refutes"},
            "goal": {"goal": next(c.goal for c in outcome.citations if c != dock)},
            "semantic": {"semantic": True},
        }[mutation])
        outcome = replace(outcome, text=outcome.text.replace(dock.text, changed.text),
                          citations=tuple(changed if c == dock else c for c in outcome.citations))
    assert not qualifies(target, outcome, explicit=True)


@pytest.mark.parametrize("mutation", [
    "run", "snapshot", "web", "key", "version", "digest", "start", "end", "id", "duplicate",
    "heading", "misplaced_id", "extra_text", "extra_clip", "none",
])
def test_b1_eligibility_sources(b1_outcome, mutation):
    """TEST-144 / SC-144 同题另一轮的引用、错配编号和不完整的原片身份均不得交付。"""
    from dataclasses import replace
    import json
    from knowledge.processor.query_process.memory.contracts import qualifies

    target, outcome = b1_outcome()
    first, second, *rest = outcome.citations
    text = outcome.text
    if mutation == "run":
        _, other = b1_outcome()
        first = next(c for c in other.citations if c.text == first.text)
        assert first.key != outcome.citations[0].key
    elif mutation in ("snapshot", "web", "version"):
        key = json.loads(first.key)
        key[{"snapshot": 2, "web": 1, "version": 3}[mutation]] = mutation
        first = first.model_copy(update={"key": json.dumps(key, separators=(",", ":"))})
    elif mutation == "duplicate":
        rest.append(first)
    elif mutation == "extra_clip":
        text += "\n\n" + text.split("\n\n")[-1]
    elif mutation == "extra_text":
        text += "\n\n其他组合均可行。"
    elif mutation == "heading":
        text = text.replace("指定条件下可行", "指定接法不可行")
    elif mutation == "misplaced_id":
        text = text.replace(first.chunk_id, "_tmp_").replace(second.chunk_id, first.chunk_id)
        text = text.replace("_tmp_", second.chunk_id)
    elif mutation == "none":
        first = None
    else:
        first = first.model_copy(update={
            "digest": {"digest": "bad"}, "key": {"key": "{}"}, "start": {"start": -1},
            "end": {"end": first.end - 1}, "id": {"chunk_id": second.chunk_id},
        }[mutation])
    altered = replace(outcome, text=text, citations=(first, second, *rest))
    assert not qualifies(target, altered, explicit=True)


@pytest.mark.parametrize("layer", ["session", "user"])
def test_b1_eligibility_write(controls, b1_outcome, layer):
    """TEST-144 / SC-144 错位回执不产生任何版本，正确回执仍可用相同来源落库一次。"""
    from dataclasses import replace
    from knowledge.processor.query_process.memory.contracts import Source
    from knowledge.processor.query_process.memory.manager import MemoryManager
    from knowledge.processor.query_process.memory.provider import LocalProvider

    target, outcome = b1_outcome()
    manager = MemoryManager(LocalProvider())
    grant = Consent(actor="a", user="trusted", revision=1)
    access = Access(session_for("a", None), consent=lambda _: grant)
    source = Source(user="u1", assistant="a1")

    def write(value):
        return manager.write(access, 0, source, target, value, explicit=True, layer=layer)

    try:
        before = manager.read(access, layer=layer)
        assert write(replace(outcome, code="no")).status == "rejected"
        assert manager.read(access, layer=layer) == before
        assert write(outcome).status == "written" and write(outcome).status == "duplicate"
        saved = manager.read(access, layer=layer)
        assert saved.target == target and saved.version == 1
    finally:
        manager.provider.close()
