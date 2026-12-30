"""端到端检查真实 HTTP 和影子宿主隔离。"""
import json

import pytest
from fastapi.testclient import TestClient

from knowledge.test.query.agent_preview import create_shadow

ORIGIN = "http://127.0.0.1:18783"


def test_shadow_page(isolated, monkeypatch):
    """TEST-085 / SC-085 隔离入口禁外发，不切换普通服务。"""
    from knowledge.api import query_router
    before = query_router.query_app
    with monkeypatch.context() as patch:
        app = create_shadow(patch, ORIGIN)
        with TestClient(app, base_url=ORIGIN) as client:
            page = client.get("/front/chat.html")
            assert page.status_code == 200
            for label in ("影子", "双屏并用", "计划拒绝", "离线模拟", "不发布商品结论"):
                assert label in page.text
            assert '<script src=' not in page.text
            assert "connect-src 'self'" in page.headers["content-security-policy"]
            assert client.post("/query", json={"query": "A1"}).status_code == 403
    assert query_router.query_app is before


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize(("text", "part", "calls"), [
    ("A1 有哪些接口？", "快速检索", 1),
    ("H1 通过 D1 同时连接 S1 和 S2，1080p 75Hz 可行吗？", "4 项", 4),
    ("H1 通过扩展坞接 S1 和 S2", "扩展坞", 0),
    ("你好", "直接回复", 0),
    ("A1、B2 模拟非法计划", "计划已拒绝", 0),
])
def test_shadow_path(isolated, monkeypatch, stream, text, part, calls):
    """TEST-085 / SC-085 双模式只发布路径和任务计数。"""
    app = create_shadow(monkeypatch, ORIGIN)
    with TestClient(app, base_url=ORIGIN, headers={"origin": ORIGIN}) as client:
        response = client.post("/query", json={"query": text, "is_stream": stream, "evaluation": True,
                                              "web": True, "tool": "write"})
        assert response.status_code == 200
        data = response.json()
        if stream:
            body = client.get("/stream/" + data["task_id"]).text
            assert body.count("event: final") == 1 and "event: delta" not in body
            out = json.loads(body.split("event: final\ndata: ")[-1])
        else:
            out = data
        assert part in out["answer"]
        assert "USB-A" not in out["answer"] and "不能同时" not in out["answer"]
        assert app.state.lab.calls["embedding"] == calls
        assert not app.state.lab.calls["answer"]
        assert client.get("/history/" + data["session_id"]).json()["items"] == []


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize(("q", "size"), [
    ("A1 有哪些接口？", 1), ("H1 通过 D1 同时连接 S1 和 S2", 4),
    ("A1、B2 模拟非法计划", 0), ("H1 通过扩展坞接 S1", 0)
])
def test_shadow_progress(isolated, monkeypatch, stream, q, size):
    """TEST-085 / SC-085 终态只列已执行的检索，拒绝和追问不伪造检索阶段。"""
    app = create_shadow(monkeypatch, ORIGIN)
    with TestClient(app, base_url=ORIGIN, headers={"origin": ORIGIN}) as client:
        out = client.post("/query", json={"query": q, "is_stream": stream}).json()
        if stream:
            body = client.get("/stream/" + out["task_id"]).text
            out = json.loads(body.split("event: final\ndata: ")[-1])
        assert out["done_list"] == ["路径判断"] + [f"检索任务 {i}" for i in range(1, size + 1)]
        assert out["running_list"] == []
