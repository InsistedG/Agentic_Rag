"""SC-175 首轮规划按实际发送的指令、Schema、输入和模型响应核对。"""
import json

import pytest

from knowledge.processor.query_process.agent.context import Budget
from knowledge.processor.query_process.agent.model import StructuredModel
from knowledge.processor.query_process.agent.planning import Plan, make_plan
from knowledge.test.query.test_agent_plan import Client, diamond, plan_for, query


@pytest.mark.parametrize("limit", [4, 7, 8, 12])
def test_planner_protocol_prompt(isolated, limit):
    """TEST-175 / SC-175 指令说明版本、全覆盖、去重和依赖，剩余限额只取现有字段。"""
    intent = query("A1", "B1", "B2", "C1")
    client, budget = Client(diamond().model_dump_json()), Budget()
    result = make_plan(intent, "agentic", StructuredModel(client, budget=budget), limit)
    assert result == diamond() and budget.calls == len(client.seen) == 1
    system, user = client.seen[0]
    assert (system.type, user.type) == ("system", "human")
    prompt = system.content.split("{", 1)[0].replace(" ", "")
    assert "版本1" in prompt and "任务≤max_tasks" in prompt
    assert "key与(goal,tool)唯一" in prompt and "goal覆盖各目标key" in prompt
    assert "after" in prompt and "先成功" in prompt
    assert json.loads(user.content) == {
        "question": intent.question, "goals": [goal.model_dump() for goal in intent.goals],
        "conditions": [], "max_tasks": min(8, limit),
    }


def test_planner_protocol_schema(isolated):
    """TEST-175 / SC-175 实际消息中的 Schema 标明唯一整数版本、非空任务和静态上限。"""
    client = Client(plan_for("A1", "B2").model_dump_json())
    make_plan(query("A1", "B2"), "agentic", StructuredModel(client), 2)
    system = client.seen[0][0].content
    schema = json.loads(system[system.index("{"):])
    assert set(schema["required"]) == {"version", "steps"}
    assert schema["additionalProperties"] is False
    version, steps = (schema["properties"][k] for k in ("version", "steps"))
    assert version["type"] == "integer" and version.get("minimum") == version.get("maximum") == 1
    assert (steps.get("minItems"), steps.get("maxItems")) == (1, 8)


@pytest.mark.parametrize("value", [True, False, 1.0, "1", None, 0, 2, -1])
def test_planner_protocol_version(isolated, value):
    """TEST-175 / SC-175 直接解析和经过模型协议均严格拒绝非整数 1 的版号。"""
    body = dict(plan_for("A1").model_dump(mode="json"), version=value)
    raw = json.dumps(body)
    with pytest.raises(ValueError):
        Plan.model_validate_json(raw)
    client = Client(raw)
    with pytest.raises(ValueError, match="^model_invalid$"):
        make_plan(query("A1"), "agentic", StructuredModel(client), 1)
    assert len(client.seen) == 1


@pytest.mark.parametrize("count", [0, 9])
def test_planner_protocol_task_count(isolated, count):
    """TEST-175 / SC-175 结构校验本身拒绝空计划和超过八项的计划。"""
    tasks = [{"key": f"t{i}", "goal": f"g{i}"} for i in range(count)]
    with pytest.raises(ValueError):
        Plan.model_validate_json(json.dumps({"version": 1, "steps": tasks}))


@pytest.mark.parametrize("change", ["missing", "duplicate_key", "duplicate_tool", "cycle", "over_budget"])
def test_planner_protocol_graph(isolated, change):
    """TEST-175 / SC-175 Schema 允许的结构仍须检查目标、依赖、重复动作和本轮上限。"""
    body = plan_for("A1", "B2").model_dump(mode="json")
    tasks = body["steps"]
    if change == "missing":
        tasks.pop()
    elif change == "duplicate_key":
        tasks[1]["key"] = tasks[0]["key"]
    elif change == "duplicate_tool":
        tasks.append({"key": "extra", "goal": "g1"})
    elif change == "cycle":
        tasks[0]["after"], tasks[1]["after"] = ["s2"], ["s1"]
    else:
        tasks.append({"key": "extra", "goal": "g1", "tool": "kg"})
    client = Client(json.dumps(body))
    with pytest.raises(ValueError):
        make_plan(query("A1", "B2"), "agentic", StructuredModel(client), 2 if change == "over_budget" else 8)
    assert len(client.seen) == 1
