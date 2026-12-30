"""候选链路的本地观测。身份、问题、片段和异常均不能进入事件。"""
import re

import pytest

from knowledge.processor.query_process.agent import telemetry


@pytest.mark.parametrize(("name", "supplied", "expected"), [
    ("run", dict(outcome="yes", attempts=12, rounds=2, trace_id="user"), dict(outcome="yes", attempts=12, rounds=2)),
    ("run", dict(outcome="PRIVATE", attempts=True, rounds=3), {}),
    ("run", dict(outcome=["yes"], attempts=13, rounds=-1, stage="route"), {}),
    ("stage", dict(stage="plan_tasks", content="PRIVATE"), {"stage": "plan_tasks"}),
    ("stage", dict(stage="PRIVATE", error="PRIVATE", task="x"), {}),
    ("task", dict(round=1, task_id="PRIVATE", question="PRIVATE"), {"round": 1}),
    ("task", dict(round=0, user_id="PRIVATE"), {}),
    ("tool", dict(tool="embedding", result="empty", round=3, credentials="PRIVATE"),
     dict(tool="embedding", result="empty", round=3)),
    ("tool", dict(tool="PRIVATE", result="timeout", round=False), {"result": "timeout"}),
    ("tool", dict(tool=type("Label", (str,), {})("kg"), result="PRIVATE", attempts=1), {}),
    ("PRIVATE", dict(tool="kg"), {}),
])
def test_telemetry_policy_fields(name, supplied, expected):
    """TEST-122 / SC-122 只接收规定的枚举、整数与所属事件匹配的字段。"""
    assert telemetry._fields(name, supplied) == expected


def test_telemetry_policy_callback(caplog):
    """TEST-122 / SC-122 回调故障不影响业务，计失败但不记录异常。"""
    def fail(event):
        raise RuntimeError("PRIVATE_CALLBACK")
    obs = telemetry.Telemetry(fail)
    with telemetry.trace(obs):
        pass
    assert obs.close() and obs.stats["failures"] == 1
    assert "PRIVATE_CALLBACK" not in caplog.text


def test_telemetry_policy_sampling():
    """TEST-122 / SC-122 零采样不产生日志，提交分母独立统计。"""
    events = []
    obs = telemetry.Telemetry(events.append, sample_rate=0)
    with telemetry.trace(obs):
        pass
    assert obs.close() and obs.stats["runs"] == 1 and not obs.stats["sampled"]
    assert events == []


@pytest.mark.parametrize(("key", "value"), [
    ("sample_rate", -1), ("sample_rate", True), ("sample_rate", float("nan")), ("sample_rate", 1.5),
    ("capacity", "1"), ("capacity", False), ("capacity", 0), ("capacity", 10000000),
])
def test_telemetry_policy_limits(key, value):
    """TEST-122 / SC-122 配置不接受隐式布尔值与无界队列。"""
    with pytest.raises(ValueError):
        telemetry.Telemetry(lambda event: None, **{key: value})


@pytest.fixture
def lab(isolated, monkeypatch):
    from knowledge.test.query.decision_samples import DecisionLab
    lab = DecisionLab()
    lab.install(monkeypatch)
    return lab


def _ask(sample, observer=None, *, pair=None):
    from knowledge.processor.query_process.agent.service import DecisionService
    from knowledge.test.query.agent_samples import SamplePlanner
    from knowledge.test.query.decision_samples import chain, resolve_decision
    from knowledge.test.query.test_agent_tools import run

    intent = chain(sample) if sample.startswith("D") else resolve_decision(sample)
    runner = run()
    if pair:
        # 引用键含运行标识。独立对照复用同一合成标识，保留逐字、逐键断言。
        runner.request = runner.request.model_copy(update={"run_ref": pair})
    return DecisionService(runner, SamplePlanner(), telemetry=observer).respond(intent)


def _tree(events):
    by_id = {row["span_id"]: row for row in events}
    assert len(by_id) == len(events)
    assert len({row["trace_id"] for row in events}) == 1
    root, = [row for row in events if row["name"] == "run"]
    assert root["parent_id"] is None and re.fullmatch("[0-9a-f]{32}", root["trace_id"])
    for row in events:
        assert re.fullmatch("[0-9a-f]{16}", row["span_id"])
        if row is root:
            continue
        parent = by_id[row["parent_id"]]
        assert parent["name"] == {"stage": "run", "task": "stage", "tool": "task"}[row["name"]]
        assert parent["started"] <= row["started"] <= row["ended"] <= parent["ended"]
        if row["name"] == "task":
            assert parent["stage"] == "retrieve"
        if row["name"] == "tool":
            assert parent["round"] == row["round"]
    return root


@pytest.mark.parametrize("sample", [
    "D1", "D2", "D3", "D4", "D5", "A1 有哪些接口？", "你好", "H1 通过扩展坞接 S1 和 S2", "T1 有哪些接口？",
])
def test_telemetry_flow_equivalence(lab, sample):
    """TEST-123 / SC-123 相同证据和业务调用，原文、异常和原始标识都不进入观测。"""
    original = _ask(sample, pair="PRIVATE_PAIR")
    calls = lab.calls.copy()
    lab.calls.clear()
    events = []
    observer = telemetry.Telemetry(events.append)
    current = _ask(sample, observer, pair="PRIVATE_PAIR")
    assert observer.close()
    assert (current.code, current.text, current.citations, current.attempts, current.rounds) == (
        original.code, original.text, original.citations, original.attempts, original.rounds)
    assert calls == lab.calls
    assert events and observer.stats["events"] == len(events)
    assert not any(v in repr(events) for v in ("PRIVATE", "HDMI", "1080p", "原片", sample))
    root = _tree(events)
    assert root["ok"] and (root["outcome"], root["attempts"], root["rounds"]) == (
        current.code, current.attempts, current.rounds)
    assert {"route", "plan_tasks"} <= {r.get("stage") for r in events}
    tools = [r for r in events if r["name"] == "tool"]
    assert len(tools) == len([r for r in events if r["name"] == "task"]) == current.attempts
    if tools:
        assert max(r["round"] for r in tools) == current.rounds + 1
        assert all(r["result"] in ("ok", "empty", "timeout", "error") for r in tools)
    if sample == "D4":
        assert (tools[-1]["tool"], tools[-1]["round"]) == ("hyde", 2)


def test_telemetry_flow_parallel(lab):
    """TEST-123 / SC-123 四个并发运行及内部多个 Send 分支不串父级。"""
    from concurrent.futures import ThreadPoolExecutor
    from collections import defaultdict

    events = []
    observer = telemetry.Telemetry(events.append)
    with ThreadPoolExecutor(4) as pool:
        answers = list(pool.map(lambda item: _ask(item, observer), ("D1", "D2", "D4", "D5")))
    assert observer.close()
    groups = defaultdict(list)
    for event in events:
        groups[event["trace_id"]].append(event)
    assert len(groups) == observer.stats["sampled"] == observer.stats["runs"] == 4
    assert sorted(_tree(g)["outcome"] for g in groups.values()) == sorted(a.code for a in answers)


@pytest.mark.parametrize("component", ["randbits", "token_hex", "time_ns", "_submit"])
def test_telemetry_export_internal_fault(lab, monkeypatch, component):
    """TEST-124 / SC-124 即使采样、计时、标识生成或提交失败也返回真实业务结果。"""
    events = []
    obs = telemetry.Telemetry(events.append)

    def fail(*args):
        raise RuntimeError("PRIVATE_FAILURE")

    monkeypatch.setattr(obs if component == "_submit" else telemetry, component, fail)
    try:
        answer = _ask("D2", obs)
    finally:
        assert obs.close()
    assert answer.code == "yes" and answer.attempts == 4
    assert obs.stats["failures"] > 0 and "PRIVATE" not in repr(events)


def test_telemetry_export_slow(lab):
    """TEST-124 / SC-124 仅后台阻塞。单槽过载计数，限时关闭后可再次排空。"""
    from threading import Event

    entered, release = Event(), Event()

    def slow(event):
        entered.set()
        assert release.wait(5)

    obs = telemetry.Telemetry(slow, capacity=1)
    try:
        assert _ask("D4", obs).code == "no"
        assert entered.wait(1) and obs.stats["dropped"] > 0
        assert not obs.close(timeout=.01)
    finally:
        release.set()
        assert obs.close()
    assert obs.stats["events"] > 0 and not obs.stats["failures"]


def test_telemetry_export_cancelled(lab, caplog):
    """TEST-124 / SC-124 原异常继续交由业务处理，观测事件仅有失败标记。"""
    from knowledge.processor.query_process.agent.service import DecisionService
    from knowledge.test.query.agent_samples import SamplePlanner
    from knowledge.test.query.decision_samples import chain
    from knowledge.test.query.test_agent_tools import run

    def fail(_):
        raise ValueError("PRIVATE_INTERNAL")

    events = []
    obs = telemetry.Telemetry(events.append)
    with pytest.raises(ValueError, match="PRIVATE_INTERNAL"):
        DecisionService(run(), SamplePlanner(), telemetry=obs, progress=fail).respond(chain())
    assert obs.close() and len(events) == 1
    assert events[0]["name"] == "run" and not events[0]["ok"]
    assert "PRIVATE_INTERNAL" not in repr(events) + caplog.text


def test_telemetry_export_missing_plugin(lab, monkeypatch):
    """TEST-124 / SC-124 插件不可用时不尝试调用导出器，仍保留运行总数。"""
    import sys

    monkeypatch.setitem(sys.modules, "opentelemetry.sdk.trace", None)
    events = []
    obs = telemetry.Telemetry.otel(events.append)
    assert _ask("D2", obs).code == "yes"
    assert obs.close() and not events
    assert obs.stats["runs"] == 1 and obs.stats["failures"] == 1


def _progressive(lab, *, rounds=2, budget=12, observe=False, fault=None):
    import json
    from knowledge.processor.query_process.agent.service import DecisionService
    from knowledge.test.query.agent_samples import SamplePlanner
    from knowledge.test.query.decision_samples import chain
    from knowledge.test.query.test_agent_loop import progressive
    from knowledge.test.query.test_agent_tools import run

    def catalog(name, channel):
        if fault == "kg_timeout" and channel == "kg" and name == "D4":
            raise TimeoutError("PRIVATE_CATALOG")
        return progressive(name, channel)

    class Planner(SamplePlanner):
        def invoke(self, messages):
            data = json.loads(messages[-1].content)
            if "allowed" in data:
                assert "question" not in data
                permitted.append(data["allowed"])
                if fault == "cancel":
                    runner.cancelled.set()
                if fault in ("web", "embedding", "empty", "cycle"):
                    if fault == "empty":
                        data["allowed"] = []
                    elif fault == "cycle":
                        data["allowed"][0]["after"] = [data["allowed"][0]["key"]]
                    else:
                        data["allowed"][0]["tool"] = fault
                    messages[-1].content = json.dumps(data)
            return super().invoke(messages)

    runner = run(budget=budget)
    runner.request = runner.request.model_copy(update={"run_ref": "PRIVATE_PROGRESSIVE"})
    lab.catalog = catalog
    lab.calls.clear()
    permitted, events = [], []
    obs = telemetry.Telemetry(events.append) if observe else None
    service = DecisionService(runner, Planner(), rounds=rounds, telemetry=obs)
    try:
        answer = service.respond(chain("D4"))
    finally:
        if obs:
            assert obs.close() and not obs.stats["dropped"] and not obs.stats["failures"]
    assert runner.remaining == budget - answer.attempts
    return answer, lab.calls.copy(), permitted, events


@pytest.mark.parametrize(("rounds", "limit", "attempts", "stop"), [
    (0, 12, 4, "round_limit"), (1, 12, 7, "round_limit"),
    (2, 4, 4, "budget"), (2, 5, 5, "no_progress"), (2, 6, 6, "budget"), (2, 7, 7, "budget"),
    (2, 8, 8, "no"), (2, 9, 9, "no"), (2, 12, 9, "no"),
])
def test_telemetry_flow_progressive(lab, rounds, limit, attempts, stop):
    """TEST-123 / SC-123 第二轮仅补获准的图谱任务。所有预算下保持完整业务输出。"""
    from collections import Counter

    original = _progressive(lab, rounds=rounds, budget=limit)
    result, calls, allowed, events = _progressive(lab, rounds=rounds, budget=limit, observe=True)
    assert (result, calls, allowed) == original[:3]
    assert (result.attempts, result.reason) == (attempts, stop)
    assert result.code == ("no" if attempts >= 8 else "unknown")
    assert result.rounds == (2 if attempts >= 8 else int(attempts > 4))
    assert result.eligible == (attempts >= 8)
    kg = max(attempts - 7, 0)
    hyde = min(attempts - 4, 3)
    assert calls["embedding"] == 4 and calls["hyde"] == calls["hyde_model"] == hyde
    assert calls["kg_model"] == calls["kg_refs"] == calls["kg_load"] == kg
    assert calls["encode"] == attempts
    if kg:
        assert allowed == [[{"key": key, "goal": goal, "tool": "kg", "after": []}
                            for key, goal in [("t1", "g2"), ("t3", "g4")][:kg]]]
    else:
        assert not allowed
    if kg == 2:
        assert {c.goal: c.polarity for c in result.citations} == {
            "g1": "supports", "g2": "refutes", "g3": "supports", "g4": "supports"}
        assert "不可行" in result.text and all(c.text in result.text for c in result.citations)
    assert _tree(events)["attempts"] == attempts
    tools = Counter((r["round"], r["tool"]) for r in events if r["name"] == "tool")
    assert tools == Counter({(1, "embedding"): 4, (2, "hyde"): hyde, (3, "kg"): kg})
    assert "PRIVATE" not in repr(events)


@pytest.mark.parametrize("fault", ["cancel", "web", "embedding", "empty", "cycle", "kg_timeout"])
def test_telemetry_flow_progressive_fault(lab, fault):
    """TEST-123 / SC-123 重规划被撤销、夹具配置非法或图谱超时均不产生错误结论。"""
    if fault == "cancel":
        with pytest.raises(ValueError, match="cancelled"):
            _progressive(lab, observe=True, fault=fault)
        assert lab.calls["kg_model"] == 0
        return
    original = _progressive(lab, fault=fault)
    result, calls, allowed, events = _progressive(lab, observe=True, fault=fault)
    assert (result, calls, allowed) == original[:3]
    assert len(allowed) == 1 and "PRIVATE" not in repr(events)
    assert not result.eligible and _tree(events)["outcome"] == result.code
    if fault == "kg_timeout":
        assert (result.code, result.attempts, calls["kg_load"]) == ("failed", 9, 1)
        assert sorted(e["result"] for e in events if e.get("tool") == "kg") == ["ok", "timeout"]
    else:
        assert (result.code, result.reason, result.attempts) == ("unknown", "replan_rejected", 7)
        assert calls["kg_model"] == 0
