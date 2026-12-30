"""工作台的请求边界只适用于新工厂。"""
from unittest.mock import Mock

import pytest

from knowledge.api import app as entry, query_access, query_router
from knowledge.test.query.test_query_delivery import browser
from knowledge.test.query.test_query_runner_scope import Runner
from knowledge.test.query.test_workbench_app import resources


@pytest.mark.parametrize("payload", [
    {"query": text} for text in ("", " ", "\t\r\n", "　", "a" * 2001, "设" * 2001)
] + [
    {"query": "测试", "is_stream": mode} for mode in (0, 1, "yes", "false", None)
] + [
    {"query": "测试", "session_id": sid} for sid in ("", "A"*48, "z"*48, "a"*47, "0"*49, "f"*48+"\n")
])
def test_workbench_input_rejected(controls, resources, monkeypatch, payload):
    """TEST-227 / SC-227 拒绝前不得进入签发、会话或任务阶段。"""
    service, catalog, _ = resources
    app = entry.create_agent_app(service=service, public_catalog=catalog)
    subject = Mock(wraps=query_access.subject)
    register = Mock(wraps=query_router.register_query)
    monkeypatch.setattr(query_access, "subject", subject)
    monkeypatch.setattr(query_router, "register_query", register)
    monkeypatch.setattr(service, "stream", Runner("不可达").stream)
    with browser(app) as client:
        res = client.post("/query", json=payload)
        assert res.status_code == 422 and res.json() == {"detail": "invalid_request"}
        assert "set-cookie" not in res.headers and not controls.docs
        subject.assert_not_called()
        register.assert_not_called()


@pytest.mark.parametrize("question", ["问", "设"*2000, "🔍"*2000, " 前后空格 "])
def test_workbench_input_boundary(controls, resources, monkeypatch, question):
    """TEST-227 / SC-227 合法输入逐字到达服务，旧应用宽松的布尔兼容继续有效。"""
    service, catalog, _ = resources
    runner = Runner("正常")
    monkeypatch.setattr(service, "stream", runner.stream)
    with browser(entry.create_agent_app(service=service, public_catalog=catalog)) as client:
        assert client.post("/query", json={"query": question}).status_code == 200
        assert runner.calls[-1]["original_query"] == question
    with browser(query_router.create_query_app(query_runner=runner)) as client:
        assert client.post("/query", json={"query": " ", "is_stream": "false"}).status_code == 200
        assert not runner.calls[-1]["is_stream"]
