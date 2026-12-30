"""TEST-245 / SC-245 从离线入口发起，模拟 pytest 不同收集、筛除与报告情况。"""
import json
from types import SimpleNamespace

import pytest

from knowledge.test.query import agent_acceptance
from knowledge.test.query.test_collection_identity import EXPECTED, PREFIX, report


EXTRA = PREFIX + "extra.py::test_ok[PRIVATE]"


def _runner(problem):
    def run(args, plugins):
        check, = plugins
        initial = [SimpleNamespace(nodeid=name) for name in EXPECTED]
        selected, executed = list(initial), list(EXPECTED)
        extra = SimpleNamespace(nodeid=EXTRA)
        if problem in {"nested", "alternate_file", "foreign"}:
            name = {"nested": "knowledge/test/query/agent/test_more.py::test_ok",
                    "alternate_file": "knowledge/test/query/more_test.py::test_ok",
                    "foreign": "knowledge/other/test_more.py::test_ok"}[problem]
            item = SimpleNamespace(nodeid=name)
            initial.append(item)
            selected.append(item)
            executed.append(name)
        if problem in {"normal_extra", "unrun", "deselected", "silently_removed", "duplicate", "replacement"}:
            initial.append(extra)
            if problem not in {"silently_removed", "deselected"}:
                selected.append(extra)
        if problem in {"normal_extra", "uncollected", "duplicate", "inserted"}:
            executed.append(EXTRA)
        if problem == "inserted":
            selected.append(extra)
        if problem == "duplicate":
            initial.append(extra)
            selected.append(extra)
        if problem == "replacement":
            executed.append(EXTRA + "-other")
        if problem == "no_collection":
            report(check, executed)
            return 0

        # 旧入口没有这些钩子，沿用它实际接收的报告流，观察旧判据是否会误放行。
        def emit(hook, arg):
            if fn := getattr(check, hook, None):
                fn(arg)

        for item in ([] if problem == "no_early" else initial):
            emit("pytest_itemcollected", item)
        if problem == "deselected":
            emit("pytest_deselected", [extra])
        if problem == "deselected_restored":
            emit("pytest_deselected", initial[:1])
        if problem == "empty_filter":
            emit("pytest_deselected", [])
        if problem in {"skipped", "failed"}:
            emit("pytest_collectreport", SimpleNamespace(outcome=problem, nodeid=EXTRA))
        if problem != "no_finish":
            if problem == "reversed":
                selected.reverse()
                executed.reverse()
            emit("pytest_collection_finish", SimpleNamespace(items=selected))
        report(check, executed)
        return 0
    return run


@pytest.mark.parametrize("problem", [
    "none", "normal_extra", "reversed", "empty_filter", "no_collection", "no_finish", "no_early", "unrun",
    "uncollected", "inserted", "deselected", "silently_removed", "duplicate",
    "replacement", "deselected_restored", "skipped", "failed",
    "nested", "alternate_file", "foreign",
])
def test_collection_execution(monkeypatch, capsys, problem):
    monkeypatch.setattr(pytest, "main", _runner(problem))
    monkeypatch.setattr(agent_acceptance, "os", SimpleNamespace(environ={}))
    status = agent_acceptance.main()
    stdout = capsys.readouterr().out
    assert stdout.startswith("LOCAL_CHECKS ") and "PRIVATE" not in stdout
    result = json.loads(stdout.removeprefix("LOCAL_CHECKS "))
    ok = problem in {"none", "normal_extra", "reversed", "empty_filter", "nested", "alternate_file"}
    assert result["passed"] is ok
    assert status == (0 if ok else 1)
    assert result["release"] is False and result["holdout"] is result["semantic"] is None
