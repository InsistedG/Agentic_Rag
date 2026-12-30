"""TEST-292 / SC-292 只读演示使用原页，不接受文件或连接后端。"""
from importlib.util import find_spec
from pathlib import Path
from unittest.mock import Mock

from bs4 import BeautifulSoup
from fastapi.testclient import TestClient
import pytest


ORIGIN = "http://127.0.0.1:18768"
PATH = "/front/import.html"


def preview():
    assert find_spec("knowledge.test.query.import_status_preview"), "缺少隔离的导入页"
    from knowledge.test.query import import_status_preview
    return import_status_preview


@pytest.mark.parametrize("origin", ["http://localhost:18768", "http://0.0.0.0:18768", None,
                                    ORIGIN + "/", "http://127.0.0.1:18767"])
def test_import_preview_origin(isolated, monkeypatch, origin):
    with pytest.raises(ValueError, match="invalid_preview_origin"):
        preview().create_preview(monkeypatch, origin)


def test_import_preview_only_page(isolated, monkeypatch):
    """仅允许同一回环主机访问页面，禁止浏览器外发和 POST。"""
    with TestClient(preview().create_preview(monkeypatch, ORIGIN), base_url=ORIGIN) as client:
        page = client.get(PATH)
        assert page.status_code == 200 and not client.cookies
        assert "no-store" in page.headers["cache-control"]
        for rule in ("connect-src 'none'", "default-src 'none'", "form-action 'none'", "frame-ancestors 'none'"):
            assert rule in page.headers["content-security-policy"]
        assert client.get(PATH, headers={"Host": "foreign.invalid"}).status_code == 400
        for path in ("/", "/docs", "/openapi.json", "/status/1", "/upload", "/query", "/front/chat.html"):
            assert client.get(path).status_code == client.post(path).status_code == 404
        assert client.post(PATH).status_code == 405


def test_import_preview_preserves_script(isolated, monkeypatch):
    source = (Path(__file__).resolve().parents[2] / "front/import.html").read_text(encoding="utf8")
    with TestClient(preview().create_preview(monkeypatch, ORIGIN), base_url=ORIGIN) as client:
        html = client.get(PATH).text
    dom = BeautifulSoup(html, "html.parser")
    assert "合成" in dom.get_text() and "不上传" in dom.get_text()
    assert dom.select_one("#fileInput[disabled]") and dom.select_one("#dropZone[hidden]")
    assert not dom.select("script[src], form, [onclick]")
    assert [b["data-case"] for b in dom.select("button[data-case]")] == ["success", "failed", "offline"]
    assert not dom.select("#fileList .file-item")
    # 业务脚本逐字一致，合成传输不得替换页面的终态判断或进度计算。
    script, = BeautifulSoup(source, "html.parser").find_all("script")
    assert [s.string for s in dom.find_all("script")].count(script.string) == 1
    assert html.count("function poll(") == html.count("function uploadFile(") == 1
    assert html.count("100 * done / steps.length") == 1
    card = dom.find("template", id="fileTemplate").find(class_="file-item")
    assert card.find(class_="status-badge") and card.find(class_="log-list")


def test_import_preview_launcher(isolated, monkeypatch):
    from knowledge.test.query import agent_preview
    serve = Mock()
    monkeypatch.setattr(agent_preview, "serve", serve)
    preview().main()
    serve.assert_called_once_with(preview().create_preview, 18768, 86400)
