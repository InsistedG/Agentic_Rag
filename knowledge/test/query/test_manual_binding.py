"""TEST-241 / SC-241 版本只能由服务端指定，进入运行后不可被外部输入改变。"""
import pytest

from knowledge.processor.query_process.agent.service import DecisionService
from knowledge.test.query.test_agent_query_service import _build, lab, state
from knowledge.test.query.test_agent_tools import run


@pytest.mark.parametrize("bad", [
    False, [], [("A1", "v1")], (), "v1", 0, {"A1": None}, {"A1": False}, {"A1": 1},
    {"A1": []}, {1: "v1"}, {"A1": ""}, {"A1": " "}, {"A1": "v 1"}, {"A1": "v\n"},
    {"A1": "v/1"}, {"A1": "１"}, {"A1": "X" * 129}, {"A1": "v1", "B2": "bad?"},
])
def test_manual_binding_invalid(lab, bad):
    for create in (_build, run):
        with pytest.raises(ValueError, match="^invalid_manual_versions$"):
            create(manual_versions=bad)
    assert not lab.calls


@pytest.mark.parametrize("name", ["", "A2", "a1", "D3", " D2", "S1 ", "X１", "A1和B2"])
def test_manual_binding_outside_catalog(lab, name):
    with pytest.raises(ValueError, match="^invalid_manual_versions$"):
        _build(manual_versions={name: "PRIVATE"})
    assert not lab.calls


@pytest.mark.parametrize("versions", [None, {}, {"A1": "v1"}, {"B2": "9" * 128},
                                      {"D2": "B:1-2_3.4", "H1": "X", "S1": "v1", "S2": "v2"}])
def test_manual_binding_frozen(lab, state, monkeypatch, versions):
    settings = dict(versions or {})
    original = DecisionService.respond
    runs = []

    def inspect(self, intent):
        runs.append(self.run)
        assert self.run.manual_versions == settings
        with pytest.raises(TypeError):
            self.run.manual_versions["A1"] = "override"
        with pytest.raises(AttributeError):
            self.run.manual_versions = {}
        return original(self, intent)

    monkeypatch.setattr(DecisionService, "respond", inspect)
    service = _build(manual_versions=versions)
    if versions is not None:
        versions.clear()
        versions["A1"] = "injected"
    event, = service.stream(state)
    assert "injected" not in str(event)
    assert "manual_versions" not in runs[0].request.model_dump()
    assert not hasattr(service.catalog, "manual_versions")


def test_manual_binding_run_copy(lab):
    options = {"A1": "v1"}
    current = run(manual_versions=options)
    options["A1"] = "v2"
    assert current.manual_versions == {"A1": "v1"}
    assert run().manual_versions == {}
    assert run(manual_versions=options).manual_versions == {"A1": "v2"}


@pytest.mark.parametrize("key", ["version", "manual_versions", "versions"])
def test_manual_binding_private(lab, state, key):
    with pytest.raises(ValueError, match="invalid_query_state"):
        next(_build(manual_versions={"A1": "edition-1"}).stream(state | {key: {"A1": "edition-2"}}))
    assert not lab.calls


@pytest.mark.parametrize("snapshot", ["", " ", None, "v/1", "a"*129, False])
def test_manual_binding_needs_snapshot(lab, snapshot):
    """TEST-241 / SC-241 手册版本绑定不能进入未指定快照的影子排序。"""
    from knowledge.processor.query_process.agent.tools import ToolRun
    from knowledge.processor.query_process.config import get_config
    from knowledge.processor.query_process.retrieval.registry import Registry

    with pytest.raises(ValueError, match="^invalid_manual_snapshot$"):
        ToolRun(Registry(get_config()), isolated=True, snapshot=snapshot, manual_versions={"A1": "v1"})
    assert not lab.calls
