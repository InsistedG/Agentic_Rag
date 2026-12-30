"""TEST-237 / SC-237 只用启动时冻结的 12 题，标准问法独立执行。"""
import json
import re

from fastapi.testclient import TestClient
import pytest

from knowledge.processor.query_process.agent.graph import AgentGraph
from knowledge.processor.query_process.retrieval.executor import Executor
from knowledge.test.query.agent_samples import SamplePlanner
from knowledge.test.query.test_workbench_origins import FIELD, ORIGIN, _post
from knowledge.test.query.workbench_preview import create_preview


CASES = [
    ("A1 有什么接口？", ("A1",)),
    ("A1 的接口有哪些？", ("A1",)),
    ("请问 B2 的端口有几个？", ("B2",)),
    ("A1 和 B2 接口有什么区别？", ("A1", "B2")),
    ("B2 与 A1 分别有哪些端口？", ("B2", "A1")),
    ("A1、B2 的接口对比", ("A1", "B2")),
    ("A1 的接口有什么限制？", ()),
    ("A1 接口有什么区别？", ()),
    ("A1 和 B3 接口有什么区别？", ()),
    ("A 1 的接口有哪些？", ()),
    ("A1 和 B2 的接口及供电有何区别？", ()),
    ("A1 和 B2 和 C1 的接口有哪些？", ()),
]


@pytest.mark.parametrize("stream", [False, True], ids=["sync", "sse"])
@pytest.mark.parametrize("question,items", CASES, ids=[f"I{i:02}" for i in range(1, 13)])
def test_interface_delivery(isolated, monkeypatch, question, items, stream):
    """TEST-237 / SC-237 路由、模型请求、工具与原片都取自同一次单轮宿主调用。"""
    app = create_preview(monkeypatch, ORIGIN)
    lab = app.state.lab
    paths, requests = [], []
    invoke, model, execute = AgentGraph.invoke, SamplePlanner.invoke, Executor.execute

    def observe(graph, intent):
        result = invoke(graph, intent)
        paths.append((intent.question, result["decision"]["path"], intent.items))
        return result

    def plan(planner, messages):
        requests.append(json.loads(messages[-1].content))
        return model(planner, messages)

    def tool(*args, **kwargs):
        lab.count("execute")
        return execute(*args, **kwargs)

    monkeypatch.setattr(AgentGraph, "invoke", observe)
    monkeypatch.setattr(SamplePlanner, "invoke", plan)
    monkeypatch.setattr(Executor, "execute", tool)
    with TestClient(app, base_url=ORIGIN, headers={"Origin": ORIGIN}) as client:
        row = _post(client, stream, question)
        calls = lab.calls.copy()
        n = len(items)
        print("INTERFACE", CASES.index((question, items)) + 1, "sse" if stream else "sync",
              paths[0][1], row["outcome"], len(requests), sum("goals" in req for req in requests),
              calls["execute"], calls["embedding"], len(row.get(FIELD, [])))
        assert paths == [(question, ("clarify", "fast", "agentic")[n], items)]
        assert len(requests) == int(n == 2)
        if requests:
            assert requests[0]["question"] == question
            assert tuple(g["item"] for g in requests[0]["goals"]) == items
        assert calls["execute"] == calls["embedding"] == n
        assert not any(calls[k] for k in ("hyde", "kg_load", "resolve_model", "item_match", "answer"))
        assert row["status"] == "completed" and not row["error"]
        if not items:
            assert row["outcome"] == "clarify" and "请补充或确认" in row["answer"]
            assert FIELD not in row and "原片" not in row["answer"] and "答案已核验" not in row["done_list"]
            return
        assert row["outcome"] == "facts" and "答案已核验" in row["done_list"]
        standard = f"{items[0]} 有哪些接口？" if n == 1 else f"对比 {items[0]} 和 {items[1]} 的接口"
        baseline = _post(client, stream, standard)
        assert row["answer"] == baseline["answer"] and row[FIELD] == baseline[FIELD]
        refs = re.findall(r"^(.+)〔(\w+) · 原片 (-?[0-9]+)〕$", row["answer"], re.M)
        assert tuple(item for _, item, _ in refs) == items and len(row[FIELD]) == n
        for text, item, cid in refs:
            assert [text] == lab.catalog(item, "embedding")
            assert cid == str(lab.entry(item, text)["chunk_id"])
            assert {"item": item, "chunk_id": cid,
                    "hits": [{"channel": "embedding", "round": 1}]} in row[FIELD]


@pytest.mark.parametrize("stream", [False, True], ids=["sync", "sse"])
def test_interface_delivery_partial(isolated, monkeypatch, stream):
    """TEST-237 / SC-237 独立故障回放。I04 缺少 B2 手册时不得把未查到说成不具备。"""
    app = create_preview(monkeypatch, ORIGIN)
    catalog = app.state.lab.catalog
    monkeypatch.setattr(app.state.lab, "catalog", lambda item, tool: [] if item == "B2" else catalog(item, tool))
    with TestClient(app, base_url=ORIGIN, headers={"Origin": ORIGIN}) as client:
        baseline = _post(client, stream, "对比 A1 和 B2 的接口")
        assert baseline["outcome"] == "unknown" and "B2 的接口未找到适用依据" in baseline["answer"]
        row = _post(client, stream, CASES[3][0])
        assert row["outcome"] == baseline["outcome"] and row["answer"] == baseline["answer"]
        assert row[FIELD] == baseline[FIELD] and [r["item"] for r in row[FIELD]] == ["A1"]
