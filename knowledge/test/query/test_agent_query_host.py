"""TEST-212 / SC-212 进程内真实 HTTP、单轮 Agent 图与核验交付，只替代外部客户端。"""
import re
from unittest.mock import Mock

import pytest

from knowledge.test.query.agent_samples import SamplePlanner
from knowledge.test.query.decision_samples import DecisionLab, chain
from knowledge.test.query.memory_samples import preview_chapters
from knowledge.test.query.phase2_fixtures import McpProbe, install_stores
from knowledge.test.query.test_query_delivery import browser, events, submit


@pytest.fixture
def boundaries(isolated, monkeypatch):
    from knowledge.api import query_router
    from knowledge.processor.query_process.nodes.web_search_mcp import WebSearchMcpNode

    lab = DecisionLab(preview_chapters)
    lab.install(monkeypatch)
    _, messages = install_stores(monkeypatch, lab)
    mcp = McpProbe(monkeypatch)
    web = Mock(side_effect=AssertionError("unexpected web call"))
    monkeypatch.setattr(WebSearchMcpNode, "process", web)
    legacy = Mock(side_effect=lambda state: iter([{"answer_output": {"answer": "旧图", "outcome": "answer"}}]))
    monkeypatch.setattr(query_router.query_app, "stream", legacy)
    yield lab, legacy
    web.assert_not_called()
    assert not mcp.events and not messages.rows
    assert not any(lab.calls[k] for k in ("write_user", "write_assistant", "backfill", "forbidden_storage",
                                          "clear_summary", "clear_fragments", "history_reads", "answer"))


def _candidate():
    from knowledge.api.query_router import create_query_app
    from knowledge.processor.query_process.agent.catalog import B1Catalog
    from knowledge.processor.query_process.config import get_config
    from knowledge.processor.query_process.retrieval.registry import Registry
    from knowledge.services.agent_query_service import AgentQueryService

    pairs = tuple(("H1", f"D{i}", "S1", "S2") for i in range(1, 6))
    catalog = B1Catalog(interfaces=("A1", "B2", "C1", "T1"), layouts=(*pairs, ("H1", "D2", "S5", "S6")))
    service = AgentQueryService(catalog=catalog, registry=Registry(get_config()),
                                snapshot="test-v1", planner=SamplePlanner())
    return create_query_app(query_runner=service)


def test_agent_query_host_independent(boundaries):
    """TEST-212 / SC-212 默认实例和候选实例交替处理同一问法，旧图只接受默认请求。"""
    from knowledge.api.query_router import create_query_app

    lab, legacy = boundaries
    default = create_query_app(query_runner=None)
    question = "A1 有哪些接口？"
    with browser(default) as old, browser(_candidate()) as agent:
        assert submit(agent, stream=False, query=question).json()["outcome"] == "facts"
        legacy.assert_not_called()
        assert submit(old, stream=False, query=question).json()["answer"] == "旧图"
        result = submit(agent, stream=False, query=question).json()
        assert result["outcome"] == "facts" and "USB-A" in result["answer"]
        legacy.assert_called_once()
        assert lab.calls["embedding"] == 2


def _submit(c, question, stream, sid=None):
    # 未声明参数不得为单轮入口开启 Web、私有投影或绕过核验。
    post = c.post("/query", json={"query": question, "is_stream": stream, "session_id": sid,
                                   "query_runner": "legacy", "allow_web": True, "snapshot": "client",
                                   "plan": ["web"], "budget": 0, "collect_origins": True})
    assert post.status_code == 200
    result = post.json()
    if sid:
        assert result["session_id"] == sid
    sid = result["session_id"]
    if stream:
        assert "answer" not in result
        response = c.get("/stream/" + result["task_id"])
        assert response.status_code == 200
        frames = events(response)
        assert frames[0] == ("ready", {}) and frames[-1][0] == "final"
        result = frames[-1][1]
        assert any(name == "progress" for name, _ in frames)
        for name, data in frames[1:-1]:
            if name == "node_log":
                assert set(data) == {"msg"} and re.fullmatch(r"答案字数 [0-9]+", data["msg"])
            else:
                assert name == "progress"
                assert set(data) == {"status", "done_list", "running_list"}
                assert data["status"] == "processing"
                assert set(data["done_list"] + data["running_list"]) <= set(result["done_list"])
    assert not result["running_list"] and "路径与取证" in result["done_list"]
    assert all(re.fullmatch(r"[\u4e00-\u9fff]+(?: [12])?", s) for s in result["done_list"])
    for marker in ("SYNTH", "test-v1", "legacy", "citation_origins", "旧图", "模拟手册"):
        assert marker not in str(result)
    return sid, result


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("question,code,items,embedding,hyde,kg,plans", [
    ("你好", "direct", (), 0, 0, 0, 0),
    ("H1 通过扩展坞同时连接 S1 和 S2，1080p 75Hz 可行吗？", "clarify", (), 0, 0, 0, 0),
    ("SYNTH_SENTINEL 与 A1 的接口", "clarify", (), 0, 0, 0, 0),
    ("A1 有哪些接口？", "facts", ("A1",), 1, 0, 0, 0),
    ("对比 A1 和 B2 的接口", "facts", ("A1", "B2"), 2, 0, 0, 1),
    (chain("D2").question, "yes", ("H1", "D2", "S1", "S2"), 4, 0, 0, 1),
    (chain("D1").question, "no", ("H1", "D1", "S1", "S2"), 4, 0, 0, 1),
    (chain("D3").question, "unknown", ("H1", "S1", "S2"), 4, 1, 0, 1),
    (chain("D4").question, "no", ("H1", "D4", "S1", "S2"), 4, 1, 0, 1),
    (chain("D5").question, "conflict", ("H1", "D5", "S1", "S2"), 4, 0, 0, 1),
    ("H1 通过 D2 同时连接 S5 和 S6，1080p 75Hz 可行吗？", "yes", ("H1", "D2", "S5", "S6"), 4, 2, 1, 2),
    ("C1 的接口", "unknown", (), 1, 1, 0, 0),
    ("T1 的接口", "failed", (), 1, 0, 0, 0),
])
def test_agent_query_host_result(boundaries, monkeypatch, stream, question, code, items, embedding, hyde, kg, plans):
    """TEST-212 / SC-212 单图真实调度。核对动态规划、每路调用和引用原文，失败不向旧图重投。"""
    lab, legacy = boundaries
    planner = SamplePlanner.invoke

    def count(self, messages):
        lab.count("plan")
        return planner(self, messages)

    monkeypatch.setattr(SamplePlanner, "invoke", count)
    with browser(_candidate()) as c:
        _, result = _submit(c, question, stream)
    legacy.assert_not_called()
    assert result["outcome"] == code
    assert (lab.calls["embedding"], lab.calls["hyde"], lab.calls["kg_load"], lab.calls["plan"]) == (
        embedding, hyde, kg, plans)
    assert lab.calls["hyde_model"] == hyde and lab.calls["kg_model"] == kg
    if code == "failed":
        assert result["status"] == "failed" and result["error"] == "query_failed" and not result["answer"]
        assert "答案已核验" not in result["done_list"]
        return
    assert result["status"] == "completed" and not result["error"] and result["answer"]
    assert ("答案已核验" in result["done_list"]) == (code not in ("direct", "clarify"))
    if kg:
        assert "重排剩余任务" in result["done_list"] and "复核条件 2" in result["done_list"]
    expected = []
    for item in items:
        channel = {"D4": "hyde", "S5": "hyde", "S6": "kg"}.get(item, "embedding")
        for text in preview_chapters(item, channel):
            expected.append((text, item, str(lab.entry(item, text)["chunk_id"])))
    shown = re.findall(r"^(.+)〔([A-Z0-9]+) · 原片 ([0-9]+)〕$", result["answer"], re.M)
    assert sorted(shown) == sorted(expected) and len(shown) == result["answer"].count("原片")


@pytest.mark.parametrize("stream", [False, True])
def test_agent_query_host_single_turn(boundaries, stream):
    """TEST-212 / SC-212 同一已授权会话复查不能借用上轮实体，失败后能继续独立查询。"""
    lab, legacy = boundaries
    with browser(_candidate()) as c:
        sid, first = _submit(c, "A1 的接口", stream)
        assert first["outcome"] == "facts"
        _, follow = _submit(c, "它有哪些接口？", not stream, sid)
        assert follow["outcome"] == "clarify" and "A1" not in follow["answer"]
        _, fault = _submit(c, "T1 的接口", stream, sid)
        assert fault["outcome"] == "failed" and not fault["answer"]
        _, fresh = _submit(c, "B2 的接口", not stream, sid)
        assert fresh["outcome"] == "facts" and "DP 接口" in fresh["answer"] and "A1" not in fresh["answer"]
    legacy.assert_not_called()
    assert lab.calls["embedding"] == 3
