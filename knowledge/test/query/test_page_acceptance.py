"""从浏览器使用的真实查询路由检查本地功能验收环境。"""
import json

import pytest
from fastapi.testclient import TestClient

from knowledge.test.query.phase1_preview import create_preview

ORIGIN = "http://127.0.0.1:18761"


@pytest.fixture
def preview(isolated, monkeypatch):
    from knowledge.tools import mongo_history_utils as history

    # 离线入口不得初始化数据库连接。即使异常被业务降级，仍要在用例结束后检查。
    calls = []

    def forbidden(*args, **kwargs):
        calls.append("mongo_client")
        raise AssertionError("real client")

    monkeypatch.setattr(history, "MongoClient", forbidden)
    app = create_preview(monkeypatch, ORIGIN)
    with TestClient(app, base_url=ORIGIN, headers={"Origin": ORIGIN}) as client:
        yield client
    assert not calls


def test_page_offline(preview):
    """TEST-039 / SC-039 页面明确说明隔离范围，保留实际聊天交互，禁用外部资源。"""
    page = preview.get("/front/chat.html")
    assert page.status_code == 200
    assert "离线验收" in page.text and "模拟" in page.text
    assert 'id="streamToggle"' in page.text and 'id="btnClear"' in page.text
    assert "new EventSource(" in page.text and 'id="send"' in page.text
    assert 'src="https://' not in page.text
    assert "connect-src 'self'" in page.headers["content-security-policy"]
    assert "no-store" in page.headers["cache-control"]
    assert preview.post("/upload").status_code == 404


def ask(client, query, stream, sid=None):
    res = client.post("/query", json={"query": query, "is_stream": stream, "session_id": sid})
    assert res.status_code == 200
    data = res.json()
    if not stream:
        return data["session_id"], data
    response = client.get("/stream/" + data["task_id"])
    assert response.status_code == 200
    parts = response.text.strip().split("\n\n")
    events = [part.splitlines()[0] for part in parts]
    assert events[0] == "event: ready" and events[-1] == "event: final"
    assert events.count("event: final") == 1
    result = json.loads(parts[-1].splitlines()[1].removeprefix("data: "))
    if result["outcome"] == "answer":
        assert "event: delta" in events
    if result["outcome"] == "clarification":
        assert "event: delta" not in events
    return data["session_id"], result


@pytest.mark.parametrize("stream", [False, True])
def test_preview_clarification(preview, stream):
    """TEST-022、TEST-023、TEST-039 / SC-022、SC-023、SC-039 仅追问 B，补充后保留 A。"""
    sid, first = ask(preview, "A1 和 B 系列有哪些接口？", stream)
    assert first["outcome"] == "clarification" and "A1" not in first["answer"]
    assert "B1" in first["answer"] and "B2" in first["answer"]
    _, second = ask(preview, "B2", stream, sid)
    assert second["status"] == "completed" and second["outcome"] == "answer"
    assert second["answer"].count("A1") == second["answer"].count("B2") == 1
    assert "B1" not in second["answer"]
    rows = preview.get("/history/" + sid).json()["items"]
    assert [row["role"] for row in rows] == ["user", "assistant", "user", "assistant"]
    assert rows[-1]["text"] == second["answer"]


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("query, outcome, expected", [
    ("A1 有哪些接口？", "answer", "HDMI"),
    ("b1", "answer", "USB-C"),
    ("C1 有哪些接口？", "insufficient", "资料不足"),
    ("有哪些接口？", "clarification", "具体型号"),
    ("D5", "clarification", "D5"),
])
def test_preview_outcomes(preview, stream, query, outcome, expected):
    """TEST-024、TEST-026、TEST-039 / SC-024、SC-026、SC-039 缺型号、未匹配、空召回及成功。"""
    _, result = ask(preview, query, stream)
    assert result["status"] == "completed" and result["outcome"] == outcome
    assert expected in result["answer"]


@pytest.mark.parametrize("stream", [False, True])
def test_preview_recovery(preview, stream):
    """TEST-036 / SC-036 中断后发新问题可恢复，刷新历史没有残稿。"""
    sid, failed = ask(preview, "A1 模拟中断", stream)
    assert failed["status"] == "failed" and not failed["answer"]
    _, recovered = ask(preview, "B2", not stream, sid)
    assert recovered["status"] == "completed" and "B2" in recovered["answer"]
    items = preview.get("/history/" + sid).json()["items"]
    assert [r["text"] for r in items if r["role"] == "assistant"] == [recovered["answer"]]


def test_preview_clear_and_isolation(preview):
    """TEST-029、TEST-033 / SC-029、SC-033 清空后旧键重试和另一浏览器的归属保护。"""
    sid, _ = ask(preview, "A1", True)
    path = "/history/" + sid
    headers = {"Idempotency-Key": "preview-clear", "If-Match": "1"}
    with TestClient(preview.app, base_url=ORIGIN, headers={"Origin": ORIGIN}) as other:
        other_id, _ = ask(other, "B2", False)
        assert other.get(path).status_code == 404
        assert other.delete(path, headers=headers).status_code == 404
        assert preview.delete(path, headers=headers).json()["deleted_count"] == 2
        assert preview.get(path).json()["items"] == []
        _, fresh = ask(preview, "B1", False, sid)
        assert preview.delete(path, headers=headers).json()["generation"] == 2
        assert preview.get(path).json()["items"][-1]["text"] == fresh["answer"]
        assert len(other.get("/history/" + other_id).json()["items"]) == 2


@pytest.mark.parametrize("query", ["A1 B2", "a1，b2", "A1、A1 和 B2"])
def test_preview_distinct_models(preview, query):
    """TEST-022、TEST-039 / SC-022、SC-039 大小写、分隔符和重复输入不丢已识别型号。"""
    _, result = ask(preview, query, False)
    assert result["outcome"] == "answer"
    assert result["answer"].count("A1") == result["answer"].count("B2") == 1


def test_preview_rejects_foreign_origin(preview):
    """TEST-030 / SC-030 浏览器来源、访问主机与 Cookie 均隔离。"""
    assert preview.get("/front/chat.html", headers={"Host": "untrusted.invalid"}).status_code == 400
    response = preview.post("/query", json={"query": "A1"}, headers={"Origin": "https://other.invalid"})
    assert response.status_code == 403
    assert not preview.cookies
    ask(preview, "A1", False)
    assert list(preview.cookies) == ["phase1_preview_18761"]
