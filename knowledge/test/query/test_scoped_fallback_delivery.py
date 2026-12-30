"""SC-383 / TEST-383 两种传输具有一致的权限边界和补查来源。"""
from unittest.mock import Mock

import pytest

from knowledge.api.app import create_agent_app
from knowledge.processor.query_process.agent.catalog import B1Catalog
from knowledge.processor.query_process.agent.tools import ToolRun
from knowledge.processor.query_process.config import get_config
from knowledge.processor.query_process.retrieval.registry import Registry
from knowledge.services.agent_query_service import AgentQueryService
from knowledge.test.query.agent_samples import SamplePlanner
from knowledge.test.query.decision_samples import DecisionLab, chain
from knowledge.test.query.test_query_delivery import browser, events
from knowledge.test.query.test_scoped_fallback import first
from knowledge.test.query.test_workbench_origins import FIELD, PREFER


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("dock", ["D3", "D4"])
@pytest.mark.parametrize("tool", ["kg", "hyde", None])
def test_scoped_delivery(isolated, monkeypatch, stream, dock, tool):
    lab = DecisionLab()
    lab.install(monkeypatch)
    intent = chain(dock)
    catalog = B1Catalog(layouts=(intent.items,))
    scope = first(intent) | ({(2, dock, tool)} if tool else set())
    service = AgentQueryService(catalog=catalog, registry=Registry(get_config()), planner=SamplePlanner(),
                                snapshot="scoped-actions", allowed_actions=scope)
    app = create_agent_app(service=service, public_catalog=catalog, simulated=True, show_origins=True)
    perform = ToolRun.perform
    started = Mock()

    def observe(owner, step, goal, turn):
        started(turn, goal.item, step.tool)
        return perform(owner, step, goal, turn)

    monkeypatch.setattr(ToolRun, "perform", observe)
    with browser(app) as client:
        response = client.post("/query", headers={"Prefer": PREFER}, json={
            "query": intent.question, "is_stream": stream, "allowed_actions": [[2, dock, "hyde"], [2, dock, "kg"]],
            "tool": "hyde", "permits": True,
        })
        assert response.status_code == 200
        row = response.json()
        if stream:
            assert FIELD not in row and "原片" not in str(row)
            frames = events(client.get("/stream/" + row["task_id"]))
            assert frames[-1][0] == "final" and sum(k == "final" for k, _ in frames) == 1
            assert "原片" not in str(frames[:-1]) and FIELD not in str(frames[:-1])
            row = frames[-1][1]
    calls = [c.args for c in started.call_args_list]
    assert set(calls[:4]) == first(intent)
    assert calls[4:] == ([(2, dock, tool)] if tool else [])
    assert lab.calls["hyde"] == int(tool == "hyde") and lab.calls["kg_load"] == int(tool == "kg")
    assert "unauthorized_action" not in str(row)
    if not tool:
        assert row["outcome"] == row["status"] == "failed"
        assert not row["answer"] and FIELD not in row and "原片" not in str(row)
        assert "答案已核验" not in row["done_list"]
        return
    assert row["status"] == "completed" and row["outcome"] == ("unknown" if dock == "D3" else "no")
    assert row["done_list"].count("定向补查 1") == 1 and "答案已核验" in row["done_list"]
    assert len(row[FIELD]) == row["answer"].count(" · 原片 ") == (3 if dock == "D3" else 4)
    extra = [o for o in row[FIELD] if o["item"] == dock]
    if dock == "D3":
        assert not extra and "未找到适用依据" in row["answer"]
    else:
        assert len(extra) == 1 and extra[0]["hits"] == [{"channel": tool, "round": 2}]
        assert f"不支持 HDMI 与 VGA 同时输出。〔D4 · 原片 {extra[0]['chunk_id']}〕" in row["answer"]
