"""TEST-223 / SC-223 独立单轮应用的服务绑定、路由面与公开目录。"""
import json
from pathlib import Path
import re
from types import SimpleNamespace

import pytest

from knowledge.api import app as entry, query_router
from knowledge.processor.query_process.agent.catalog import B1Catalog
from knowledge.processor.query_process.config import get_config
from knowledge.processor.query_process.retrieval.registry import Registry
from knowledge.services.agent_query_service import AgentQueryService
from knowledge.test.query.agent_samples import SamplePlanner
from knowledge.test.query.test_query_delivery import browser, events, submit
from knowledge.test.query.test_query_runner_scope import Runner


@pytest.fixture
def resources(isolated):
    source = Path(entry.__file__).with_name("agent_workbench.html")
    catalog = B1Catalog(interfaces=("P_X", "MODEL-2"), layouts=(("H1", "D2", "S1", "S2"),))
    service = AgentQueryService(catalog=catalog, registry=Registry(get_config()), planner=SamplePlanner(),
                                snapshot="SYNTHETIC_PRIVATE")
    return service, catalog, source


def test_workbench_app_registration(resources):
    """TEST-223 / SC-223 服务端显式批准展示同一目录，不能隐式公开或换绑。"""
    service, catalog, _ = resources
    assert getattr(service, "catalog", None) is catalog
    with pytest.raises(AttributeError):
        service.catalog = B1Catalog(interfaces=("OTHER",))
    factory = getattr(entry, "create_agent_app", None)
    assert callable(factory), "缺少显式单轮应用工厂"
    with pytest.raises(TypeError):
        factory(service=service)
    with pytest.raises(TypeError):
        factory(public_catalog=catalog)
    with pytest.raises(TypeError):
        factory(service, catalog)
    assert factory(service=service, public_catalog=catalog) is not entry.app


@pytest.mark.parametrize("invalid", ["absent", "other", "copy", "dict", "runner", "mock",
                                      "disabled", "number", "string"])
def test_workbench_app_invalid(resources, invalid):
    service, catalog, _ = resources
    args = dict(service=service, public_catalog=catalog)
    args.update({
        "absent": dict(public_catalog=None),
        "other": dict(public_catalog=B1Catalog(interfaces=("OTHER",))),
        "copy": dict(public_catalog=B1Catalog(catalog.interfaces, catalog.layouts)),
        "dict": dict(public_catalog={"interfaces": ["P_X", "MODEL-2"]}),
        "runner": dict(service=None),
        "mock": dict(service=SimpleNamespace(catalog=catalog, stream=service.stream)),
        "disabled": dict(simulated=None),
        "number": dict(simulated=1),
        "string": dict(simulated="false"),
    }[invalid])
    with pytest.raises(ValueError):
        entry.create_agent_app(**args)


@pytest.mark.parametrize("template", ["<html></html>", "__WORKBENCH_DATA____WORKBENCH_DATA__"])
def test_workbench_app_bad_template(resources, monkeypatch, template):
    service, catalog, source = resources
    original = Path.read_text

    def read(path, *args, **kwargs):
        return template if path == source else original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", read)
    with pytest.raises(ValueError):
        entry.create_agent_app(service=service, public_catalog=catalog)


@pytest.mark.parametrize("options", [{}, {"simulated": False}, {"simulated": True}])
def test_workbench_app_public_page(resources, options):
    service, catalog, page = resources
    workbench = entry.create_agent_app(service=service, public_catalog=catalog, **options)
    with browser(workbench) as c:
        result = c.get("/front/chat.html", params={"simulated": "client", "catalog": "INJECTED"})
    assert result.status_code == 200 and result.headers["content-type"].startswith("text/html")
    assert "no-store" in result.headers["cache-control"]
    policy = result.headers["content-security-policy"]
    for directive in ("default-src 'none'", "connect-src 'self'", "frame-ancestors 'none'",
                      "base-uri 'none'", "form-action 'none'"):
        assert directive in policy
    assert "*" not in policy and "http" not in policy
    assert "set-cookie" not in result.headers and "access-control-allow-origin" not in result.headers
    body, = re.findall(r'<script id="catalog" type="application/json">(.*?)</script>', result.text, re.S)
    assert result.text == page.read_text(encoding="utf-8").replace("__WORKBENCH_DATA__", body)
    assert json.loads(body) == {"interfaces": ["P_X", "MODEL-2"], "layouts": [["H1", "D2", "S1", "S2"]],
                                "simulated": options.get("simulated", False)}


def test_workbench_app_routes(resources):
    service, catalog, _ = resources
    original = tuple(entry.app.routes)
    workbench = entry.create_agent_app(service=service, public_catalog=catalog)
    assert len(workbench.routes) == 3
    assert {(method, route.path) for route in workbench.routes for method in route.methods} == {
        ("GET", "/front/chat.html"), ("POST", "/query"), ("GET", "/stream/{task_id}")}
    with browser(workbench) as c:
        for path in ("/", "/docs", "/openapi.json", "/redoc", "/front/", "/front/import.html",
                     "/front/agent_workbench.html", "/agent_workbench.html", "/history/sid", "/status/q_1"):
            assert c.get(path).status_code == 404
        assert c.post("/upload").status_code == c.delete("/history/sid").status_code == 404
    assert tuple(entry.app.routes) == original
    with browser(entry.app) as main:
        assert main.get("/front/chat.html").status_code == 200
        assert main.get("/front/agent_workbench.html").status_code == 404
        assert main.get("/docs").status_code == 200
    old = query_router.create_query_app(query_runner=service)
    assert "/history/{session_id}" in {r.path for r in old.routes}


@pytest.mark.parametrize("stream", [False, True])
def test_workbench_app_query(controls, resources, monkeypatch, stream):
    service, catalog, _ = resources
    bound, legacy = Runner("独立工作台"), Runner("旧图")
    monkeypatch.setattr(service, "stream", bound.stream)
    monkeypatch.setattr(query_router, "query_app", legacy)
    first = entry.create_agent_app(service=service, public_catalog=catalog)
    second = entry.create_agent_app(service=service, public_catalog=catalog)
    with browser(first) as a, browser(second) as b, browser(entry.app) as main:
        denied = a.post("/query", json={"query": "问题"}, headers={"Origin": "https://other.invalid"})
        assert denied.status_code == 403 and not controls.docs
        invalid = a.post("/query", json={"query": {"text": "PRIVATE"}})
        assert invalid.status_code == 422 and invalid.json() == {"detail": "invalid_request"}
        response = a.post("/query", json={"query": "问题", "is_stream": stream, "query_runner": "legacy",
                                           "snapshot": "client", "public_catalog": {}, "simulated": True})
        assert response.status_code == 200 and "no-store" in response.headers["cache-control"]
        data = response.json()
        assert len(bound.calls) == 1 and not legacy.calls
        assert set(bound.calls[0]) == {"original_query", "task_id", "session_id", "is_stream"}
        assert bound.calls[0]["original_query"] == "问题"
        if stream:
            path = "/stream/" + data["task_id"]
            assert b.get(path).status_code == 401
            for other in (b, main):
                other.cookies.update(a.cookies)
                assert other.get(path).status_code == 404
            assert main.get("/status/" + data["task_id"]).status_code == 404
            result = a.get(path)
            assert result.status_code == 200 and "no-store" in result.headers["cache-control"]
            event, data = events(result)[-1]
            assert event == "final" and a.get(path).status_code == 404
        assert data["answer"] == bound.answer and data["status"] == "completed"
        assert submit(main, stream=False).json()["answer"] == legacy.answer
        assert len(legacy.calls) == len(bound.calls) == 1
