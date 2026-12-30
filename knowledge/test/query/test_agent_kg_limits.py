"""图谱节点的调用边界。客户端使用合成数据，执行器、事务回调和对齐循环沿用实际实现。"""
from contextlib import nullcontext
from time import monotonic
from types import SimpleNamespace

import pytest

from knowledge.test.query.phase2_fixtures import IDS, Lab
from knowledge.test.query.test_agent_tools import action, run


_PATH = (
    "model_client", "model", "vector1", "encode", "align1", "align2",
    "driver1", "session1", "read1", "exact1", "exact1_rows", "fallback", "fallback_rows",
    "read2", "exact2", "exact2_rows", "driver2", "session2",
    "read3", "hop1", "hop1_rows", "read4", "hop2", "hop2_rows",
    "driver3", "session3", "refs", "refs_rows", "vector2", "load",
)


class GraphLab(Lab):
    """两个实体，首次精确搜索无结果，回退后两个种子各展开一次。"""
    def __init__(self):
        super().__init__()
        self.steps = []
        self.after = lambda name: None
        self.repeat = False
        self.bad_alignment = False

    def record(self, name, *, numbered=False):
        self.count(name)
        step = name + str(self.calls[name]) if numbered else name
        self.steps.append(step)
        self.after(step)
        return step

    def install(self, patch):
        super().install(patch)
        from knowledge.tools import llm_utils, milvus_utils, neo4j_utils

        def client(label):
            def obtain(*args, **kwargs):
                self.record(label, numbered=label != "model_client")
                return self
            return obtain

        patch.setattr(llm_utils, "get_llm_client", client("model_client"))
        patch.setattr(milvus_utils, "get_milvus_client", client("vector"))
        patch.setattr(neo4j_utils, "get_neo4j_driver", client("driver"))

    def invoke(self, messages):
        self.record("model")
        return SimpleNamespace(content='{"entities":["输入","输出"]}')

    def encode(self, texts):
        self.record("encode")
        return {"dense": [[1.], [2.]], "sparse": [{0: 1.}, {1: 1.}]}

    def hybrid_search(self, **kwargs):
        step = self.record("align", numbered=True)
        if self.bad_alignment and step == "align1":
            raise RuntimeError("单项对齐失败")
        return [[{"entity": {"entity_name": step, "item_name": "A1"}, "distance": .95}]]

    def session(self, **kwargs):
        self.record("session", numbered=True)
        return nullcontext(self)

    def execute_read(self, operation, *args):
        self.record("read", numbered=True)
        rows = operation(self, *args)
        if self.repeat:
            return operation(self, *args)
        return rows

    def run(self, statement, **params):
        if "nodes" in params:
            name = "refs"
            rows = [{"chunk_id": IDS["A1"], "item_name": "A1", "score": 1.}]
        elif "seed" in params:
            name = self.record("hop", numbered=True)
            rows = [{"head": params["seed"], "rel": "包含", "tail": "端口"}]
        else:
            name = "fallback" if "CONTAINS" in statement else self.record("exact", numbered=True)
            rows = [] if name == "exact1" else [{"name": params["name"], "item_name": "A1"}]
        if name in ("refs", "fallback"):
            self.record(name)

        def data():
            self.record(name + "_rows")
            return rows

        return SimpleNamespace(data=data)

    def query(self, **kwargs):
        self.record("load")
        return super().query(**kwargs)


@pytest.fixture
def graph_lab(isolated, monkeypatch):
    lab = GraphLab()
    lab.install(monkeypatch)
    return lab


@pytest.mark.parametrize("mode", ["cancel", "revoked", "timeout"])
@pytest.mark.parametrize("after", _PATH[:-1])
def test_kg_boundary_stop(graph_lab, after, mode):
    """TEST-148 / SC-148 每个客户端动作返回后中止，后继调用数必须为零。"""
    now = monotonic()
    observed = []
    runner = run(clock=lambda: now, observer=observed.append)

    def stop(step):
        nonlocal now
        if step != after:
            return
        if mode == "cancel":
            runner.cancelled.set()
        elif mode == "revoked":
            runner.authority._invalid_scope.set()
        else:
            now += runner.authority.registry.config.kg_timeout_s

    graph_lab.after = stop
    if mode == "timeout":
        result = runner.perform(*action(tool="kg"))
        assert result.attempt.status == "timeout" and not result.candidates
    else:
        with pytest.raises(ValueError, match="cancelled" if mode == "cancel" else "invalid_scope"):
            runner.perform(*action(tool="kg"))
    assert tuple(graph_lab.steps) == _PATH[:_PATH.index(after) + 1]
    assert len(observed) == 1 and observed[0]["started"] and runner.remaining == 11


@pytest.mark.parametrize("after", ["fallback_rows", "hop1_rows"])
def test_kg_boundary_retry(graph_lab, after):
    """TEST-148 / SC-148 驱动重入事务回调时复核，不能借重试继续查库。"""
    runner = run()
    graph_lab.repeat = True
    graph_lab.after = lambda name: runner.cancelled.set() if name == after else None
    with pytest.raises(ValueError, match="cancelled"):
        runner.perform(*action(tool="kg"))
    assert graph_lab.steps[-1] == after
    assert graph_lab.calls["fallback" if after == "fallback_rows" else "hop"] == 1


@pytest.mark.parametrize("cancel", [True, False])
def test_kg_boundary_partial(graph_lab, cancel):
    """TEST-148 / SC-148 单项普通失败仍可继续，撤销不能被对齐降级吞掉。"""
    runner = run()
    graph_lab.bad_alignment = True
    if cancel:
        graph_lab.after = lambda name: runner.cancelled.set() if name == "align1" else None
        with pytest.raises(ValueError, match="cancelled"):
            runner.perform(*action(tool="kg"))
        assert graph_lab.steps[-1] == "align1"
    else:
        result = runner.perform(*action(tool="kg"))
        assert result.attempt.status == "ok" and graph_lab.calls["align"] == 2
        assert graph_lab.calls["load"] == 1 and result.candidates[0].chunk_id == str(IDS["A1"])


def test_kg_boundary_success(graph_lab):
    """TEST-148 / SC-148 正常两路依次对齐、精确与模糊查询、跳转、回填和一次结算。"""
    observed = []
    runner = run(observer=observed.append)
    result = runner.perform(*action(tool="kg"))
    assert tuple(graph_lab.steps) == _PATH
    assert result.attempt.status == "ok" and len(observed) == 1
    assert runner.remaining == 11 and result.candidates[0].chunk_id == str(IDS["A1"])
