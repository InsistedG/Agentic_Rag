"""计划准入与并发调度的独立验证。"""
import json

import pytest

from knowledge.processor.query_process.agent.planning import Plan, Step, make_plan, validate_plan
from knowledge.processor.query_process.agent.routing import Intent, Goal, Entity


def query(*items):
    return Intent(question="、".join(items) + " 有哪些接口？",
                  entities=tuple(Entity(mention=i, name=i) for i in items),
                  goals=tuple(Goal(item=i, key=f"g{n}", attribute="接口") for n, i in enumerate(items, 1)))


def plan_for(*items):
    return Plan(version=1, steps=tuple(Step(key=f"s{i}", goal=f"g{i}") for i, _ in enumerate(items, 1)))


@pytest.mark.parametrize("edit", [
    {"version": 2}, {"version": True}, {"version": -1}, {"steps": []},
    {"extra": "x"}, {"steps": [{"key": "s", "goal": "g1"}]},
    {"steps": [{"key": "s", "goal": "g1"}, {"key": "s", "goal": "g2"}]},
    {"steps": [{"key": "a", "goal": "g2"}, {"key": "b", "goal": "g3"}]},
])
def test_plan_contract_reject(edit):
    """TEST-079 / SC-079 版本、漏项、重复与额外字段。"""
    raw = {**plan_for("A1", "B2").model_dump(mode="json"), **edit}
    with pytest.raises(ValueError):
        validate_plan(Plan.model_validate_json(json.dumps(raw)), query("A1", "B2"), 8)


@pytest.mark.parametrize("extra", [
    {"tool": "web"}, {"tool": "write"}, {"tool": "unknown"}, {"key": ""},
    {"url": "example.invalid"}, {"filter": "x"}, {"task_id": "x"}, {"limit": 999},
    {"query": "x"}, {"after": [1]},
])
def test_plan_contract_args(extra):
    """TEST-079 / SC-079 拒绝模型提供任意参数。"""
    raw = {"version": 1, "steps": [{"key": "a", "goal": "g1", **extra}]}
    with pytest.raises(ValueError):
        validate_plan(Plan.model_validate_json(json.dumps(raw)), query("A1"), 8)


@pytest.mark.parametrize(("count", "cap"), [(9, 12), (3, 2), (1, 0), (1, True), (2, 1.5)])
def test_plan_contract_limit(count, cap):
    """TEST-079 / SC-079 硬上限与当前剩余权限同时生效。"""
    items = [f"A{n}" for n in range(count)]
    with pytest.raises(ValueError):
        validate_plan(plan_for(*items), query(*items), cap)


def test_plan_contract_positive():
    """TEST-079 / SC-079 单任务快速计划与边界 8。"""
    items = [f"A{n}" for n in range(8)]
    plan = plan_for(*items)
    assert validate_plan(plan, query(*items), 8) == plan
    fast = make_plan(query("A1"), "fast", None, 1)
    assert len(fast.steps) == 1 and fast.steps[0].tool == "embedding"
    for state in (query("A1", "B2"), query('"'), query("X\\Y"),
                  query("A1").model_copy(update={"missing": ("D",)})):
        with pytest.raises(ValueError):
            make_plan(state, "fast", None, 1)


def test_plan_contract_scope():
    """TEST-079 / SC-079 事实必须属于已确认对象，不能丢弃已知设备。"""
    intent = query("A1", "B2")
    for goals in (intent.goals[:1], intent.goals * 2,
                  (intent.goals[0].model_copy(update={"item": "X"}), intent.goals[1])):
        with pytest.raises(ValueError):
            validate_plan(plan_for("A1", "B2"), intent.model_copy(update={"goals": goals}), 8)

def diamond():
    return Plan(version=1, steps=(
        Step(key="d", goal="g4", after=("b", "c")),
        Step(key="c", goal="g3", after=("a",)),
        Step(key="b", goal="g2", after=("a",)),
        Step(key="a", goal="g1"),
    ))


@pytest.mark.parametrize(("x", "y", "z"), [
    (("x",), (), ()), (("missing",), (), ()), (("y",), ("x",), ()),
    (("y",), ("z",), ("x",)), (("y", "y"), (), ()),
])
def test_plan_dag_invalid(x, y, z):
    """TEST-080 / SC-080 非法前置和环。"""
    plan = Plan(version=1, steps=tuple(
        Step(key=k, goal="g" + str(i+1), after=after)
        for i, (k, after) in enumerate(zip("xyz", (x, y, z)))))
    with pytest.raises(ValueError):
        validate_plan(plan, query("X", "Y", "Z"), 3)


def test_plan_dag_wave():
    """TEST-080 / SC-080 满足所有前置，完成后无新动作。"""
    from knowledge.processor.query_process.agent.planning import wave
    plan = validate_plan(diamond(), query("A", "B", "C", "D"), 4)
    assert wave(plan, {}, 4) == (("a",), ())
    assert wave(plan, {"a": "ok"}, 1) == (("b",), ())
    assert wave(plan, {"a": "ok"}, 2) == (("b", "c"), ())
    assert wave(plan, {"a": "ok", "b": "ok"}, 4) == (("c",), ())
    assert wave(plan, {"a": "ok", "b": "ok", "c": "ok"}, 4) == (("d",), ())
    assert wave(plan, dict.fromkeys("abcd", "ok"), 4) == ((), ())
    for statuses, width in [({"x": "ok"}, 2), ({"a": "done"}, 1), ({}, 0), ({}, True), ({}, 5)]:
        with pytest.raises(ValueError):
            wave(plan, statuses, width)


@pytest.mark.parametrize("status", ["error", "timeout", "empty", "skipped"])
def test_plan_dag_failure(status):
    """TEST-080 / SC-080 传递阻塞且不误阻独立分支。"""
    from knowledge.processor.query_process.agent.planning import wave
    assert wave(diamond(), {"a": status}, 4) == ((), ("b", "c", "d"))
    assert wave(diamond(), {"a": "ok", "b": status}, 4) == (("c",), ("d",))


def test_plan_dag_reducer():
    """TEST-080 / SC-080 同键异值拒绝，归并无别名，序列化稳定。"""
    from knowledge.processor.query_process.agent.planning import merge_rows
    a, b = {"a": {"status": "ok"}}, {"b": {"status": "empty"}}
    ab = merge_rows(a, b)
    assert json.dumps(ab) == json.dumps(merge_rows(b, a)) == json.dumps(merge_rows(ab, a))
    ab["a"]["status"] = "timeout"
    assert a["a"]["status"] == "ok"
    with pytest.raises(ValueError):
        merge_rows(a, ab)

class Client:
    def __init__(self, payload, reason="stop"):
        self.payload = payload
        self.reason = reason
        self.seen = []

    def invoke(self, messages):
        from types import SimpleNamespace
        self.seen.append(messages)
        if isinstance(self.payload, Exception):
            raise self.payload
        return SimpleNamespace(content=self.payload, response_metadata={"finish_reason": self.reason})


def test_plan_model_dynamic():
    """TEST-081 / SC-081 动态计划来自实际结构化消息，不依赖静态模板。"""
    from knowledge.processor.query_process.agent.model import StructuredModel
    intent = query("A", "B", "C", "D")
    for plan in (diamond(), plan_for("A", "B", "C", "D")):
        client = Client(plan.model_dump_json())
        assert make_plan(intent, "agentic", StructuredModel(client), 4) == plan
        assert len(client.seen) == 1
        data = json.loads(client.seen[0][1].content)
        assert set(data) == {"question", "goals", "max_tasks", "conditions"}
        assert data["max_tasks"] == 4
        assert [g["key"] for g in data["goals"]] == ["g1", "g2", "g3", "g4"]


@pytest.mark.parametrize(("payload", "reason"), [
    (diamond().model_dump_json(), "length"),
    (diamond().model_dump_json(), "content_filter"),
    (diamond().model_dump_json().replace('"version":1', '"version":2,"version":1'), "stop"),
    ("[]", "stop"), ("x" * 65537, "stop"), (TimeoutError("PRIVATE"), "stop"),
    (RuntimeError("PRIVATE"), "stop"), (None, "stop"), ("{}PRIVATE", "stop"),
], ids=["truncated", "filtered", "duplicate", "list", "oversize", "timeout", "client", "null", "malformed"])
def test_plan_model_invalid(payload, reason):
    """TEST-081 / SC-081 畸形、截断、内容过滤和失败零重试。"""
    from knowledge.processor.query_process.agent.model import StructuredModel
    client = Client(payload, reason)
    with pytest.raises(ValueError, match="^model_invalid$") as exc:
        StructuredModel(client).ask("plan", {}, Plan)
    assert len(client.seen) == 1 and "PRIVATE" not in str(exc.value)


def test_plan_model_check():
    """TEST-081 / SC-081 调用前和返回后检查截止及撤销。"""
    from knowledge.processor.query_process.agent.model import StructuredModel
    client = Client(diamond().model_dump_json())
    model = StructuredModel(client)
    def closed():
        raise TimeoutError
    model.check = closed
    with pytest.raises(TimeoutError):
        model.ask("plan", {}, Plan)
    assert not client.seen
    model.check = lambda: closed() if client.seen else None
    with pytest.raises(TimeoutError):
        model.ask("plan", {}, Plan)
    assert len(client.seen) == 1
