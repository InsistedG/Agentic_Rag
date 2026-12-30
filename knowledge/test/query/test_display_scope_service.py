"""TEST-351 / SC-351 模式筛选仅由服务端装配。"""
import pytest

from knowledge.processor.query_process.agent.graph import AgentGraph
from knowledge.test.query.decision_samples import chain
from knowledge.test.query.test_agent_query_host import boundaries
from knowledge.test.query.test_agent_query_service import _build
from knowledge.test.query.test_query_delivery import browser, events


@pytest.mark.parametrize("enabled", [None, False, True])
@pytest.mark.parametrize("stream", [False, True])
def test_server_flag_cannot_be_overridden(monkeypatch, boundaries, enabled, stream):
    from knowledge.api.query_router import create_query_app

    actual = []
    rank = AgentGraph.rank

    def observed(self, *args, **kwargs):
        actual.append(self._filter_display_modes)
        return rank(self, *args, **kwargs)

    monkeypatch.setattr(AgentGraph, "rank", observed)
    options = {} if enabled is None else {"filter_display_modes": enabled}
    with browser(create_query_app(query_runner=_build(**options))) as client:
        post = client.post("/query", json={"query": chain("D2").question, "is_stream": stream,
                                           "filter_display_modes": not enabled})
        assert post.status_code == 200
        row = post.json()
        if stream:
            row = events(client.get("/stream/" + row["task_id"]))[-1][1]
        assert row["outcome"] == "yes" and "75Hz" in row["answer"]
        assert actual == [enabled is True]


@pytest.mark.parametrize("bad", [1, 0, None, "", "true", [], {}])
def test_invalid_server_config(boundaries, bad):
    with pytest.raises(ValueError, match="invalid_agent_resources"):
        _build(filter_display_modes=bad)
