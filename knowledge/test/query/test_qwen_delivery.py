"""TEST-333 / SC-333 只替换规划、向量和重排客户端，不加载模型或启动服务。"""
from collections import Counter
import json
import os
from types import SimpleNamespace
from unittest.mock import Mock

from fastapi.testclient import TestClient
import pytest

from knowledge.processor.query_process.agent.model import structured_messages
from knowledge.processor.query_process.agent.planning import Plan
from knowledge.processor.query_process.agent.tools import ToolRun
from knowledge.test.query import agent_samples, bge_live_preview as live, bge_milvus_probe as probe
from knowledge.test.query.bge_cases import cases
from knowledge.test.query.test_bge_live_preview import _scores
from knowledge.test.query.test_bge_milvus_probe import RecordedIndex
from knowledge.test.query.test_query_delivery import events


class Planner:
    """每次生成独立任务编号，便于核对工具实际执行的是哪一份计划。"""

    def __init__(self, fault="", fail_at=1):
        self.fault, self.fail_at = fault, fail_at
        self.requests = []

    def invoke(self, messages):
        self.requests.append(messages)
        number = len(self.requests)
        data = json.loads(messages[-1].content)
        steps = [dict(key=f"call{number}-{g['key']}", goal=g["key"], tool="embedding")
                 for g in data["goals"]]
        steps[-1]["after"] = [steps[0]["key"]]
        fault = self.fault if number == self.fail_at else ""
        if fault in ("kg", "hyde"):
            steps[-1]["tool"] = fault
        elif fault == "missing":
            steps.pop()
        elif fault == "cycle":
            steps[0]["after"] = [steps[-1]["key"]]
        elif fault == "exception":
            raise RuntimeError("PRIVATE_PLANNER_FAILURE")
        body = json.dumps(dict(version=1, steps=steps))
        if fault == "invalid":
            body = "PRIVATE_PLANNER_FAILURE"
        elif fault == "overflow":
            body += " " * 2048
        reason = "length" if fault == "cut" else "stop"
        return SimpleNamespace(content=body, response_metadata={"finish_reason": reason})


class FalsePlanner(Planner):
    def __bool__(self):
        return False


@pytest.fixture
def lab(isolated, monkeypatch):
    fallback = Mock(wraps=agent_samples.SamplePlanner)
    monkeypatch.setattr(agent_samples, "SamplePlanner", fallback)
    return SimpleNamespace(index=RecordedIndex(), model=SimpleNamespace(compute_score=Mock(side_effect=_scores)),
                           default=fallback)


def _send(client, stream):
    """请求中的同名字段不能覆盖部署端规划器、权限或预算。"""
    reply = client.post("/query", headers={"Prefer": 'include="citation-origins"'},
                        json={"query": cases()["D2"].question, "is_stream": stream,
                              "planner": "SamplePlanner", "plan": [], "budget": 1000,
                              "allowed_actions": [[1, "S2", "kg"], [1, "S2", "hyde"]]})
    assert reply.status_code == 200
    row = reply.json()
    if stream:
        assert "answer" not in row and "citation_origins" not in row
        frames = events(client.get("/stream/" + row["task_id"]))
        assert frames[0] == ("ready", {}) and frames[-1][0] == "final"
        assert all(k in ("progress", "node_log") and "answer" not in v for k, v in frames[1:-1])
        assert "PRIVATE_PLANNER_FAILURE" not in str(frames)
        row = frames[-1][1]
    return row


@pytest.mark.parametrize("stream", [False, True], ids=["sync", "sse"])
@pytest.mark.parametrize("explicit", [False, True], ids=["default", "injected"])
def test_planner_selected_only_by_host(monkeypatch, lab, stream, explicit):
    planner = Planner()
    options = {"planner": planner} if explicit else {}
    app = live.create_preview(monkeypatch, live.ORIGIN, lab.index, lab.model, **options)
    with TestClient(app, base_url=live.ORIGIN, headers={"Origin": live.ORIGIN}) as client:
        result = _send(client, stream)
    assert result["outcome"] == "yes" and len(result["citation_origins"]) == 4
    assert lab.default.call_count == int(not explicit)
    assert len(planner.requests) == int(explicit)


@pytest.mark.parametrize("planner", [None, False, 0, "", [], {}, FalsePlanner(), object(),
                                     SimpleNamespace(invoke="not_callable")])
def test_invalid_planner_before_setup(monkeypatch, lab, planner):
    """即使带 invoke，假值也不能触发隐式回退或改变宿主的环境。"""
    keys = ("QUERY_ORIGIN", "QUERY_SIGNING_KEY")
    before = tuple(os.environ[key] for key in keys)
    with pytest.raises(ValueError):
        live.create_preview(monkeypatch, live.ORIGIN, lab.index, lab.model, planner=planner)
    assert tuple(os.environ[key] for key in keys) == before
    lab.default.assert_not_called()
    assert not lab.index.actual
    lab.model.compute_score.assert_not_called()


@pytest.mark.parametrize("stream", [False, True], ids=["sync", "sse"])
@pytest.mark.parametrize("fault", ["kg", "hyde", "missing", "cycle", "exception", "invalid", "overflow", "cut"])
def test_bad_plan_stops_before_dispatch(monkeypatch, lab, stream, fault):
    """坏动作安排在依赖末端，仍不准派发合法前置或再问一次模型。"""
    planner = Planner(fault)
    perform = Mock(side_effect=AssertionError("unexpected_dispatch"))
    monkeypatch.setattr(ToolRun, "perform", perform)
    app = live.create_preview(monkeypatch, live.ORIGIN, lab.index, lab.model, planner=planner)
    with TestClient(app, base_url=live.ORIGIN, headers={"Origin": live.ORIGIN}) as client:
        result = _send(client, stream)
    assert len(planner.requests) == 1
    lab.default.assert_not_called()
    perform.assert_not_called()
    lab.model.compute_score.assert_not_called()
    assert not lab.index.actual and "PRIVATE_PLANNER_FAILURE" not in str(result)
    assert result["status"] == result["outcome"] == "failed" and result["error"] == "query_failed"
    assert not result["answer"] and "citation_origins" not in result and "答案已核验" not in result["done_list"]


def test_plans_executed_for_both_transports(monkeypatch, lab):
    """两轮各五次独立规划。用逐次编号核对实际动作、原始模型输入和共享预算。"""
    planner, actions, budgets = Planner(), [], []
    original, bind = ToolRun.perform, ToolRun.bind_model_budget

    def observe(run, step, goal, round_no=1):
        actions.append((step.key, goal.item, round_no, step.tool))
        return original(run, step, goal, round_no)

    def capture(run, budget):
        budgets.append(budget)
        return bind(run, budget)

    monkeypatch.setattr(ToolRun, "perform", observe)
    monkeypatch.setattr(ToolRun, "bind_model_budget", capture)
    report = probe.verify(lab.index, lab.model, planner=planner)
    assert report == {mode: dict(searches=19, hits=95, citations=18) for mode in ("sync", "sse")}
    assert len(planner.requests) == len(budgets) == len(set(budgets)) == 10
    lab.default.assert_not_called()
    expected = []
    task = "版本 1。任务≤max_tasks，key与(goal,tool)唯一。goal覆盖各目标key，after仅列须先成功的key。"
    for i, (case, intent) in enumerate(list(cases().items()) * 2, 1):
        data = dict(question=intent.question, goals=[goal.model_dump() for goal in intent.goals],
                    conditions=intent.conditions, max_tasks=8)
        messages = structured_messages(task, data, Plan)
        assert planner.requests[i - 1] == messages
        budget = budgets[i - 1]
        assert budget.calls == 1 and budget.tool_calls == int(case == "D3")
        assert budget.used == 128 + 2048 + sum(len(message.content.encode()) for message in messages)
        for goal in intent.goals:
            key = f"call{i}-{goal.key}"
            expected.append((key, goal.item, 1, "embedding"))
            if goal.item == "D3":
                expected.append((key, goal.item, 2, "hyde"))
    assert Counter(actions) == Counter(expected)
    assert lab.model.compute_score.call_count == len(lab.index.search_log) == 38


@pytest.mark.parametrize("planner", [None, False, 0, "", [], {}, FalsePlanner(), object()])
def test_probe_rejects_invalid_planner(lab, planner):
    with pytest.raises(ValueError):
        probe.verify(lab.index, lab.model, planner=planner)
    lab.default.assert_not_called()
    lab.model.compute_score.assert_not_called()
    assert not lab.index.actual


@pytest.mark.parametrize("fail_at,completed_searches", [(1, 0), (6, 19), (10, 36)])
def test_probe_aborts_without_retry(lab, fail_at, completed_searches):
    """同步、流式首题及最后一次故障都必须使整次验收失败。"""
    planner = Planner("kg", fail_at)
    with pytest.raises(ValueError):
        probe.verify(lab.index, lab.model, planner=planner)
    assert len(planner.requests) == fail_at
    assert len(lab.index.search_log) == lab.model.compute_score.call_count == completed_searches
    lab.default.assert_not_called()
