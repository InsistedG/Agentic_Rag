"""Phase 2 独立模拟页，从真实客户端边界到消息交付。"""
import pytest
from fastapi.testclient import TestClient

from knowledge.test.query.phase2_preview import create_preview
from knowledge.test.query.test_page_acceptance import ask
from knowledge.test.query.test_query_delivery import submit, events

ORIGIN = "http://127.0.0.1:18762"


def browser(app):
    return TestClient(app, base_url=ORIGIN, headers={"Origin": ORIGIN})


@pytest.fixture
def page(isolated, monkeypatch):
    app = create_preview(monkeypatch, ORIGIN)
    with browser(app) as client:
        yield client
    if hasattr(app.state, "lab"):
        assert not app.state.lab.calls["forbidden_storage"]


def test_preview_boundary(page):
    """SC-073、SC-075 / TEST-073、TEST-075 端口、身份和模板独立。"""
    response = page.get("/front/chat.html")
    assert response.status_code == 200
    assert "Phase 2" in response.text and "模拟" in response.text and "Phase 1" not in response.text
    assert all(text in response.text for text in ("A1 模拟单路超时", "A1 模拟全部失败", "A1 模拟中断",
                                                  "补充 B2", "仅", "内存", "流式输出", "清空对话"))
    assert "new EventSource(" in response.text and 'src="https://' not in response.text
    assert "connect-src 'self'" in response.headers["content-security-policy"]
    assert response.headers["cache-control"] == "no-store" and not page.cookies
    assert page.post("/upload").status_code == 404
    assert page.get("/front/chat.html", headers={"Host": "untrusted.invalid"}).status_code == 400
    assert page.post("/query", json={"query": "A1"}, headers={"Origin": "https://bad.invalid"}).status_code == 403
    ask(page, "A1 接口", False)
    assert list(page.cookies) == ["phase2_preview_18762"]
    lab = page.app.state.lab
    assert lab.calls["embedding"] == lab.calls["hyde"] == lab.calls["kg_load"] == 1
    assert lab.calls["status:ok"] == 3 and lab.calls["status:skipped"] == 1
    assert not lab.prompts and not lab.pairs


@pytest.mark.parametrize("stream", [True, False])
def test_preview_pair(page, stream):
    """SC-069、SC-073 / TEST-069、TEST-073 补充问题保留 A1，重复片不重复显示。"""
    sid, first = ask(page, "A1 和 B 系列有哪些接口？", stream)
    assert first["outcome"] == "clarification" and "A1" not in first["answer"]
    assert "B1" in first["answer"] and "B2" in first["answer"]
    assert getattr(page.app.state, "lab", None) is not None
    lab = page.app.state.lab
    assert lab.calls["embedding"] == lab.calls["hyde"] == lab.calls["kg_model"] == 0
    _, second = ask(page, "B2", stream, sid)
    assert second["outcome"] == "answer"
    assert second["answer"].count("A1") == second["answer"].count("B2") == 1
    assert "B1" not in second["answer"] and "DP" in second["answer"]
    assert lab.calls["answer"] == lab.calls["rerank"] == lab.calls["hyde"] == 1
    for query in ("a1，a1 b2", "A1\nB2", "A1、B2"):
        _, normal = ask(page, query, stream, sid)
        assert normal["answer"].count("A1") == normal["answer"].count("B2") == 1
    assert len(page.get("/history/" + sid).json()["items"]) == 10


@pytest.mark.parametrize("stream", [True, False])
def test_preview_recovery(page, stream):
    """SC-069、SC-074 / TEST-069、TEST-074 单支迟到、全部故障、正常空、中断和恢复。"""
    sid, partial = ask(page, "A1 模拟单路超时", stream)
    assert partial["outcome"] == "answer" and "HDMI" in partial["answer"]
    assert getattr(page.app.state, "lab", None) is not None
    lab = page.app.state.lab
    assert lab.late.wait(3)
    assert lab.calls["status:timeout"] == lab.calls["hyde"] == 1
    assert lab.calls["status:ok"] == 2 and lab.calls["rerank"] == 1
    _, empty = ask(page, "C1 有哪些接口？", stream, sid)
    assert empty["outcome"] == "insufficient" and "资料不足" in empty["answer"]
    assert lab.calls["answer"] == 1
    _, broken = ask(page, "A1 模拟全部失败", stream, sid)
    assert broken["outcome"] == "failed" and not broken["answer"]
    assert lab.calls["status:error"] == 3 and lab.calls["answer"] == 1
    _, cancelled = ask(page, "A1 模拟中断", stream, sid)
    assert cancelled["outcome"] == "failed" and not cancelled["answer"]
    _, fresh = ask(page, "A1 有哪些接口？", stream, sid)
    assert fresh["outcome"] == "answer" and fresh["answer"] == partial["answer"]
    replies = [r["text"] for r in page.get("/history/" + sid).json()["items"] if r["role"] == "assistant"]
    assert replies == [partial["answer"], fresh["answer"]]


def test_preview_owners(page):
    """SC-069、SC-074、SC-075 / TEST-069、TEST-074、TEST-075 两个主体、确认清空与重复同键。"""
    sid, _ = ask(page, "A1 接口", False)
    path = "/history/" + sid
    headers = {"Idempotency-Key": "p2-preview", "If-Match": "1"}
    with browser(page.app) as other:
        sid2, _ = ask(other, "B2 接口", True)
        assert other.get(path).status_code == other.delete(path, headers=headers).status_code == 404
        assert submit(other, sid, True, "x").status_code == 404
        ack = submit(page, sid, True, "A1 接口").json()
        assert other.get("/stream/" + ack["task_id"]).status_code == 404
        assert page.delete(path, headers=headers).json()["deleted_count"] == 4
        assert page.get("/stream/" + ack["task_id"]).status_code == 404
        assert page.get(path).json()["items"] == []
        row = submit(page, sid, True, "B1 接口").json()
        assert page.delete(path, headers=headers).json()["generation"] == 2
        assert "B1" in events(page.get("/stream/" + row["task_id"]))[-1][1]["answer"]
        assert len(other.get("/history/" + sid2).json()["items"]) == 2


def test_preview_restore(isolated, monkeypatch):
    """SC-075 / TEST-075 退出独立宿主，原进程中两个图引用均恢复。"""
    from knowledge.api import query_router
    from knowledge.processor.query_process import main_graph
    from knowledge.test.query.phase2_fixtures import Lab
    before = main_graph.query_app, query_router.query_app
    with monkeypatch.context() as patch:
        app = create_preview(patch, ORIGIN)
        assert main_graph.query_app is query_router.query_app and main_graph.query_app is not before[0]
        with browser(app) as client:
            _, answer = ask(client, "A1 接口", False)
        totals = app.state.lab.calls.copy()
    assert before == (main_graph.query_app, query_router.query_app)
    lab = Lab()
    lab.install(monkeypatch)
    out = main_graph.query_app.invoke({"original_query": "A1 接口", "evaluation": True})
    assert out["answer"] == answer["answer"] and "retrieval_events" not in out
    assert totals == app.state.lab.calls and lab.calls["answer"] == 1


@pytest.mark.parametrize("origin", ["http://0.0.0.0:18762", "http://127.0.0.1:18761",
                                    "http://127.0.0.1:99999", "http://127.0.0.1:18762/extra"])
def test_preview_origin(isolated, monkeypatch, origin):
    """SC-075 / TEST-075 独立实例只接受受控回环来源，保留原端口。"""
    with pytest.raises(ValueError):
        create_preview(monkeypatch, origin)


def test_preview_readability(page):
    """SC-074 / TEST-074 两种模式均用中文反馈，进度区域不渲染模板缩进。"""
    html = page.get("/front/chat.html").text
    assert "error === 'query_failed'" in html
    assert html.count("请稍后重试，或重新发送问题。") == 2
    assert ".msg.bot .bubble:has(.progress){white-space:normal}" in html
    assert ".msg.bot .answer{white-space:pre-wrap}" in html
    assert 'data-query="A1 模拟中断" title=' in html
