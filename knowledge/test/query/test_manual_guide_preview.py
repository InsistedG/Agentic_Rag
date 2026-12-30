"""SC-380 / TEST-380 仅在本机预检成功后使用模拟检索。"""
from unittest.mock import Mock

from fastapi.testclient import TestClient
import pytest

from knowledge.test.query import bge_live_preview as live
from knowledge.test.query.test_manual_conditions import PATH, PLAIN
from knowledge.test.query.bge_markdown_delivery import submit


ORIGIN = "http://127.0.0.1:18774"


def test_guide_is_separate(isolated):
    assert getattr(live, "GUIDE_ORIGIN", None) == ORIGIN


def test_full_precheck_and_queries(isolated, monkeypatch):
    from knowledge.test.query import manual_guide_preview as demo

    app = demo.create(monkeypatch, ORIGIN)
    assert app.state.query_cookie == "manual_guide_18774"
    with TestClient(app, base_url=ORIGIN, headers={"Origin": ORIGIN}) as http:
        for path in ("/front/chat.html", "/front/guide.html"):
            page = http.get(path)
            assert page.status_code == 200
            assert "模拟检索" in page.text and "模拟向量、检索和重排" in page.text
            assert "BGE" not in page.text and "Milvus" not in page.text
        assert http.post("/query/resolve", content="D1", headers=PLAIN).status_code == 404
        text = "H1 经扩展坞同时接 S1 和 S2，1080p 能用吗？"
        assert http.post(PATH, content=text, headers=PLAIN).json() == {
            "dock": None, "resolution": "1080", "rate": None}
        for path in (PATH, "/query"):
            assert http.post(path, content=text, headers={**PLAIN, "Origin": live.MANUAL_ORIGIN}).status_code == 403
        assert not http.cookies
        for name, stream in (("D5", True), ("D3", False), ("D1-60", True)):
            submit(http, name, stream)
        assert list(http.cookies.keys()) == ["manual_guide_18774"]


@pytest.mark.parametrize("wrong", [live.MANUAL_ORIGIN, live.QWEN_ORIGIN, ORIGIN + "/", None])
def test_wrong_host(isolated, monkeypatch, wrong):
    from knowledge.test.query import manual_guide_preview as demo

    with pytest.raises(ValueError):
        demo.create(monkeypatch, wrong)


@pytest.mark.parametrize("status,size", [(False, 78), (1, 78), (True, 77), (True, 79)])
def test_precheck_blocks(monkeypatch, isolated, status, size):
    from knowledge.test.query import manual_guide_preview as demo
    from knowledge.test.query import bge_milvus_probe

    def check(index, model, **options):
        assert options == {"markdown_delivery": True}
        index.search_log.extend(["x"] * size)
        return {"ok": status}

    monkeypatch.setattr(bge_milvus_probe, "verify", check)
    monkeypatch.setattr(live, "_markdown_host", Mock(side_effect=AssertionError("预检失败仍开放宿主")))
    with pytest.raises(RuntimeError, match="guide_not_eligible"):
        demo.create(monkeypatch, ORIGIN)
