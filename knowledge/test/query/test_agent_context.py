"""结构化模型采用真实消息与受控客户端，在调用前核对额度。"""
import json
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from types import SimpleNamespace

import pytest
from langchain_core.messages import HumanMessage, SystemMessage

from knowledge.processor.query_process.agent.context import Budget, ContextManager
from knowledge.processor.query_process.agent.grading import grade
from knowledge.processor.query_process.agent.model import StructuredModel
from knowledge.processor.query_process.agent.routing import Hint
from knowledge.test.query.test_grading import POS, NEG, source


class Client:
    def __init__(self, answer='{"path":"fast","confidence":0.9}'):
        self.answer = answer
        self.seen = []

    def invoke(self, messages):
        self.seen.append(messages)
        if self.answer is None:
            raise RuntimeError("bad")
        return SimpleNamespace(content=self.answer, response_metadata={"finish_reason": "stop"})


def ask(budget, client):
    model = StructuredModel(client, budget=budget, reply=80)
    return model.ask("路径", {"question": "二十克"}, Hint)


def test_context_budget_exact():
    """TEST-090 / SC-090 消息正文和回复均计入，边界前一单位即拒绝。"""
    client = Client()
    ask(Budget(), client)
    units = sum(len(m.content.encode()) for m in client.seen[0]) + 80 + 128
    for limit in (units, units - 1):
        budget = Budget(window=limit, total=units)
        probe = Client()
        if limit == units:
            assert ask(budget, probe).path == "fast"
            assert budget.used == units and budget.calls == 1
        else:
            with pytest.raises(ValueError, match="budget"):
                ask(budget, probe)
            assert not probe.seen and budget.used == 0
    assert len(client.seen) == 1


@pytest.mark.parametrize("bad", [0, -1, True, 2.5, 65537])
def test_context_budget_limits(bad):
    """TEST-090 / SC-090 禁止布尔和非整型及宿主超限配置。"""
    for key in ("window", "total", "limit"):
        with pytest.raises(ValueError):
            Budget(**{key: bad})


@pytest.mark.parametrize("answer", [None, ' ' * 80 + '{"path":"fast","confidence":0.9}'])
def test_context_budget_failures(answer):
    """TEST-090 / SC-090 返回报错或超长时预留不返还。"""
    budget, client = Budget(limit=1), Client(answer)
    with pytest.raises(ValueError):
        ask(budget, client)
    assert budget.calls == 1 and budget.used > 208
    with pytest.raises(ValueError, match="budget"):
        ask(budget, client)
    assert len(client.seen) == 1


def test_context_budget_final_slot():
    """TEST-090 / SC-090 四个请求同时竞争最后一次模型额度。"""
    budget, client, gate = Budget(limit=1), Client(), Barrier(4)
    def attempt(_):
        gate.wait(2)
        try:
            return bool(ask(budget, client))
        except ValueError:
            return False
    with ThreadPoolExecutor(4) as workers:
        assert sum(workers.map(attempt, range(4))) == len(client.seen) == budget.calls == 1


@pytest.mark.parametrize("prompt", [
    "  型号 A1\n🔍 ",
    [SystemMessage(content="  型号 "), HumanMessage(content="A1\n🔍 ")],
])
@pytest.mark.parametrize("delta", [-1, 0, 1])
def test_model_ledger_window(prompt, delta):
    """TEST-149 / SC-149 输入按实际字节计量，单次预留回复与余量，不因分段或首尾空格而变化。"""
    debit = len("  型号 A1\n🔍 ".encode("utf-8")) + 128 + 2048
    budget = Budget(window=debit + delta)
    if delta < 0:
        with pytest.raises(ValueError, match="^model_budget_exhausted$"):
            budget.reserve_tool(prompt)
        assert budget.tool_calls == budget.tool_used == 0
    else:
        budget.reserve_tool(prompt)
        assert budget.tool_calls == 1 and budget.tool_used == debit
    assert budget.calls == budget.used == 0
    assert (budget.total_calls, budget.total_used) == (budget.tool_calls, budget.tool_used)


@pytest.mark.parametrize("prompt", [
    None, 0, False, b"bytes", "", "  \n", [], {}, {"content": "A1"},
    [HumanMessage(content="A1"), None], [HumanMessage(content=" ")],
    [SystemMessage(content="规则"), HumanMessage(content=[{"type": "text", "text": "A1"}])],
])
def test_model_ledger_invalid_prompt(prompt):
    """TEST-149 / SC-149 空消息、混合非法值或非纯文本消息不能部分入账。"""
    budget = Budget()
    with pytest.raises(ValueError):
        budget.reserve_tool(prompt)
    assert budget.total_calls == budget.total_used == 0


@pytest.mark.parametrize("reply", [0, -1, True, 0.5, None, 16384])
def test_model_ledger_invalid_reply(reply):
    """TEST-149 / SC-149 工具和结构化模型都拒绝无效或超窗的回复预留。"""
    budget = Budget()
    with pytest.raises(ValueError):
        budget.reserve_tool("A1", reply=reply)
    with pytest.raises(ValueError):
        budget.reserve([HumanMessage(content="A1")], reply)
    assert budget.total_calls == budget.total_used == 0


@pytest.mark.parametrize("tool_first", [False, True])
@pytest.mark.parametrize("boundary", ["calls", "bytes", "exact"])
def test_model_ledger_combined(tool_first, boundary):
    """TEST-149 / SC-149 两种预留次序使用同一边界，差一字节即拒绝，失败不改任一计数。"""
    message = HumanMessage(content="样例 A1")
    unit = 128 + len(message.content.encode("utf-8"))
    costs = {"tool": unit + 31, "structured": unit + 63}
    total = sum(costs.values()) - int(boundary == "bytes")
    budget = Budget(total=total, limit=1 if boundary == "calls" else 2)
    methods = {"tool": lambda: budget.reserve_tool(message.content, reply=31),
               "structured": lambda: budget.reserve([message], 63)}
    first, last = ("tool", "structured") if tool_first else ("structured", "tool")
    methods[first]()
    if boundary == "exact":
        methods[last]()
        assert budget.total_used == total
        assert budget.total_calls == 2 and budget.calls == budget.tool_calls == 1
        assert budget.used == costs["structured"] and budget.tool_used == costs["tool"]
    else:
        with pytest.raises(ValueError, match="^model_budget_exhausted$"):
            methods[last]()
        assert budget.total_calls == 1 and budget.total_used == costs[first]
        assert budget.tool_calls == int(tool_first) and budget.calls == int(not tool_first)


@pytest.mark.parametrize("tool_first", [False, True])
def test_model_ledger_failure(tool_first):
    """TEST-149 / SC-149 外部调用抛错后不返还预留，第二种客户端不得借用最后一次额度。"""
    budget, client = Budget(limit=1), Client(None)

    def tool_call():
        budget.reserve_tool("查询")
        client.invoke("查询")

    def structured():
        ask(budget, client)

    first, last = (tool_call, structured) if tool_first else (structured, tool_call)
    with pytest.raises(RuntimeError if tool_first else ValueError):
        first()
    debit = budget.total_used
    assert debit > 128 and budget.total_calls == 1
    with pytest.raises(ValueError, match="^model_budget_exhausted$"):
        last()
    assert len(client.seen) == budget.total_calls == 1
    assert budget.total_used == debit


@pytest.mark.parametrize("boundary", ["bytes", "calls"])
def test_model_ledger_race(boundary):
    """TEST-149 / SC-149 两类预留同时争抢最后一次或最后一份输入输出额度，只放行一方。"""
    message = HumanMessage(content="双屏")
    amount = 128 + 64 + len(message.content.encode())
    budget = Budget(total=amount) if boundary == "bytes" else Budget(limit=1)
    gate = Barrier(8)

    def attempt(i):
        gate.wait(4)
        try:
            if i % 2:
                budget.reserve_tool(message.content, reply=64)
            else:
                budget.reserve([message], 64)
        except ValueError as exc:
            assert str(exc) == "model_budget_exhausted"
            return False
        return True

    with ThreadPoolExecutor(8) as workers:
        assert sum(workers.map(attempt, range(8))) == 1
    assert budget.calls + budget.tool_calls == budget.total_calls == 1
    assert budget.used + budget.tool_used == budget.total_used == amount


@pytest.mark.parametrize("window,total,limit", [
    (4096, 4096, 1), (4096, 4096, 16), (4096, 2179, 16), (2200, 65536, 16),
])
def test_model_ledger_available(window, total, limit):
    """TEST-149 / SC-149 上下文编排按所有已消耗额度分配余量，单次窗口仍是上限。"""
    budget = Budget(window=window, total=total, limit=limit)
    assert budget.available(64) == min(window, total) - 64 - 128
    budget.reserve_tool("屏")
    assert budget.total_used == 2179
    expected = max(0, min(window, total - 2179) - 64 - 128) if limit > 1 else 0
    assert budget.available(64) == expected
    if expected:
        budget.reserve([HumanMessage(content="x" * expected)], 64)
        assert budget.used == expected + 64 + 128
    assert budget.total_calls == 1 + int(bool(expected))


@pytest.mark.parametrize("count,debit", [(4, 16384), (16, 200)])
def test_model_ledger_maximum(count, debit):
    """TEST-149 / SC-149 默认上限可恰好用尽，余量为零后两类请求均不能再入账。"""
    budget = Budget()
    text = "x" * (debit - 128 - 32)
    for _ in range(count // 2):
        budget.reserve([HumanMessage(content=text)], 32)
        budget.reserve_tool(text, reply=32)
    assert budget.available(1) == 0
    with pytest.raises(ValueError, match="^model_budget_exhausted$"):
        budget.reserve_tool("x", reply=1)
    with pytest.raises(ValueError, match="^model_budget_exhausted$"):
        budget.reserve([HumanMessage(content="x")], 1)
    assert budget.total_calls == count and budget.total_used == count * debit
    assert budget.tool_calls == budget.calls == count // 2


def test_context_manifest_priority():
    """TEST-091 / SC-091 超长干扰、反证优先、原句位置与预算一致。"""
    view = ContextManager("run", deadline=10., clock=lambda: 0.)
    grades = grade(*source("附录。" * 1500 + POS, NEG))
    context = view.prepare(grades, allowance=8000)
    assert [c.polarity for c in context.clips] == ["refutes", "supports"]
    assert context.units == len(json.dumps(context.payload, ensure_ascii=False).encode())
    assert context.clips[1].start == 4500 and len(context.clips[1].text) < 100
    assert "附录" not in str(context.payload)
    one = view.prepare(grades, allowance=context.units - 1)
    assert [c.text for c in one.clips] == [NEG]
    assert len(one.omitted) == 1 and one.clips[0].ref not in one.omitted
    assert one.units < context.units and one.payload == [one.clips[0].public()]
    assert context.clips[1].ref not in str(one.payload)


def test_context_manifest_offload():
    """TEST-091 / SC-091 只卸载未取回不可见，取回受运行、时限与预算限制。"""
    now = [1.]
    view = ContextManager("run", deadline=5., clock=lambda: now[0])
    grades = grade(*source(NEG))
    saved = view.prepare(grades, allowance=0)
    assert not saved.clips and saved.units == 0 and saved.payload == []
    ref, = saved.omitted
    assert view.recall(ref, "other") is None
    assert view.recall(ref, "run").text == NEG
    assert not saved.clips
    assert view.prepare(grades, allowance=4096).clips[0].ref == ref
    assert ContextManager("run", deadline=5., clock=lambda: 2.).recall(ref, "run") is None
    now[0] = 5.
    assert view.recall(ref, "run") is None
    with pytest.raises(TimeoutError):
        view.prepare(grades, allowance=4096)


def test_context_manifest_decisive():
    """TEST-091 / SC-091 同时存在矛盾和独立反证，有限窗口先装决定性原句。"""
    from knowledge.test.query.test_grading import TARGET
    view = ContextManager("run", deadline=10., clock=lambda: 0.)
    decisive, = grade(*source(NEG))
    other = TARGET.model_copy(update={"key": "also", "item": "D2"})
    contradiction, = grade(*source("附录。", POS.replace("D1", "D2"), NEG.replace("D1", "D2"),
                                   goal=other, item="D2"))
    limit = view.prepare((decisive,), allowance=4096).units
    for order in [(decisive, contradiction), (contradiction, decisive)]:
        one = view.prepare(order, allowance=limit)
        assert one.clips == decisive.citations and len(one.omitted) == 2
