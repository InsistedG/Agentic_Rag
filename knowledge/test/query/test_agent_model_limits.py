"""候选检索工具的真实客户端调用数、预留字节及失败边界。"""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from types import SimpleNamespace

import pytest

from knowledge.processor.query_process.agent.context import Budget
from knowledge.processor.query_process.agent.service import DecisionService
from knowledge.test.query.agent_samples import SamplePlanner
from knowledge.test.query.decision_samples import DecisionLab, chain
from knowledge.test.query.test_agent_loop import progressive
from knowledge.test.query.test_agent_tools import action, run


@pytest.fixture
def lab(isolated, monkeypatch):
    instance = DecisionLab()
    instance.install(monkeypatch)
    return instance


def _cost(prompt):
    parts = [prompt] if isinstance(prompt, str) else [m.content for m in prompt]
    return sum(len(s.encode("utf-8")) for s in parts) + 128 + 2048


@pytest.mark.parametrize("limit", [1, 2])
def test_tool_model_d4(lab, monkeypatch, limit):
    """TEST-150 / SC-150 单次规划耗尽额度时 D4 的定向补查不得再调用模型。"""
    events, prompts = [], []
    original = lab.invoke

    def invoke(prompt):
        prompts.append(prompt)
        return original(prompt)

    monkeypatch.setattr(lab, "invoke", invoke)
    budget = Budget(limit=limit)
    service = DecisionService(run(observer=events.append), SamplePlanner(), budget=budget)
    result = service.respond(chain("D4"))
    expected = limit - 1
    assert len(prompts) == lab.calls["hyde_model"] == lab.calls["hyde"] == expected
    assert lab.calls["embedding"] == 4 and lab.calls["encode"] == 4 + expected
    assert len(events) == result.attempts == 5 and events[-1]["tool"] == "hyde"
    if expected:
        assert events[-1]["status"] == "ok" and result.code == "no" and result.eligible
        assert "D4" in result.text and len(result.citations) == 4
    else:
        assert (events[-1]["status"], events[-1]["reason"]) == ("error", "budget")
        assert result.code in ("unknown", "failed") and not result.eligible
        assert all(not c.text.startswith("D4 ") for c in result.citations)
    assert budget.calls == 1 and budget.tool_calls == expected and budget.total_calls == limit
    assert budget.tool_used == sum(map(_cost, prompts))
    assert budget.total_used == budget.used + budget.tool_used


@pytest.mark.parametrize("limit", [5, 6, 7])
def test_tool_model_second_round(lab, monkeypatch, limit):
    """TEST-150 / SC-150 规划、三次 HyDE、重规划后，剩余配额只允许相应次数的 KG。"""
    lab.catalog = progressive
    events, costs = [], []
    original = lab.invoke

    def invoke(prompt):
        costs.append(_cost(prompt))
        return original(prompt)

    monkeypatch.setattr(lab, "invoke", invoke)
    budget = Budget(limit=limit)
    result = DecisionService(run(observer=events.append), SamplePlanner(), budget=budget).respond(chain("D4"))
    expected = limit - 5
    assert lab.calls["hyde_model"] == lab.calls["hyde"] == 3
    assert lab.calls["kg_model"] == lab.calls["kg_refs"] == lab.calls["kg_load"] == expected
    assert lab.calls["embedding"] == 4 and lab.calls["encode"] == 7 + expected
    assert result.rounds == 2 and result.attempts == len(events) == 9
    kg = Counter((e["status"], e["reason"]) for e in events if e["tool"] == "kg")
    assert kg == Counter({("ok", ""): expected, ("error", "budget"): 2 - expected})
    if expected == 2:
        assert result.eligible and result.code == "no"
    elif not expected:
        assert not result.eligible and result.code == "failed"
    else:
        assert result.code in ("no", "failed") and not result.eligible
    assert budget.calls == 2 and budget.tool_calls == len(costs) == expected + 3
    assert budget.total_calls == limit and budget.tool_used == sum(costs)
    assert budget.total_used == budget.used + sum(costs)


def _reply(tool, size):
    # 返回合法 UTF-8，中文字符占多个字节，刚好覆盖界限两侧。
    prefix, suffix = ('{"entities":["', '"]}') if tool == "kg" else ("", "SYNTH-HYPOTHESIS")
    count, tail = divmod(size - len(prefix) - len(suffix), 3)
    content = prefix + "文" * count + "x" * tail + suffix
    assert len(content.encode("utf-8")) == size
    return content


@pytest.mark.parametrize("tool", ["hyde", "kg"])
@pytest.mark.parametrize("fault", ["length", "content_filter", "too_long", "empty", "blank",
                                   "non_string", "missing", "exception", "timeout"])
def test_tool_model_invalid(lab, monkeypatch, tool, fault):
    """TEST-150 / SC-150 异常或坏输出不进入编码和查询，失败的调用不能返还预算。"""
    calls = []

    def invalid(prompt):
        calls.append(_cost(prompt))
        if fault == "exception":
            raise RuntimeError("SYNTH_PRIVATE")
        if fault == "timeout":
            raise TimeoutError("SYNTH_PRIVATE")
        if fault == "missing":
            return SimpleNamespace()
        body = {"empty": "", "blank": " \t\n", "non_string": ["SYNTH_PRIVATE"]}.get(
            fault, _reply(tool, 2049 if fault == "too_long" else 2048))
        reason = fault if fault in ("length", "content_filter") else "stop"
        return SimpleNamespace(content=body, response_metadata={"finish_reason": reason})

    monkeypatch.setattr(lab, "invoke", invalid)
    budget = Budget(limit=1)
    service = DecisionService(run(), SamplePlanner(), budget=budget)
    bad = service.run.perform(*action("first", tool))
    assert len(calls) == 1 and not lab.calls
    assert bad.attempt.status == ("timeout" if fault == "timeout" else "error")
    assert not bad.candidates and not bad.extras and "SYNTH_PRIVATE" not in repr(bad)
    retry = service.run.perform(*action("next", tool))
    assert (retry.attempt.status, retry.attempt.reason) == ("error", "budget")
    assert len(calls) == 1 and not lab.calls
    assert budget.tool_calls == budget.total_calls == 1 and not budget.calls
    assert budget.tool_used == budget.total_used == calls[0] and not budget.used


@pytest.mark.parametrize("tool", ["hyde", "kg"])
@pytest.mark.parametrize("reason", ["stop", "completed", None])
def test_tool_model_exact_reply(lab, monkeypatch, tool, reason):
    """TEST-150 / SC-150 刚好 2048 字节的有效回复可用，兼容无结束元数据的历史替身。"""
    calls = []

    def valid(prompt):
        calls.append(_cost(prompt))
        data = SimpleNamespace(content=_reply(tool, 2048))
        if reason is not None:
            data.response_metadata = {"finish_reason": reason}
        return data

    monkeypatch.setattr(lab, "invoke", valid)
    service = DecisionService(run(), SamplePlanner())
    result = service.run.perform(*action(tool=tool))
    assert result.attempt.status == "ok" and result.candidates
    assert lab.calls["encode"] == lab.calls["kg_load" if tool == "kg" else "hyde"] == 1
    assert service.budget.tool_calls == service.budget.total_calls == len(calls) == 1
    assert service.budget.tool_used == service.budget.total_used == calls[0]


@pytest.mark.parametrize("tools", [("hyde", "kg"), ("hyde", "hyde"), ("kg", "kg")])
def test_tool_model_last_call(lab, tools):
    """TEST-150 / SC-150 两个动作争最后一次模型调用，只有获准的客户端能继续。"""
    events = []
    service = DecisionService(run(observer=events.append), SamplePlanner(), budget=Budget(limit=1))
    gate = Barrier(len(tools))

    def call(pair):
        index, tool = pair
        gate.wait(timeout=5)
        return service.run.perform(*action(f"t{index}", tool))

    with ThreadPoolExecutor(max_workers=len(tools)) as executor:
        results = list(executor.map(call, enumerate(tools)))
    assert lab.calls["hyde_model"] + lab.calls["kg_model"] == 1
    assert lab.calls["hyde"] + lab.calls["kg_load"] == lab.calls["encode"] == 1
    assert sorted((r.attempt.status, r.attempt.reason) for r in results) == [("error", "budget"), ("ok", "")]
    assert sum(bool(r.candidates) for r in results) == 1
    assert service.budget.total_calls == service.budget.tool_calls == 1
    assert len(events) == 2 and service.run.remaining == 10


@pytest.mark.parametrize("tool", ["hyde", "kg"])
@pytest.mark.parametrize("field", ["total", "window"])
def test_tool_model_input(lab, monkeypatch, tool, field):
    """TEST-150 / SC-150 实际的字符串与消息输入都需先预留，差一个字节即不派发。"""
    costs = []
    original = lab.invoke

    def invoke(prompt):
        costs.append(_cost(prompt))
        return original(prompt)

    monkeypatch.setattr(lab, "invoke", invoke)
    assert run().perform(*action(tool=tool)).attempt.status == "ok"
    debit, = costs
    lab.calls.clear()
    costs.clear()
    for delta in (-1, 0):
        budget = Budget(**{field: debit + delta})
        service = DecisionService(run(), SamplePlanner(), budget=budget)
        result = service.run.perform(*action(tool=tool))
        if delta:
            assert not costs and not lab.calls and not result.candidates
            assert (result.attempt.status, result.attempt.reason) == ("error", "budget")
            assert budget.total_used == budget.total_calls == 0
        else:
            assert costs == [debit] and result.attempt.status == "ok"
            assert budget.total_used == budget.tool_used == debit


@pytest.mark.parametrize("tool", ["hyde", "kg"])
def test_tool_model_legacy_entry(lab, tool):
    """TEST-150 / SC-150 候选额度不足不能污染旧图节点，独立实例仍执行原有调用。"""
    from knowledge.processor.query_process.nodes.query_kg import QueryKgNode
    from knowledge.processor.query_process.nodes.search_embedding_hyde import SearchEmbeddingHydeNode

    service = DecisionService(run(), SamplePlanner(), budget=Budget(limit=1))
    assert service.run.perform(*action("first", tool)).attempt.status == "ok"
    cls, field = ((QueryKgNode, "kg_chunks") if tool == "kg"
                  else (SearchEmbeddingHydeNode, "hyde_embedding_chunks"))
    node = cls()
    payload = {"original_query": "A1 接口", "item_names": ["A1"]}
    assert node.process(payload)[field]
    assert lab.calls[tool + "_model"] == 2 and lab.calls["encode"] == 2
    refused = service.run.perform(*action("second", tool))
    assert refused.attempt.reason == "budget" and not refused.candidates
    assert lab.calls[tool + "_model"] == 2 and service.budget.total_calls == 1


@pytest.mark.parametrize("prior", ["bound", "used"])
def test_tool_model_no_rebind(lab, prior):
    """TEST-150 / SC-150 同一运行只允许在第一次动作前绑定一次，不能重置余额。"""
    current = run()
    if prior == "bound":
        DecisionService(current, SamplePlanner(), budget=Budget(limit=1))
    else:
        assert current.perform(*action(tool="embedding")).attempt.started
    with pytest.raises(ValueError, match="model_budget_locked"):
        DecisionService(current, SamplePlanner(), budget=Budget())


@pytest.mark.parametrize("metadata", [[], None, {"finish_reason": None}, {"finish_reason": []}])
def test_tool_model_metadata(lab, monkeypatch, metadata):
    """TEST-150 / SC-150 显式畸形的结束元数据不得回退为本地无元数据。"""
    monkeypatch.setattr(lab, "invoke", lambda prompt: SimpleNamespace(
        content="SYNTH-HYPOTHESIS", response_metadata=metadata))
    service = DecisionService(run(), SamplePlanner())
    outcome = service.run.perform(*action(tool="hyde"))
    assert (outcome.attempt.status, outcome.attempt.reason) == ("error", "invalid_response")
    assert not lab.calls and service.budget.total_calls == 1
