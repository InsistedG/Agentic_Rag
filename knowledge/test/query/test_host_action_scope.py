"""TEST-328 / SC-328 服务端权限限定到轮次、设备与工具，拒绝不能消耗工具预算。"""
import pytest

from knowledge.processor.query_process.agent.catalog import B1Catalog
from knowledge.processor.query_process.config import get_config
from knowledge.processor.query_process.retrieval.registry import Registry
from knowledge.services.agent_query_service import AgentQueryService
from knowledge.test.query.agent_samples import SamplePlanner
from knowledge.test.query.phase2_fixtures import Lab
from knowledge.test.query.test_agent_tools import action, run


A1 = (1, "A1", "embedding")


def _service(actions):
    return AgentQueryService(catalog=B1Catalog(interfaces=("A1", "B2")),
                             registry=Registry(get_config()), snapshot="test",
                             planner=SamplePlanner(), allowed_actions=actions)


@pytest.mark.parametrize("permissions", [frozenset(), frozenset({(2, "A1", "embedding")}),
                                         frozenset({(1, "B2", "embedding")}),
                                         frozenset({(1, "A1", "hyde")})])
def test_wrong_action_never_starts(isolated, monkeypatch, permissions):
    lab = Lab()
    lab.install(monkeypatch)
    events = []
    current = run(observer=events.append, budget=1, allowed_actions=permissions)
    with pytest.raises(ValueError, match="^unauthorized_action$"):
        current.perform(*action())
    assert current.remaining == 1 and not events and not lab.calls


@pytest.mark.parametrize("bad", [set(), [], {}, [A1], (A1,), True, frozenset({"embedding"}),
                                  frozenset({A1[:2]}), frozenset({(1, "A1", "web")}),
                                  frozenset({(1, "A1", "unsupported")}), frozenset({(1, "", "kg")}),
                                  frozenset({(1, "A1 ", "kg")}), frozenset({(1, 7, "kg")}),
                                  *(frozenset({(n, "A1", "kg")}) for n in (True, 1., -1, 0, 4))])
def test_only_immutable_permissions(isolated, bad):
    with pytest.raises(ValueError, match="invalid_action_scope"):
        _service(bad)
    with pytest.raises(ValueError, match="invalid_action_scope"):
        run(allowed_actions=bad)


def test_validate_catalog_even_without_manual_versions(isolated):
    with pytest.raises(ValueError, match="invalid_action_scope"):
        _service(frozenset({A1, (2, "Z9", "hyde")}))
    for scope in (None, frozenset(), frozenset({A1, (2, "B2", "hyde")})):
        _service(scope)


@pytest.mark.parametrize("tool,turn", [("embedding", 1), ("hyde", 2), ("kg", 3)])
def test_denial_does_not_reserve_task_or_leak(isolated, monkeypatch, tool, turn):
    lab = Lab()
    lab.install(monkeypatch)
    current = run(budget=1, allowed_actions=frozenset({(turn, "A1", tool)}))
    with pytest.raises(ValueError, match="unauthorized_action"):
        current.perform(*action(tool="kg" if tool == "embedding" else "embedding"), round_no=turn)
    assert not lab.calls
    assert current.perform(*action(tool=tool), round_no=turn).attempt.status == "ok"
    assert current.remaining == 0
    assert run().perform(*action(tool="embedding")).attempt.status == "ok"
