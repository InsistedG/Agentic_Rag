"""只运行仓库查询离线套件。该入口不加载生产配置，成功也不授予发布权限。"""
from collections import defaultdict
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory


_DIRECTORY = "knowledge/test/query/"
_PREFIX = _DIRECTORY + "test_"
_D1 = "recovery_api.py::test_recovery_stream_reconnect[d1-不可行]"
_ESCAPED_D1 = _D1.replace("不可行", r"\u4e0d\u53ef\u884c")

# 只列必须各运行一次的检查。其他测试的失败、跳过和收集错误同样阻断。
_REQUIRED = {
    "baseline": ("query_baseline.py::test_paths", "retrieval_equivalence.py::test_paired_replay"),
    "routes": tuple(f"agent_routes.py::test_route_hybrid_matrix[R{i}]" for i in range(1, 33)),
    "business": ("quality_gates.py::test_quality_combined_replay",),
    "memory": ("memory_baseline.py::test_memory_pairs", "memory_baseline.py::test_memory_pairs_user"),
    "recovery": ("recovery_api.py::test_recovery_stream_cancel",
                 "recovery_api.py::test_recovery_stream_scope", _D1),
    "system": ("agent_load.py::test_agent_load_matrix", "agent_load.py::test_agent_load_burst"),
    "telemetry": ("agent_telemetry.py::test_telemetry_flow_parallel",),
}


class Session:
    def __init__(self, *, require_collection=False):
        self.events = defaultdict(list)
        self.failed = False
        self.require_collection = require_collection
        self.discovered = set()
        self.selected = None

    def pytest_itemcollected(self, item):
        if item.nodeid in self.discovered:
            self.failed = True
        self.discovered.add(item.nodeid)

    def pytest_collectreport(self, report):
        # 模块级跳过没有逐项运行记录，pytest 也可能返回零。
        if report.outcome != "passed":
            self.failed = True

    def pytest_deselected(self, items):
        if items:
            self.failed = True

    def pytest_collection_finish(self, session):
        self.selected = {item.nodeid for item in session.items}
        if len(self.selected) != len(session.items) or self.selected != self.discovered:
            self.failed = True

    def pytest_runtest_logreport(self, report):
        self.events[report.nodeid].append(report.when)
        if report.outcome != "passed" or hasattr(report, "wasxfail"):
            self.failed = True

    def summary(self, exit_code):
        complete = set()
        for node, phases in self.events.items():
            if not node.startswith(_DIRECTORY) or phases != ["setup", "call", "teardown"]:
                continue
            # 只允许 pytest 对该预期值的两种表示，不能仅凭样例代号通过。
            complete.add(_PREFIX + _D1 if node == _PREFIX + _ESCAPED_D1 else node)
        groups = {k: sum(_PREFIX + name in complete for name in names) for k, names in _REQUIRED.items()}
        # 正式入口必须拿到收集清单。独立回放既有报告时允许只检查运行阶段。
        collected = (self.selected == self.events.keys() if self.selected is not None
                     else not self.require_collection and not self.discovered)
        ok = (exit_code == 0 and collected and not self.failed and len(complete) == len(self.events)
              and all(groups[k] == len(names) for k, names in _REQUIRED.items()))
        return {"passed": ok, "groups": groups, "release": False, "holdout": None, "semantic": None}


def main():
    import pytest

    os.environ.update(PYTEST_DISABLE_PLUGIN_AUTOLOAD="1", PYTEST_ADDOPTS="", HF_HUB_OFFLINE="1",
                      PYTHON_DOTENV_DISABLED="1", RAGAS_DO_NOT_TRACK="true", DO_NOT_TRACK="1",
                      LANGSMITH_TRACING="false", LANGCHAIN_TRACING_V2="false", LANGCHAIN_TRACING="false")
    session = Session(require_collection=True)
    root = Path(__file__).resolve().parents[3]
    with TemporaryDirectory(prefix="rag-accept-") as temp:
        code = pytest.main(["-q", "-p", "no:cacheprovider", "--tb=short", "--show-capture=no",
                            "--rootdir", str(root), "--basetemp", str(Path(temp) / "tests"),
                            str(root / "knowledge/test/query")], plugins=[session])
    summary = session.summary(code)
    print("LOCAL_CHECKS", json.dumps(summary))
    return int(code) or int(not summary["passed"])


if __name__ == "__main__":
    raise SystemExit(main())
