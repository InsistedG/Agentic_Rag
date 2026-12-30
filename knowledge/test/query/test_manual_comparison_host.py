"""TEST-307 / SC-307 固定五页、无业务写入的回环对照宿主。"""
from importlib.util import find_spec
import sys
from types import SimpleNamespace
from unittest.mock import Mock

from fastapi.testclient import TestClient
import pytest


_ORIGIN = "http://127.0.0.1:18769"
_PATH = "/front/compare.html"
_CASES = ("D2", "D1", "D3", "D5", "compare")


def _preview():
    assert find_spec("knowledge.test.query.manual_comparison_preview"), "缺少独立对照宿主"
    from knowledge.test.query import manual_comparison_preview
    return manual_comparison_preview


@pytest.fixture
def components(isolated, monkeypatch):
    """只替代数据读取和排版，记录启动后有无重复读取、渲染或回显。"""
    reports = {"synthetic": 1}
    load = Mock(return_value=reports)
    render = Mock(side_effect=lambda source, case: f"<html>冻结对照 {case}</html>")
    monkeypatch.setitem(sys.modules, "knowledge.test.query.manual_comparison_data", SimpleNamespace(load_reports=load))
    monkeypatch.setitem(sys.modules, "knowledge.test.query.manual_comparison_page", SimpleNamespace(render=render))
    return load, render


@pytest.fixture
def client(components, monkeypatch):
    load, render = components
    app = _preview().create_preview(monkeypatch, _ORIGIN)
    load.assert_called_once_with()
    assert [r.args for r in render.call_args_list] == [(load.return_value, case) for case in _CASES]
    with TestClient(app, base_url=_ORIGIN, follow_redirects=False) as test:
        yield test
        assert not test.cookies
    assert load.call_count == 1 and render.call_count == 5


def _check(response, status):
    assert response.status_code == status
    assert "set-cookie" not in response.headers and "access-control-allow-origin" not in response.headers
    assert "no-store" in response.headers["cache-control"]
    assert response.headers["referrer-policy"] == "no-referrer"
    assert response.headers["x-content-type-options"] == "nosniff"
    policy = {rule.strip() for rule in response.headers["content-security-policy"].split(";")}
    for resource in ("default-src", "connect-src", "script-src", "frame-ancestors", "base-uri", "form-action"):
        assert resource + " 'none'" in policy
    assert "style-src 'unsafe-inline'" in policy
    assert "SYNTH_PRIVATE" not in response.text
    if status != 200:
        assert "冻结对照" not in response.text and "location" not in response.headers


def test_manual_comparison_host(client):
    for query in ["", *(f"?case={case}" for case in _CASES), ""]:
        response = client.get(_PATH + query)
        _check(response, 200)
        assert response.headers["content-type"] == "text/html; charset=utf-8"
        assert response.text == f"<html>冻结对照 {query[6:] or 'D2'}</html>"
    _check(client.get(_PATH, headers={"Sec-Fetch-Site": "none"}), 200)
    _check(client.get(_PATH, headers={"Sec-Fetch-Site": "same-origin", "Origin": _ORIGIN,
                                      "Referer": _ORIGIN + _PATH + "?case=D1"}), 200)


@pytest.mark.parametrize("origin", [None, 18769, _ORIGIN + "/", "https://127.0.0.1:18769",
                                    "http://127.0.0.1:18768", "http://localhost:18769", "http://0.0.0.0:18769"])
def test_manual_comparison_bad_binding(components, monkeypatch, origin):
    with pytest.raises(ValueError, match="invalid_preview_origin"):
        _preview().create_preview(monkeypatch, origin)
    assert not any(m.called for m in components)


@pytest.mark.parametrize("stage", ["load", "render", "empty"])
def test_manual_comparison_partial_start(components, monkeypatch, stage):
    load, render = components
    if stage == "load":
        load.side_effect = ValueError("invalid_snapshot")
    else:
        render.side_effect = ["<html>ok</html>"] * 4 + [ValueError("bad_page") if stage == "render" else ""]
    with pytest.raises(ValueError):
        _preview().create_preview(monkeypatch, _ORIGIN)
    assert render.call_count == (0 if stage == "load" else 5)


@pytest.mark.parametrize("query", [
    "case", "case=", "case=D4", "case=d1", "Case=D1", "case=A1", "case=COMPARE",
    "case=D1&case=D2", "case=D2&case=D2", "case=D3&", "case=D1&extra=SYNTH_PRIVATE",
    "case=D2+", "case=D%32", "case=%00", "case=D2%0a", "case=../SYNTH_PRIVATE",
    "file=SYNTH_PRIVATE", "case=%FF", "case=D5;case=D1",
])
def test_manual_comparison_unknown_query(client, query):
    _check(client.get(_PATH + "?" + query), 400)


@pytest.mark.parametrize("headers", [
    [("Host", "foreign.invalid")], [("Host", "localhost:18769")], [("Host", "127.0.0.1")],
    [("Host", "127.0.0.1:18768")], [("Host", "127.0.0.1:18769"), ("Host", "127.0.0.1:18769")],
])
def test_manual_comparison_host_header(client, headers):
    _check(client.get(_PATH, headers=headers), 400)


@pytest.mark.parametrize("headers", [
    [("Origin", "null")], [("Origin", "http://127.0.0.1:18768")], [("Origin", _ORIGIN + "/")],
    [("Origin", _ORIGIN), ("Origin", "https://foreign.invalid")],
    [("Referer", "https://foreign.invalid/SYNTH_PRIVATE")], [("Referer", _ORIGIN + ".invalid/")],
    [("Referer", _ORIGIN + "/"), ("Referer", "https://foreign.invalid")],
    [("Sec-Fetch-Site", "cross-site")], [("Sec-Fetch-Site", "same-site")],
])
def test_manual_comparison_foreign(client, headers):
    _check(client.get(_PATH, headers=headers), 403)


def test_manual_comparison_fixed_route(client):
    for path in ("/", "/openapi.json", "/docs", "/redoc", "/status/1", "/front/chat.html",
                 "/upload", "/import", "/query", "/history", "/stream/q_1", _PATH + "/",
                 "/front/%63ompare.html", "/front/SYNTH_PRIVATE"):
        _check(client.get(path), 404)
    for method in ("HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "TRACE"):
        _check(client.request(method, _PATH), 405)
    _check(client.request("GET", _PATH, content="SYNTH_PRIVATE"), 400)
    _check(client.get(_PATH), 200)


def test_manual_comparison_launcher(isolated, monkeypatch):
    from knowledge.test.query import agent_preview

    serve = Mock()
    monkeypatch.setattr(agent_preview, "serve", serve)
    _preview().main()
    serve.assert_called_once_with(_preview().create_preview, 18769, 86400)
