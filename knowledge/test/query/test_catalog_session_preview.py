"""SC-416 / TEST-416 · 回环目录页实际应用，网络、凭证和存储隔离。"""
import re

import pytest
from fastapi.testclient import TestClient

from knowledge.api import query_router
from knowledge.test.query.bge_markdown import corpus
from knowledge.test.query.decision_samples import chain
from knowledge.test.query.test_catalog_session_http import consume, focus, send, HIGH


ORIGIN = "http://127.0.0.1:18777"
PAGE = "/front/chat.html"


@pytest.fixture
def client(isolated, monkeypatch):
    from knowledge.test.query.catalog_session_preview import create_preview

    previous = query_router.query_app
    app = create_preview(monkeypatch, ORIGIN)
    assert query_router.query_app is previous
    with TestClient(app, base_url=ORIGIN, headers={"Origin": ORIGIN}) as c:
        yield c
    assert app.state.session_service._closed


@pytest.mark.parametrize("origin", [None, "http://localhost:18777", ORIGIN + "/", ORIGIN[:-1]+"6"])
def test_wrong_origin(monkeypatch, origin):
    from knowledge.test.query.catalog_session_preview import create_preview

    with pytest.raises(ValueError):
        create_preview(monkeypatch, origin)


def test_private_page(client):
    c = client
    assert {r.path for r in c.app.routes} == {PAGE, "/query", "/stream/{task_id}", "/history/{sid}/focus"}
    page = c.get(PAGE)
    assert page.status_code == 200 and "双屏" in page.text
    assert "no-store" in page.headers["cache-control"]
    policy = page.headers["content-security-policy"]
    for directive in ("default-src 'none'", "connect-src 'self'", "frame-ancestors 'none'", "form-action 'none'"):
        assert directive in policy
    assert c.get(PAGE, headers={"Host": "other.invalid"}).status_code == 400
    assert c.post("/query", headers={"Origin": "http://127.0.0.1:18776"}, json={"query": "D1"}).status_code == 403
    assert not c.cookies and c.get("/history/demo").status_code == c.post("/import").status_code == 404


@pytest.mark.parametrize("hz", [60, 75])
@pytest.mark.parametrize("dock", list(HIGH))
def test_preview_citations(client, dock, hz):
    c = client
    question = chain(dock, f"1080p {hz}Hz").question
    accepted = send(c, question, stream=True).json()
    assert list(c.cookies) == ["catalog_preview_18777"]
    frames = consume(c, accepted["task_id"])
    row = frames[-1][1]
    code = HIGH[dock] if hz == 75 else "yes"
    assert row["outcome"] == code
    sources = {(s["item"], s["chunk_id"]) for s in row["citation_origins"]}
    actual = re.findall(r"([^\n]+?)〔(\w+) · 原片 (\d+)〕", row["answer"])
    docs = {(r["item_name"], r["chunk_id"]): r["content"].splitlines() for r in corpus()}
    assert len(docs) == 35
    assert len(actual) == {"conflict": 5, "unknown": 3}.get(code, 4)
    assert {(item, chunk) for _, item, chunk in actual} == sources
    for line, item, chunk in actual:
        assert line in docs[item, chunk] and f"{hz}Hz" in line
    target = focus(c, accepted["session_id"]).json()["target"]
    assert bool(target) == (code in ("yes", "no"))


def test_ask_complete_correct_forget(client):
    c = client
    sid = None
    for text, code, item in [
        ("H1 通过扩展坞同时连接 S1 和 S2，1080p 75Hz 可行吗？", "clarify", ""), ("D1", "no", "D1"), ("改为 60 Hz", "yes", "D1"),
        ("更正为 D2", "yes", "D2"), ("再查一下", "yes", "D2"), ("忘记设备", "forgotten", None),
        ("再查一下", "clarify", None),
    ]:
        version = focus(c, sid).headers["X-Device-Version"] if sid else None
        r = send(c, text, sid, stream=True, version=version)
        assert r.status_code == 200
        sid = r.json()["session_id"]
        result = consume(c, r.json()["task_id"])[-1][1]
        assert result["outcome"] == code
        f = focus(c, sid)
        assert (f.json()["target"] or {}).get("item") == item
        if item is not None:
            assert 0 < int(f.headers["X-Device-TTL-Ms"]) <= (1800000 if item else 300000)
