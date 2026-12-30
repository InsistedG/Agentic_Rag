"""TEST-244 / SC-244 用独立固定清单核对验收入口，不能从被测判据生成预期值。"""
from types import SimpleNamespace

import pytest

from knowledge.test.query.agent_acceptance import Session


PREFIX = "knowledge/test/query/test_"
RECOVERY = PREFIX + "recovery_api.py::test_recovery_stream_reconnect"
D1 = RECOVERY + "[d1-不可行]"
ESCAPED = RECOVERY + r"[d1-\u4e0d\u53ef\u884c]"
EXPECTED = (
    PREFIX + "query_baseline.py::test_paths",
    PREFIX + "retrieval_equivalence.py::test_paired_replay",
    *(PREFIX + f"agent_routes.py::test_route_hybrid_matrix[R{i}]" for i in range(1, 33)),
    PREFIX + "quality_gates.py::test_quality_combined_replay",
    PREFIX + "memory_baseline.py::test_memory_pairs",
    PREFIX + "memory_baseline.py::test_memory_pairs_user",
    PREFIX + "recovery_api.py::test_recovery_stream_cancel",
    PREFIX + "recovery_api.py::test_recovery_stream_scope",
    PREFIX + "agent_load.py::test_agent_load_matrix",
    PREFIX + "agent_load.py::test_agent_load_burst",
    PREFIX + "agent_telemetry.py::test_telemetry_flow_parallel",
    D1,
)


def report(session, names):
    for name in names:
        for phase in ("setup", "call", "teardown"):
            session.pytest_runtest_logreport(SimpleNamespace(nodeid=name, when=phase, outcome="passed"))


@pytest.mark.parametrize("suffix", [
    "[d1-PRIVATE]", "[d1-条件下可行]", "[d1-不可行]suffix", "[d1-不可行", "[d1-]",
    "[d1]", "[d1-不可行-2]", r"[d1-\u4e0d\u53ef\u884c-PRIVATE]", "[d1-不可行]\n",
])
def test_collection_identity_wrong_expectation(suffix):
    session = Session()
    report(session, (*EXPECTED[:-1], RECOVERY + suffix))
    result = session.summary(0)
    assert not result["passed"] and result["groups"]["recovery"] == 2
    assert not result["release"] and "PRIVATE" not in str(result)


@pytest.mark.parametrize("directory", ["", "other/", "./", "knowledge/test/query/", PREFIX + "other/"])
def test_collection_identity_wrong_path(directory):
    session = Session()
    report(session, (directory + n.removeprefix(PREFIX) for n in EXPECTED))
    result = session.summary(0)
    assert not result["passed"] and not any(result["groups"].values())


@pytest.mark.parametrize("actual", [D1, ESCAPED])
def test_collection_identity_accepted(actual):
    session = Session()
    assert len(EXPECTED) == 43
    report(session, (*EXPECTED[:-1], actual))
    result = session.summary(0)
    assert result["passed"] and sum(result["groups"].values()) == 43
    assert result["release"] is False and result["holdout"] is result["semantic"] is None


def test_collection_identity_alias_duplicate():
    session = Session()
    report(session, (*EXPECTED, ESCAPED))
    assert not session.summary(0)["passed"]
