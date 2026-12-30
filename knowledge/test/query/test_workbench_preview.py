"""使用本地合成目录，走真实单轮工作台和查询路由。"""
from importlib.util import find_spec
import json
import os
import re
from unittest.mock import Mock

from fastapi.testclient import TestClient
import pytest


ORIGIN = "http://127.0.0.1:18767"
LAYOUTS = [["H1", f"D{i}", "S1", "S2"] for i in range(1, 6)] + [["H1", "D2", "S5", "S6"]]


def _preview():
    assert find_spec("knowledge.test.query.workbench_preview"), "未装配独立回环入口"
    from knowledge.test.query import workbench_preview
    return workbench_preview


@pytest.mark.parametrize("origin", [
    "http://127.0.0.1:18764", "http://127.0.0.1:18765", "http://127.0.0.1:18766",
    "http://127.0.0.1:18768", "http://0.0.0.0:18767", "http://localhost:18767",
    "https://127.0.0.1:18767", ORIGIN + "/", ORIGIN + "\n", None,
])
def test_workbench_preview_origin(isolated, monkeypatch, origin):
    """TEST-226 / SC-226 拒绝其他地址，拒绝时不修改签名和旧站状态。"""
    from knowledge.api import query_access, query_router

    original = query_router.query_app, query_access.COOKIE, os.environ["QUERY_ORIGIN"]
    previous = os.environ["QUERY_SIGNING_KEY"]
    with pytest.raises(ValueError):
        _preview().create_preview(monkeypatch, origin)
    assert (query_router.query_app, query_access.COOKIE, os.environ["QUERY_ORIGIN"]) == original
    assert os.environ["QUERY_SIGNING_KEY"] == previous


@pytest.mark.parametrize("port", [18764, 18766, 18767, 18768])
def test_workbench_preview_cli(isolated, monkeypatch, port):
    """TEST-226 / SC-226 使用现有禁止外联的预览启动器，参数测试绝不启动监听。"""
    from knowledge.test.query import agent_preview

    serve = Mock()
    monkeypatch.setattr(agent_preview, "serve", serve)
    preview = _preview()
    args = ["--port", str(port), "--lifetime", "86400"]
    if port == 18767:
        preview.main(args)
        serve.assert_called_once_with(preview.create_preview, 18767, 86400)
    else:
        with pytest.raises(SystemExit) as stopped:
            preview.main(args)
        assert stopped.value.code == 2
        serve.assert_not_called()


def test_workbench_preview_entry(isolated, monkeypatch):
    """TEST-226 / SC-226 独立宿主须提供带模拟标记和完整许可目录的真实页面。"""
    from knowledge.api import query_router

    original = query_router.query_app
    app = _preview().create_preview(monkeypatch, ORIGIN)
    with TestClient(app, base_url=ORIGIN) as client:
        page = client.get("/front/chat.html")
        assert page.status_code == 200
        catalog, = re.findall(r'<script\b[^>]*\bid="catalog"[^>]*>(.*?)</script>', page.text, re.S)
        assert json.loads(catalog) == {"interfaces": ["A1", "B2", "C1", "T1"],
                                      "layouts": LAYOUTS, "simulated": True}
        assert "no-store" in page.headers["cache-control"]
        assert "connect-src 'self'" in page.headers["content-security-policy"]
        assert client.get("/docs").status_code == client.get("/history/test").status_code == 404
    assert query_router.query_app is original


def test_workbench_preview_isolation(isolated, monkeypatch):
    """TEST-226 / SC-226 只接收同源查询，隔离 Cookie 与签名，退出后恢复旧配置。"""
    from knowledge.api import query_access, query_router

    original = query_router.query_app, query_access.COOKIE, os.environ["QUERY_ORIGIN"]
    keys = set()
    for _ in range(2):
        with monkeypatch.context() as patch:
            app = _preview().create_preview(patch, ORIGIN)
            keys.add(os.environ["QUERY_SIGNING_KEY"])
            with TestClient(app, base_url=ORIGIN) as client:
                assert client.get("/front/chat.html", headers={"Host": "foreign.invalid"}).status_code == 400
                for headers in ({}, {"Origin": "http://127.0.0.1:18765"}):
                    assert client.post("/query", headers=headers, json={"query": "A1 的接口"}).status_code == 403
                assert not app.state.lab.calls and not client.cookies
                result = client.post("/query", headers={"Origin": ORIGIN}, json={"query": "你好"})
                assert result.status_code == 200 and result.json()["outcome"] == "direct"
                assert list(client.cookies) == ["workbench_preview_18767"]
                assert query_router.query_app is original[0]
        assert (query_router.query_app, query_access.COOKIE, os.environ["QUERY_ORIGIN"]) == original
    assert len(keys) == 2 and all(len(key) >= 32 for key in keys)


@pytest.fixture
def workbench(isolated, monkeypatch):
    from knowledge.api import query_router
    from knowledge.processor.query_process.agent.catalog import B1Catalog
    from knowledge.processor.query_process.agent.graph import AgentGraph
    from knowledge.processor.query_process.retrieval.executor import Executor
    from knowledge.services.agent_query_service import AgentQueryService
    from knowledge.test.query.agent_samples import SamplePlanner
    from knowledge.test.query.phase2_fixtures import McpProbe

    legacy = query_router.query_app
    mcp = McpProbe(monkeypatch)
    app = _preview().create_preview(monkeypatch, ORIGIN)
    lab = app.state.lab

    def observe(cls, method, label):
        original = getattr(cls, method)

        def counted(*args, **kwargs):
            lab.count(label)
            return original(*args, **kwargs)

        monkeypatch.setattr(cls, method, counted)

    observe(AgentQueryService, "stream", "service")
    observe(B1Catalog, "resolve", "catalog")
    observe(AgentGraph, "invoke", "graph")
    observe(Executor, "execute", "execute")
    observe(SamplePlanner, "invoke", "plan")
    with TestClient(app, base_url=ORIGIN, headers={"Origin": ORIGIN}) as client:
        yield client, lab.calls
    assert query_router.query_app is legacy and not mcp.events
    assert not any(lab.calls[key] for key in (
        "history_reads", "write_user", "write_assistant", "clear_summary", "clear_fragments",
        "backfill", "forbidden_storage", "answer", "resolve_model", "item_match",
    ))


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("question,code,part,citations,counts", [
    ("A1 有哪些接口？", "facts", "USB-A", 1, (1, 0, 0, 0)),
    ("对比 A1 和 B2 的接口", "facts", "DP 接口", 2, (2, 0, 0, 1)),
    ("H1 通过扩展坞同时连接 S1 和 S2，1080p 75Hz 可行吗？", "clarify", "扩展坞型号", 0, (0, 0, 0, 0)),
    ("H1 通过 D2 同时连接 S1 和 S2，1080p 可行吗？", "clarify", "刷新率", 0, (0, 0, 0, 0)),
    ("H1 通过 D1 同时连接 S5 和 S6，1080p 75Hz 可行吗？", "clarify", "目录内", 0, (0, 0, 0, 0)),
    ("H1 通过 D1 同时连接 S1 和 S2，1080p 75Hz 可行吗？", "no", "不可行", 4, (4, 0, 0, 1)),
    ("H1 通过 D2 同时连接 S1 和 S2，1080p 75Hz 可行吗？", "yes", "条件下可行", 4, (4, 0, 0, 1)),
    ("H1 通过 D3 同时连接 S1 和 S2，1080p 75Hz 可行吗？", "unknown", "资料不足", 3, (4, 1, 0, 1)),
    ("H1 通过 D4 同时连接 S1 和 S2，1080p 75Hz 可行吗？", "no", "不支持", 4, (4, 1, 0, 1)),
    ("H1 通过 D5 同时连接 S1 和 S2，1080p 75Hz 可行吗？", "conflict", "资料冲突", 5, (4, 0, 0, 1)),
    ("H1 通过 D2 同时连接 S5 和 S6，1080p 75Hz 可行吗？", "yes", "条件下可行", 4, (4, 2, 1, 2)),
    ("C1 的接口", "unknown", "资料不足", 0, (1, 1, 0, 0)),
])
def test_workbench_preview_result(workbench, question, code, part, citations, counts, stream):
    """TEST-226 / SC-226 双模式均运行同一真实宿主，核对每路取证、补查次数和最终原片。"""
    from knowledge.test.query.test_agent_query_host import _submit

    client, calls = workbench
    _, out = _submit(client, question, stream)
    assert out["status"] == "completed" and not out["error"]
    assert out["outcome"] == code and part in out["answer"] and "workbench-v1" not in str(out)
    assert calls["service"] == calls["catalog"] == calls["graph"] == 1
    assert tuple(calls[k] for k in ("embedding", "hyde", "kg_load", "plan")) == counts
    assert calls["execute"] == sum(counts[:3])
    ids = re.findall(r" · 原片 ([0-9]+)〕", out["answer"])
    assert len(ids) == len(set(ids)) == citations and all(int(cid) > 2**53 for cid in ids)
    assert ("答案已核验" in out["done_list"]) == (code != "clarify")
    if counts[-1] == 2:
        assert "重排剩余任务" in out["done_list"] and "复核条件 2" in out["done_list"]


@pytest.mark.parametrize("stream", [False, True])
def test_workbench_preview_failure(workbench, stream):
    """TEST-226 / SC-226 故障不重投，下一问恢复，已核查过的型号不得在单轮入口自动继承。"""
    from knowledge.test.query.test_agent_query_host import _submit

    client, calls = workbench
    sid, failed = _submit(client, "T1 的接口", stream)
    assert failed["status"] == failed["outcome"] == "failed"
    assert not failed["answer"] and failed["error"] == "query_failed"
    assert "答案已核验" not in failed["done_list"]
    _, fresh = _submit(client, "A1 的接口", not stream, sid)
    assert fresh["outcome"] == "facts" and "A1 · 原片 9103463245941075" in fresh["answer"]
    _, follow = _submit(client, "它有哪些接口？", stream, sid)
    assert follow["outcome"] == "clarify" and "A1" not in follow["answer"]
    assert calls["service"] == calls["catalog"] == calls["graph"] == 3
    assert calls["execute"] == calls["embedding"] == 2
    assert client.get("/history/" + sid).status_code == 404
