"""有限补查、重规划与停止策略。"""
import pytest

from knowledge.processor.query_process.agent.controller import choose
from knowledge.processor.query_process.agent.grading import grade
from knowledge.processor.query_process.agent.planning import Plan, Step
from knowledge.test.query.test_grading import source, POS, NEG
from knowledge.test.query.test_evidence_pool import result


def choice(*texts, status="empty", extra=(), attempts=True, **kwargs):
    args = source(*texts)
    a = result("embedding", task="a").attempt.model_copy(update={"status": status})
    return choose(grade(*args), args[1], (a, *extra) if attempts else (), **kwargs)


@pytest.mark.parametrize(("texts", "opts", "reason"), [
    ((POS,), {}, "yes"), ((NEG,), {}, "no"), ((POS, NEG), {}, "conflict"),
    ((), {"status": "timeout"}, "failed"), ((), {"status": "error"}, "failed"),
    ((), {"remaining": 0}, "budget"), ((), {"rounds": 0}, "round_limit"),
    ((), {"used_rounds": 2}, "round_limit"), ((), {"progress": False}, "no_progress"),
    ((), {"attempts": False}, "blocked"),
])
def test_loop_policy_stop(texts, opts, reason):
    """TEST-092 / SC-092 停止条件优先于再次发出请求。"""
    decision = choice(*texts, **opts)
    assert decision.reason == reason and decision.steps == ()


def test_loop_policy_unused():
    """TEST-092 / SC-092 缺项只选此前没用的工具，不创建额外逻辑任务。"""
    assert choice().steps == (Step(key="a", goal="dock", tool="hyde"),)
    a = result("hyde", task="a").attempt
    assert choice(extra=(a,), used_rounds=1).steps == (Step(key="a", goal="dock", tool="kg"),)
    b = result("kg", task="a").attempt
    assert choice(extra=(a, b)).reason == "exhausted"


@pytest.mark.parametrize("opts", [{"used_rounds": True}, {"rounds": 3}, {"remaining": -1},
                                  {"remaining": 13}, {"rounds": -1}])
def test_loop_policy_bad(opts):
    """TEST-092 / SC-092 外部超额参数不扩大运行预算。"""
    with pytest.raises(ValueError):
        choice(**opts)


def scenario(monkeypatch, dock="D4", *, rounds=2, budget=12, catalog=None, client=None):
    from knowledge.processor.query_process.agent.controller import Controller
    from knowledge.processor.query_process.agent.graph import AgentGraph
    from knowledge.processor.query_process.agent.model import StructuredModel
    from knowledge.test.query.agent_samples import SamplePlanner
    from knowledge.test.query.decision_samples import DecisionLab, chain
    from knowledge.test.query.test_agent_tools import run
    lab = DecisionLab(catalog) if catalog else DecisionLab()
    lab.install(monkeypatch)
    graph = AgentGraph(run(budget=budget), StructuredModel(client or SamplePlanner()))
    return Controller(graph, rounds=rounds), chain(dock), lab


@pytest.mark.parametrize(("dock", "limit", "rounds", "expected", "calls"), [
    ("D1", 12, 2, "no", 4), ("D2", 12, 2, "yes", 4), ("D5", 12, 2, "conflict", 4),
    ("D4", 12, 2, "no", 5), ("D4", 4, 2, "budget", 4), ("D4", 12, 0, "round_limit", 4),
    ("D3", 12, 2, "no_progress", 5),
])
def test_loop_retrieve_matrix(isolated, monkeypatch, dock, limit, rounds, expected, calls):
    """TEST-093 / SC-093 实际客户端计数，跨轮复用原片，只定向补查扩展坞。"""
    controller, intent, lab = scenario(monkeypatch, dock, rounds=rounds, budget=limit)
    out = controller.invoke(intent)
    assert out.stop == expected
    assert out.rounds == calls - 4 and lab.calls["embedding"] == 4
    assert lab.calls["hyde"] == calls - 4 == lab.calls["hyde_model"]
    assert not lab.calls["answer"]
    assert len(out.attempts) == calls and controller.graph.run.remaining == limit - calls
    assert out.state["usage"]["attempts"] == calls
    if calls == 5:
        assert (out.attempts[-1].task, out.attempts[-1].round) == ("t1", 2)
        assert len({a.run_ref for a in out.attempts}) == 1
        assert len(out.state["pool"]["hits"]) == 5
        assert len(out.state["pool"]["evidence"]) == (4 if dock == "D3" else 5)
        if dock == "D3":
            assert len(out.state["rankings"]["t1"]["selected"]) == 1
        else:
            assert out.grades[1].status == "refutes"


class Replanner:
    def __init__(self, mode):
        self.mode = mode
        self.payloads = []
        self.hook = lambda: None

    def invoke(self, messages):
        import json
        from types import SimpleNamespace
        from knowledge.test.query.agent_samples import SamplePlanner
        body = json.loads(messages[-1].content)
        if "allowed" not in body:
            return SamplePlanner().invoke(messages)
        self.hook()
        self.payloads.append(body)
        steps = [dict(x) for x in body["allowed"]]
        if self.mode == "cycle":
            steps[0]["after"] = [steps[0]["key"]]
        if self.mode == "covered":
            steps[0].update(goal="g1", key="t0")
        if self.mode in ("web", "hyde"):
            steps[-1]["tool"] = self.mode
        if self.mode == "overflow":
            steps *= 9
        if self.mode == "chain":
            steps[-1]["after"] = [steps[0]["key"]]
        return SimpleNamespace(content=json.dumps({"version": 1, "steps": steps}),
                               response_metadata={"finish_reason": "stop"})


def progressive(name, channel):
    from knowledge.test.query.decision_samples import chapters
    if (name == "S1" and channel == "embedding") or (name in ("D4", "S2") and channel != "kg"):
        return []
    return chapters(name, channel)


@pytest.mark.parametrize("mode", ["cycle", "covered", "web", "hyde", "overflow", "chain"])
def test_loop_replan_delta(isolated, monkeypatch, mode):
    """TEST-094 / SC-094 首次补查恢复 S1，第二次仅允许扩展坞和 S2 的 KG 查询。"""
    client = Replanner(mode)
    controller, intent, lab = scenario(monkeypatch, client=client, catalog=progressive)
    out = controller.invoke(intent)
    assert len(client.payloads) == 1
    data = client.payloads[0]
    assert {s["goal"] for s in data["allowed"]} == {"g2", "g4"}
    assert {s["tool"] for s in data["allowed"]} == {"kg"}
    assert lab.calls["embedding"] == 4 and lab.calls["hyde"] == 3
    if mode == "chain":
        assert out.stop == "no" and out.rounds == 2
        assert out.grades[1].status == "refutes" and out.grades[-1].status == "supports"
        assert lab.calls["kg_load"] == 2 and controller.graph.run.remaining == 3
        assert [(a.task, a.round) for a in out.attempts[-2:]] == [("t1", 3), ("t3", 3)]
    else:
        assert out.stop == "replan_rejected" and lab.calls["kg_model"] == 0
        assert len(out.attempts) == 7


@pytest.mark.parametrize("budget", [4, 5, 7, 8, 9, 12])
def test_loop_replan_budget(isolated, monkeypatch, budget):
    """TEST-094 / SC-094 每次按剩余授权取子集，增量不重置轮次和全局预算。"""
    client = Replanner("ok")
    controller, intent, lab = scenario(monkeypatch, budget=budget, catalog=progressive, client=client)
    out = controller.invoke(intent)
    assert out.rounds <= 2 and len(client.payloads) <= 1
    assert len(out.attempts) == min(9, budget)
    assert controller.graph.run.remaining == budget - len(out.attempts)
    assert len({(a.task, a.channel) for a in out.attempts}) == len(out.attempts)
    assert len({a.run_ref for a in out.attempts}) == 1


def test_loop_replan_cancel(isolated, monkeypatch):
    """TEST-094 / SC-094 增量计划返回时已撤销，新增工具不得派发。"""
    client = Replanner("ok")
    controller, intent, lab = scenario(monkeypatch, catalog=progressive, client=client)
    client.hook = controller.graph.run.cancelled.set
    with pytest.raises(ValueError, match="cancelled"):
        controller.invoke(intent)
    assert lab.calls["kg_model"] == 0


def test_loop_policy_blocked():
    """TEST-092 / SC-092 有同目标成功分支也不得补派被前置条件阻塞的渠道。"""
    args = source()
    plan = Plan(version=1, steps=(
        Step(key="a", goal="dock"),
        Step(key="blocked", goal="dock", tool="hyde", after=("a",)),
    ))
    empty = result("embedding", task="a").attempt
    action = choose(grade(*args), plan, (empty,))
    assert all(s.tool != "hyde" for s in action.steps)
    assert action.reason == "blocked" or [s.tool for s in action.steps] == ["kg"]
