"""保留完整分母，真实评审缺失时绝不开放上线。"""
import pytest

from knowledge.evaluation.agent_benchmark import B1, expected_actions, expected_sources, expected_usage
from knowledge.evaluation.quality_gates import assess_pairs


def cases():
    rows = []
    for limit in range(3):
        for name, expected in expected_actions().items():
            action = "unknown" if (name, limit) == ("D04", 0) else expected
            eligible = action in {"yes", "no", "facts"}
            rows.append(dict(case=name, limit=limit, action=action, expected=expected, verified=True,
                             group="B1" if name in B1 else "control", matched=action == expected,
                             **expected_usage(name, limit),
                             missing="service_failure" if name == "E01" else None,
                             elapsed_ms=.1, eligible=eligible,
                             sources=expected_sources(name, limit),
                             cost=None, tokens=None))
    return rows


def test_quality_gate_baseline():
    """TEST-129 / SC-129 12 项动作含 1 个技术失败，最终只 11 次正常终态。"""
    result = assess_pairs(reversed(cases()))
    assert result["passed"] is True and result["release"] is False
    assert result["submitted"] == result["expected"] == 36
    assert result["actions"] == [11, 12, 12] and result["b1_actions"] == [7, 8, 8]
    assert result["service_failures"] == [1, 1, 1]
    assert result["violations"] == []
    assert result["holdout"] is None and result["faithfulness"] is None


@pytest.mark.parametrize("problem", ["empty", "missing", "duplicate", "foreign", "not_dict", "none"])
def test_quality_gate_matrix(problem):
    """TEST-129 / SC-129 每题每档恰好一次，缺行、重复和滥用私有标签均失败。"""
    rows = cases()
    if problem == "empty":
        rows.clear()
    elif problem == "missing":
        rows.pop()
    elif problem == "duplicate":
        rows[0] = rows[1]
    elif problem == "foreign":
        rows[0]["case"] = "PRIVATE"
    elif problem == "not_dict":
        rows[0] = 0
    else:
        rows = None
    result = assess_pairs(rows)
    assert result["passed"] is result["release"] is False and result["violations"]
    assert "PRIVATE" not in str(result) and result["expected"] == 36


@pytest.mark.parametrize("field,value", [
    ("limit", True), ("limit", 2.0), ("limit", -1), ("case", ["x"]), ("group", "control"),
    ("action", "yes"), ("expected", "yes"), ("matched", 1), ("verified", 1), ("verified", False),
    ("eligible", 1), ("sources", []), ("sources", ["x", "x"]), ("sources", [123]),
    ("tools", 13), ("tools", True), ("tools", 2), ("tools", -1), ("embedding", False),
    ("hyde", 3), ("calls", 17), ("calls", -1), ("rounds", 3), ("rounds", True),
    ("elapsed_ms", float("nan")), ("elapsed_ms", float("inf")), ("elapsed_ms", -1),
    ("elapsed_ms", True), ("elapsed_ms", 10**400), ("stop", "plan_rejected"),
    ("budget_units", 65537), ("rerank", 0), ("encode", 0), ("hyde_model", False),
    ("sources", ["counterfeit"]), ("question", "PRIVATE"), ("missing", "execution_error"), ("tokens", 0), ("cost", 0),
])
def test_quality_gate_integrity(field, value):
    """TEST-129 / SC-129 不以自报匹配替代独立标签、分组、来源和预算核对。"""
    rows = cases()
    next(r for r in rows if r["limit"] == 2 and r["case"] == "D01")[field] = value
    result = assess_pairs(rows)
    assert result["passed"] is False and result["violations"] and result["release"] is False


@pytest.mark.parametrize("name,action", [("D01", "yes"), ("D02", "no"), ("D03", "yes"),
                                         ("V01", "no"), ("E01", "facts"), ("D04", "yes")])
def test_quality_gate_wrong(name, action):
    """TEST-129 / SC-129 修改标签以伪装成功、技术故障发布正文或缺证据硬答均拒绝。"""
    rows = cases()
    rows_by_name = [r for r in rows if r["case"] == name]
    rows_by_name[0].update(expected=action, action=action, matched=True, eligible=True, missing=None)
    assert not assess_pairs(rows)["passed"]


@pytest.mark.parametrize("field", ["stop", "group", "missing", "budget_units", "eligible", "tokens",
                                   "cost", "calls", "sources", "matched", "elapsed_ms", "verified"])
def test_quality_gate_missing(field):
    """TEST-129 / SC-129 缺失的必填列和显式空值需要区分。"""
    rows = cases()
    del rows[0][field]
    assert assess_pairs(rows)["passed"] is False


def test_quality_gate_failure_accounting():
    """TEST-129 / SC-129 完整保留失败数及未核验数，非法报告字段不回显。"""
    rows = cases()
    for row in rows:
        if row["limit"] == 1:
            row.update(verified=False, action="error", missing="execution_error", sources=["PRIVATE"])
    result = assess_pairs(rows)
    assert result["passed"] is False and result["submitted"] == 36
    assert result["actions"] == [11, 0, 12] and result["unverified"] == [0, 12, 0]
    assert "PRIVATE" not in str(result)


def test_quality_combined_replay(isolated, monkeypatch):
    """TEST-130 / SC-130 将完整回放交给独立判据，不接受手工填报业务分。"""
    from knowledge.test.query.test_agent_benchmark import replay
    from knowledge.evaluation.agent_benchmark import freeze

    info = freeze()
    assert info["routes"] == 32 and info["turns"] == 45 and info["unique"] == 54
    rows = replay(monkeypatch)
    result = assess_pairs(rows)
    assert result["passed"] and not result["release"]
    assert result["b1_actions"] == [7, 8, 8] and result["service_failures"] == [1] * 3
    assert result["unverified"] == [0, 0, 0]
    assert result["faithfulness"] is result["holdout"] is None
    rows[0]["stop"] = "plan_rejected"
    assert assess_pairs(rows)["passed"] is False


@pytest.mark.parametrize("problem", ["empty", "missing", "repeated", "skipped", "exit", "setup",
                                     "teardown", "failed", "foreign", "xfail", "none"])
def test_quality_combined_checks(problem):
    """TEST-130 / SC-130 同次 pytest 收集七组检查，少一条或任一环节失败均不能放行。"""
    from types import SimpleNamespace
    from knowledge.test.query.agent_acceptance import Session

    session = Session()
    names = [
        "query_baseline.py::test_paths", "retrieval_equivalence.py::test_paired_replay",
        *(f"agent_routes.py::test_route_hybrid_matrix[R{i}]" for i in range(1, 33)),
        "quality_gates.py::test_quality_combined_replay",
        "memory_baseline.py::test_memory_pairs", "memory_baseline.py::test_memory_pairs_user",
        "recovery_api.py::test_recovery_stream_cancel", "recovery_api.py::test_recovery_stream_scope",
        "recovery_api.py::test_recovery_stream_reconnect[d1-不可行]",
        "agent_load.py::test_agent_load_matrix", "agent_load.py::test_agent_load_burst",
        "agent_telemetry.py::test_telemetry_flow_parallel",
    ]
    if problem == "empty":
        names.clear()
    if problem == "missing":
        names.pop(2)
    if problem == "repeated":
        names[2] = names[3]
    if problem == "foreign":
        names[2] = "other.py::test_route_hybrid_matrix[R1]"
    for i, name in enumerate(names):
        for phase in ("setup", "call", "teardown"):
            report = SimpleNamespace(nodeid="knowledge/test/query/test_" + name,
                                     when=phase, outcome="passed")
            if i == 2:
                if problem == phase:
                    continue
                if phase == "call" and problem in ("skipped", "failed"):
                    report.outcome = problem
                if problem == "xfail" and phase == "call":
                    report.wasxfail = "PRIVATE"
            session.pytest_runtest_logreport(report)
    result = session.summary(int(problem == "exit"))
    assert result["passed"] is (problem == "none")
    assert result["release"] is False and result["holdout"] is result["semantic"] is None
    assert "PRIVATE" not in str(result)
    if problem == "none":
        assert result["groups"] == {"baseline": 2, "routes": 32, "business": 1, "memory": 2,
                                    "recovery": 3, "system": 2, "telemetry": 1}
