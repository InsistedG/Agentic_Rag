"""TEST-329 / SC-329 检查完整 DAG 的动作权限，不能边派发边拒绝。"""
from copy import deepcopy
from unittest.mock import Mock

import pytest

from knowledge.processor.query_process.agent import graph
from knowledge.processor.query_process.agent.model import StructuredModel
from knowledge.processor.query_process.agent.planning import Plan, Step, validate_plan
from knowledge.test.query.test_agent_graph import lab
from knowledge.test.query.test_agent_plan import Client, plan_for, query
from knowledge.test.query.test_agent_tools import run


_ITEMS = ("A1", "B2")
_INITIAL = frozenset((1, name, "embedding") for name in _ITEMS)


def _observe(monkeypatch, runner):
    calls = Mock(wraps=runner.perform)
    sends = Mock(wraps=graph.Send)
    monkeypatch.setattr(runner, "perform", calls)
    monkeypatch.setattr(graph, "Send", sends)
    return calls, sends


def _batch(tool, after):
    return Plan(version=1, steps=(Step(key="a", goal="g1"),
                                  Step(key="b", goal="g2", tool=tool, after=after)))


@pytest.mark.parametrize("width,after", [(1, ()), (2, ()), (2, ("a",))])
@pytest.mark.parametrize("tool", ["hyde", "kg"])
def test_initial_batch_rejected_before_dispatch(lab, monkeypatch, width, after, tool):
    """合法前置、同波兄弟和宽度限制下的下一波均不可执行。"""
    intent = query(*_ITEMS)
    plan = validate_plan(_batch(tool, after), intent, 2)
    # 目标、轮次、工具单独看都获准，唯独本次组合未获准。
    grants = _INITIAL | {(1, "A1", tool), (2, "B2", tool)}
    runner = run(allowed_actions=grants, budget=2)
    calls, sends = _observe(monkeypatch, runner)
    api = Client(plan.model_dump_json())
    state = graph.AgentGraph(runner, StructuredModel(api), width=width).invoke(intent)
    assert len(api.seen) == 1 and state["stop"] == "plan_rejected"
    assert not state.get("rows") and runner.remaining == 2 and not lab.calls
    calls.assert_not_called()
    sends.assert_not_called()


@pytest.mark.parametrize("dependent_first", [False, True])
def test_additional_action_on_covered_goal_is_checked(lab, monkeypatch, dependent_first):
    """两项目标都已有合法向量动作，不能漏查同一目标的附加动作。"""
    intent = query(*_ITEMS)
    extra = Step(key="extra", goal="g1", tool="hyde", after=("s1", "s2"))
    steps = plan_for(*_ITEMS).steps
    steps = (extra, *steps) if dependent_first else (*steps, extra)
    plan = validate_plan(Plan(version=1, steps=steps), intent, 3)
    runner = run(allowed_actions=_INITIAL, budget=3)
    calls, sends = _observe(monkeypatch, runner)
    agent = graph.AgentGraph(runner, StructuredModel(Client(plan.model_dump_json())))
    assert agent.invoke(intent)["stop"] == "plan_rejected"
    calls.assert_not_called()
    sends.assert_not_called()
    assert runner.remaining == 3 and not lab.calls


@pytest.mark.parametrize("grants", [frozenset(), frozenset({(2, "A1", "embedding")})])
def test_fast_path_obeys_host_scope(lab, monkeypatch, grants):
    runner = run(allowed_actions=grants)
    calls, sends = _observe(monkeypatch, runner)
    state = graph.AgentGraph(runner).invoke(query("A1"))
    assert state["decision"]["path"] == "fast" and state["stop"] == "plan_rejected"
    assert runner.remaining == 12 and not lab.calls
    calls.assert_not_called()
    sends.assert_not_called()


@pytest.mark.parametrize("turn", [2, 3])
@pytest.mark.parametrize("after", [(), ("a",)])
def test_increment_rejected_without_spending_or_losing_receipts(lab, monkeypatch, turn, after):
    """同一位点的合法修正仍能继续，拒绝不能消耗配额、覆盖先前取证或派出兄弟任务。"""
    events = []
    permissions = _INITIAL | {(turn, "A1", "embedding"), (turn, "B2", "hyde"), (5 - turn, "B2", "kg")}
    runner = run(allowed_actions=permissions, observer=events.append, budget=4)
    intent = query(*_ITEMS)
    agent = graph.AgentGraph(runner, StructuredModel(Client(plan_for(*_ITEMS).model_dump_json())))
    first = agent.invoke(intent)
    assert runner.remaining == len(events) == len(first["rows"]) == 2
    saved = deepcopy((events, first, lab.calls))
    calls, sends = _observe(monkeypatch, runner)
    illegal = validate_plan(_batch("kg", after), intent, runner.remaining)
    with pytest.raises(ValueError, match="^unauthorized_action$"):
        agent.increment(intent, illegal, turn)
    calls.assert_not_called()
    sends.assert_not_called()
    assert runner.remaining == 2 and (events, first, lab.calls) == saved

    result = agent.increment(intent, _batch("hyde", after), turn)
    assert runner.remaining == 0 and len(events) == 4 and events[:2] == saved[0]
    assert result["blocked"] == [] and set(result["rows"]) == {"a", "b"}
    assert calls.call_count == sends.call_count == 2 and lab.calls["hyde"] == 1
    assert [row["attempt"]["round"] for row in result["rows"].values()] == [turn, turn]


@pytest.mark.parametrize("restricted", [False, True])
def test_legal_three_rounds_keep_dependencies(lab, monkeypatch, restricted):
    """首轮向量、次轮 HyDE、第三轮图谱。声明顺序与依赖顺序相反，必须先执行后者。"""
    tools = ("embedding", "hyde", "kg")
    grants = frozenset((turn, name, tool) for turn, tool in enumerate(tools, 1) for name in _ITEMS)
    runner = run(allowed_actions=grants, budget=6) if restricted else run(budget=6)
    calls, sends = _observe(monkeypatch, runner)
    intent = query(*_ITEMS)
    plans = [Plan(version=1, steps=(Step(key="b", goal="g2", tool=tool, after=("a",)),
                                   Step(key="a", goal="g1", tool=tool))) for tool in tools]
    agent = graph.AgentGraph(runner, StructuredModel(Client(plans[0].model_dump_json())))
    for turn, plan in enumerate(plans, 1):
        result = agent.invoke(intent) if turn == 1 else agent.increment(intent, plan, turn)
        assert not result.get("stop") and not result["blocked"]
        assert [row["attempt"]["status"] for row in result["rows"].values()] == ["ok", "ok"]
    assert [(call.args[2], call.args[1].item, call.args[0].tool) for call in calls.call_args_list] == [
        (turn, name, tool) for turn, tool in enumerate(tools, 1) for name in _ITEMS]
    assert sends.call_count == 6 and runner.remaining == 0
    assert lab.calls["embedding"] == lab.calls["hyde"] == lab.calls["kg_load"] == 2
