"""真实动态调度，保留检索器，按客户端边界注入数据。"""
import json
import re
from threading import Barrier, Event, Lock

import pytest

from knowledge.processor.query_process.agent.graph import AgentGraph
from knowledge.processor.query_process.agent.model import StructuredModel
from knowledge.processor.query_process.agent.planning import Plan, Step
from knowledge.processor.query_process.agent.routing import Intent
from knowledge.test.query.test_agent_plan import Client, diamond, plan_for, query
from knowledge.test.query.test_agent_tools import run
from knowledge.test.query.phase2_fixtures import Lab


@pytest.fixture
def lab(monkeypatch, isolated):
    obj = Lab()
    obj.install(monkeypatch)
    return obj


@pytest.mark.parametrize("early", ["B1", "B2"])
def test_graph_dispatch_diamond(lab, monkeypatch, early):
    """TEST-083 / SC-083 真实工具同时进场，D 等待 B 与 C。"""
    gate, returned, events = Barrier(2), Event(), []
    previous = lab.hybrid_search

    def observed(**options):
        name = re.search(r'"([^"]+)"', options["reqs"][0].expr)[1]
        events.append("+" + name)
        if name in ("B1", "B2"):
            gate.wait(3)
            if name != early:
                assert returned.wait(3)
        data = previous(**options)
        events.append("-" + name)
        if name == early:
            returned.set()
        return data

    monkeypatch.setattr(lab, "hybrid_search", observed)
    api = Client(diamond().model_dump_json())
    agent = AgentGraph(run(), StructuredModel(api), width=2)
    state = agent.invoke(query("A1", "B1", "B2", "C1"))
    assert events[:2] == ["+A1", "-A1"] and events[-2:] == ["+C1", "-C1"]
    assert events[4:6] == ["-" + early, "-" + ("B1" if early == "B2" else "B2")]
    assert list(state["rows"]) == list("abcd")
    assert state["blocked"] == []
    assert state["rows"]["d"]["attempt"]["status"] == "empty"
    assert set(state["rankings"]) == {"a", "b", "c"}
    assert all(len(r["selected"]) == 1 for r in state["rankings"].values())
    assert len(state["pool"]["evidence"]) == len(state["pool"]["hits"]) == 3
    assert {d["chunk_id"] for d in state["pool"]["evidence"].values()} == {
        "9007199254740993", "9007199254740994", "9007199254740995"}
    assert lab.calls["rerank"] == 3 and not lab.calls["answer"] and len(api.seen) == 1
    assert state["usage"]["attempts"] == 4 and agent.run.remaining == 8
    assert json.loads(json.dumps(state, allow_nan=False)) == state


@pytest.mark.parametrize("width", [1, 2, 4])
def test_graph_dispatch_width(lab, monkeypatch, width):
    """TEST-083 / SC-083 四个独立任务的实际并发度。"""
    gate, lock, counts = Barrier(width), Lock(), [0, 0]
    original = lab.hybrid_search
    def observed(**options):
        with lock:
            counts[0] += 1
            counts[1] = max(counts)
        gate.wait(4)
        try:
            return original(**options)
        finally:
            with lock:
                counts[0] -= 1

    monkeypatch.setattr(lab, "hybrid_search", observed)
    items = ("A1", "B1", "B2", "C1")
    model = StructuredModel(Client(plan_for(*items).model_dump_json()))
    state = AgentGraph(run(), model, width=width).invoke(query(*items))
    assert counts == [0, width]
    assert lab.calls["embedding"] == 4
    assert state["usage"]["attempts"] == 4


def test_graph_dispatch_failure(lab, monkeypatch):
    """TEST-083 / SC-083 中间前置失败不拖累独立分支。"""
    original = lab.hybrid_search
    def observed(**options):
        if "B1" in options["reqs"][0].expr:
            raise TimeoutError
        return original(**options)

    monkeypatch.setattr(lab, "hybrid_search", observed)
    model = StructuredModel(Client(diamond().model_dump_json()))
    state = AgentGraph(run(), model).invoke(query("A1", "B1", "B2", "C1"))
    assert set(state["rows"]) == set("abc")
    assert state["rows"]["b"]["attempt"]["status"] == "timeout"
    assert state["blocked"] == ["d"]
    assert state["usage"]["attempts"] == 3 and lab.calls["embedding"] == 2
    assert set(state["rankings"]) == {"a", "c"}


def test_graph_dispatch_multi_tool(lab):
    """TEST-083 / SC-083 同片复用，任务局部权重独立，HyDE 不入证据。"""
    steps = (Step(key="x", goal="g1"), Step(key="y", goal="g1", tool="hyde"),
             Step(key="z", goal="g2", tool="kg"))
    model = StructuredModel(Client(Plan(version=1, steps=steps).model_dump_json()))
    state = AgentGraph(run(), model).invoke(query("A1", "B2"))
    assert lab.calls["hyde"] == lab.calls["embedding"] == lab.calls["kg_load"] == 1
    assert len(state["pool"]["evidence"]) == 2 and len(state["pool"]["hits"]) == 3
    assert {hit["task"] for hit in state["pool"]["hits"]} == {"x", "y", "z"}
    assert "SYNTH-HYPOTHESIS" not in json.dumps(state)
    assert state["rankings"]["x"]["selected"] == state["rankings"]["y"]["selected"]
    assert set(state["rankings"]["z"]["fused"][0]["contributions"]) == {"kg"}

@pytest.mark.parametrize("invalid", [
    '{"version":1,"steps":[{"key":"x","goal":"g1","tool":"web"}]}',
    '{"version":1,"steps":[{"key":"x","goal":"g1","after":["x"]}]}',
    Plan(version=1, steps=(Step(key="a", goal="g1"), Step(key="b", goal="g1"),
                           Step(key="z", goal="g2"))).model_dump_json(),
    '{"version":1,"steps":[],"url":"PRIVATE"}',
])
def test_graph_guard_reject(lab, invalid):
    """TEST-084 / SC-084 整批拒绝，无真实检索、无失败重试。"""
    api = Client(invalid)
    state = AgentGraph(run(), StructuredModel(api)).invoke(query("A1", "B2"))
    assert state["stop"] == "plan_rejected" and state["rows"] == {}
    assert "PRIVATE" not in json.dumps(state) and not lab.calls and len(api.seen) == 1


@pytest.mark.parametrize(("intent", "path"), [
    (Intent(question="谢谢"), "direct"), (Intent(question="这个呢"), "clarify"),
    (Intent(question="A1", failed=True), "failed"),
])
def test_graph_guard_exit(lab, intent, path):
    """TEST-084 / SC-084 无事实路径零计划、工具与写入。"""
    api = Client(None)
    result = AgentGraph(run(), StructuredModel(api)).invoke(intent)
    assert result["decision"]["path"] == result["stop"] == path
    assert not api.seen and not lab.calls and not result["rows"]


@pytest.mark.parametrize("reason", ["invalid_scope", "cancelled", "expired"])
def test_graph_guard_before_model(lab, reason):
    """TEST-084 / SC-084 失去资格时拒绝首次模型调用。"""
    from knowledge.processor.query_process.agent.tools import ToolRun
    from knowledge.processor.query_process.retrieval.registry import Registry
    from knowledge.processor.query_process.config import get_config
    now = [2.]
    r = run(clock=lambda: now[0])
    if reason == "invalid_scope":
        r = ToolRun(Registry(get_config()))
    elif reason == "cancelled":
        r.cancelled.set()
    else:
        now[0] = r.request.deadline
    api = Client(plan_for("A1", "B2").model_dump_json())
    with pytest.raises((ValueError, TimeoutError), match=reason):
        AgentGraph(r, StructuredModel(api)).invoke(query("A1", "B2"))
    assert not api.seen and not lab.calls


def test_graph_guard_expiry(lab, monkeypatch):
    """TEST-084 / SC-084 排序时撤销不得再对下一份模型派发。"""
    from knowledge.processor.query_process.exceptions import QueryProcessError
    r = run()
    def cancel(pairs):
        lab.count("cancel")
        r.cancelled.set()
        return [1.] * len(pairs)
    monkeypatch.setattr(lab, "compute_score", cancel)
    model = StructuredModel(Client(plan_for("A1", "B2").model_dump_json()))
    with pytest.raises((QueryProcessError, ValueError)):
        AgentGraph(r, model).invoke(query("A1", "B2"))
    assert lab.calls["cancel"] == 1


def test_graph_guard_single(lab):
    """TEST-084 / SC-084 Fast 只用向量，复用实例不再派发。"""
    r = run()
    api = Client(None)
    agent = AgentGraph(r, StructuredModel(api))
    state = agent.invoke(query("A1"))
    assert state["usage"]["attempts"] == lab.calls["embedding"] == 1
    assert not api.seen and not lab.calls["kg_model"] and not lab.calls["hyde_model"]
    assert not lab.calls["write_user"] and not lab.calls["answer"]
    with pytest.raises(ValueError, match="already_started"):
        agent.invoke(query("B1", "B2"))
    assert not api.seen and lab.calls["embedding"] == 1


@pytest.mark.parametrize("width", [True, 0, 5, -1, 1.5])
def test_graph_guard_width(lab, width):
    """TEST-084 / SC-084 线程参数须在构图前拒绝。"""
    with pytest.raises(ValueError):
        AgentGraph(run(), width=width)
    assert not lab.calls


def test_graph_guard_deadline_cap(lab, monkeypatch):
    """TEST-084 / SC-084 宿主上限不得因配置过宽而扩大。"""
    from knowledge.processor.query_process.config import get_config
    monkeypatch.setattr(get_config(), "retrieval_timeout_s", 90.)
    assert run(clock=lambda: 4.).request.deadline == 29.


def test_graph_guard_deadline_clients(lab, monkeypatch):
    """TEST-084 / SC-084 计划和重排同步调用应使用同一受限工作池和截止。"""
    from knowledge.tools.milvus_utils import query_deadline
    api = Client(plan_for("A1", "B2").model_dump_json())
    observed = []
    def watch(fn):
        def record(*args):
            observed.append(query_deadline.get())
            return fn(*args)
        return record
    monkeypatch.setattr(api, "invoke", watch(api.invoke))
    monkeypatch.setattr(lab, "compute_score", watch(lab.compute_score))
    r = run()
    AgentGraph(r, StructuredModel(api)).invoke(query("A1", "B2"))
    assert observed == [r.request.deadline] * 3
