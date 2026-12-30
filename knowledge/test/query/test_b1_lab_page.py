"""SPEC-139 · 在实际返回的目录页面中回放候选服务的 SSE 和设备快照。"""
from pathlib import Path

import pytest

from knowledge.test.query import test_catalog_session_page as page
from knowledge.test.query.test_b1_lab_preview import ORIGIN, PAGE, client


@pytest.mark.parametrize("bad", ["http://localhost:18780", ORIGIN + "/", ORIGIN[:-1] + "1", None])
def test_origin(monkeypatch, bad):
    from knowledge.test.query.b1_lab_preview import create_preview

    with pytest.raises(ValueError, match="invalid_b1_lab_origin"):
        create_preview(monkeypatch, bad)


def test_served_document(client):
    """TEST-448 / SC-448 · 沿用隔离头部，无入口共享或其他业务路由。"""
    response = client.get(PAGE)
    assert response.status_code == 200 and "no-store" in response.headers["cache-control"]
    assert {r.path for r in client.app.routes} == {PAGE, "/query", "/stream/{task_id}", "/history/{sid}/focus"}
    for directive in ("default-src 'none'", "connect-src 'self'", "frame-ancestors 'none'", "form-action 'none'"):
        assert directive in response.headers["content-security-policy"]
    assert client.get(PAGE, headers={"Host": "other.invalid"}).status_code == 400
    assert client.post("/query", headers={"Origin": "http://127.0.0.1:18777"}, json={"query": "D1"}).status_code == 403
    assert client.get("/history/demo").status_code == client.post("/import").status_code == 404
    for text in ("模拟", "D6", "D7", "D8", "超时", "空结果", "手册", "设备", "aria-live", "viewport", ":focus-visible"):
        assert text in response.text
    for text in ("7 种型号", "35 个手册片段", "innerHTML", "localStorage", "window.open"):
        assert text not in response.text
    assert not client.cookies


@pytest.mark.parametrize("multiple", [True, False])
def test_anchor_guard(multiple):
    from knowledge.test.query.b1_lab_page import render

    source = Path(__file__).with_name("catalog_session_lab.html").read_text("utf8")
    anchor = "const docks=['D1','D2','D3','D5']"
    assert source.count(anchor) == 1
    with pytest.raises(ValueError, match="invalid_b1_lab_template"):
        render(source.replace(anchor, anchor * 2 if multiple else ""))


def test_sequence(client, monkeypatch):
    """TEST-448 / SC-448 · 构造与手写草稿、额外渠道、两次补查、引用、追问和过期。"""
    response = client.get(PAGE)
    assert response.status_code == 200
    monkeypatch.setattr(page, "html", lambda: response.text)
    questions = [f"H1 通过 {dock} 同时连接 S1 和 S2，1080p 75Hz 可行吗？"
                 for dock in ("D1", "D6", "D7", "D8", "D2")]
    data = page.series(client, questions)
    result = page.simulate(page.START + """
const rows=[];
for (const [i,d] of ['D1','D6','D7','D8','D2'].entries()) {
  hit("docks",d);const draft=dump().draft;
  await send(i);rows.push({draft,view:dump(),trace:text("trace")});
}
type("尚未提交的内容");hit("docks","D7");const kept=dump();
now+=1800001;for(const t of timer.slice())if(!t.off)t.fn();
return {rows,kept,expired:dump(),posts};
""", **data)
    assert len(result["posts"]) == 5
    for i, (entry, question, final) in enumerate(zip(result["rows"], questions, data["final"], strict=True)):
        assert entry["draft"] == question
        view = entry["view"]
        assert ("不可行", "依据不足", "可行", "可行", "可行")[i] in view["result"]
        assert ("D1", "未记录", "未记录", "D8", "D2")[i] in view["focus"]
        assert entry["trace"] == " → ".join(final["done_list"])
        for ref in final["citation_origins"]:
            assert ref["chunk_id"] in view["result"]
        assert "HyDE" in view["result"]
    assert "图谱" in result["rows"][-1]["view"]["result"]
    assert result["kept"]["draft"] == result["expired"]["draft"] == "尚未提交的内容"
    assert not result["expired"]["result"] and "未记录" in result["expired"]["focus"]
