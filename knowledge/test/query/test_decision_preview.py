"""仅通过隔离宿主验证查询终态，发布前不允许露出草稿。"""
import json
from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest
from fastapi.testclient import TestClient

from knowledge.test.query.decision_preview import create_preview
from knowledge.test.query.decision_samples import chain

ORIGIN = "http://127.0.0.1:18764"


def preview(app):
    return TestClient(app, base_url=ORIGIN, headers={"origin": ORIGIN})


def send(client, query, stream):
    response = client.post("/query", json={"query": query, "is_stream": stream,
                                            "allow_web": True, "budget": 999})
    assert response.status_code == 200
    body = response.json()
    if not stream:
        return body
    stream = client.get("/stream/" + body["task_id"]).text
    assert stream.count("event: final") == 1 and "event: delta" not in stream
    before, after = stream.split("event: final\ndata: ")
    assert before.startswith("event: ready") and "event: progress" in before
    assert all(word not in before for word in ("原片", "PRIVATE", "不可行", "1080p", "USB", "草稿"))
    return dict(json.loads(after), session_id=body["session_id"])


def test_decision_preview_ui(isolated, monkeypatch):
    """TEST-098 / SC-098 独立页面仅同源，关闭后恢复普通图。"""
    from knowledge.api import query_router
    before = query_router.query_app
    with monkeypatch.context() as patch:
        with preview(create_preview(patch, ORIGIN)) as client:
            page = client.get("/front/chat.html")
            assert page.status_code == 200
            for part in ("掌柜智库", "双屏互斥", "定向补查", "证据冲突", "离线模拟", "核验"):
                assert part in page.text
            assert "connect-src 'self'" in page.headers["content-security-policy"]
            assert "<script src=" not in page.text and "innerHTML" not in page.text
            assert client.post("/query", json={"query": "A1"},
                               headers={"origin": "https://example.invalid"}).status_code == 403
    assert query_router.query_app is before


@pytest.mark.parametrize("stream", [True, False])
@pytest.mark.parametrize(("q", "part"), [
    (chain().question, "不可行"), (chain("D2").question, "条件下可行"),
    (chain("D3").question, "无法确认"), (chain("D4").question, "不支持"),
    (chain("D5").question, "资料冲突"), ("H1 经扩展坞接两个屏幕", "扩展坞"),
    ("对比 A1 和 B2 的接口", "DP 接口"),
])
def test_decision_preview_paths(isolated, monkeypatch, stream, q, part):
    """TEST-098 / SC-098 同步与 SSE 结论及引用一致，候选不写正式历史。"""
    app = create_preview(monkeypatch, ORIGIN)
    with preview(app) as client:
        out = send(client, q, stream)
        assert part in out["answer"] and "PRIVATE" not in str(out)
        assert out["status"] == "completed" and not out["running_list"]
        if "D4" in q:
            assert "定向补查 1" in out["done_list"]
        if "扩展坞" not in q:
            assert "答案已核验" in out["done_list"] and "原片" in out["answer"]
        assert client.get("/history/" + out["session_id"]).json()["items"] == []


@pytest.mark.parametrize("stream", [True, False])
def test_decision_preview_failure(isolated, monkeypatch, stream):
    """TEST-098 / SC-098 真实工具故障与后续成功隔离。"""
    app = create_preview(monkeypatch, ORIGIN)
    with preview(app) as client:
        broken = send(client, "T1 有哪些接口？", stream)
        assert broken["status"] == "failed" and not broken["answer"]
        assert "SYNTHETIC_PRIVATE" not in str(broken)
        assert "USB" in send(client, "A1 有哪些接口？", stream)["answer"]


def test_decision_preview_gate(isolated, monkeypatch):
    """TEST-098 / SC-098 核验被屏障卡住时只有安全进度，释放后仅一次终态。"""
    from knowledge.processor.query_process.agent import service
    from knowledge.utils.sse_util import get_sse_queue
    from knowledge.api import query_router
    app = create_preview(monkeypatch, ORIGIN)
    reached, release, ids = Event(), Event(), []
    original, create = service.review, query_router.create_sse_queue
    def gate(*args, **kwargs):
        reached.set()
        assert release.wait(5)
        return original(*args, **kwargs)
    def watch(task):
        ids.append(task)
        return create(task)
    monkeypatch.setattr(service, "review", gate)
    monkeypatch.setattr(query_router, "create_sse_queue", watch)
    with preview(app) as client, ThreadPoolExecutor(1) as pool:
        future = pool.submit(client.post, "/query", json={"query": chain().question, "is_stream": True})
        try:
            assert reached.wait(3)
            queue = get_sse_queue(ids[0])
            with queue.mutex:
                events = list(queue.queue)
            assert events and {row["event"] for row in events} == {"progress"}
            assert "原片" not in str(events) and not future.done()
        finally:
            release.set()
        assert future.result().status_code == 200
        body = client.get("/stream/" + ids[0]).text
        assert body.count("event: final") == 1 and "不可行" in body
