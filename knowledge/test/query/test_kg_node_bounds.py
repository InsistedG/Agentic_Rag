"""候选图谱节点只使用当前商品种子与相连的一跳，观察真实事务参数和工具回执。"""
from types import SimpleNamespace

import pytest

from knowledge.processor.query_process.config import get_config
from knowledge.test.query.phase2_fixtures import IDS, Lab
from knowledge.test.query.test_agent_tools import action, run


SEED = {"item_name": "A1", "name": "接口"}
EDGE = {"head": "接口", "rel": "包含", "tail": "端口"}


class NodeLab(Lab):
    """只替换客户端。即便上游错误，原片查询也会返回同一份有效资料。"""
    def __init__(self):
        super().__init__()
        self.rows = {"exact": [SEED], "fallback": [], "hop": [],
                     "refs": [{"chunk_id": IDS["A1"], "item_name": "A1", "score": 1.}]}
        self.requests = []

    def run(self, statement, **params):
        if "nodes" in params:
            label = "refs"
        elif "seed" in params:
            label = "hop"
        else:
            label = "fallback" if "CONTAINS" in statement else "exact"
        self.requests.append((label, params))
        return SimpleNamespace(data=lambda: self.rows[label])

    def perform(self):
        observed = []
        runner = run(observer=observed.append)
        result = runner.perform(*action(tool="kg"))
        event, = observed
        assert event["started"] and event["tool"] == "kg" and runner.remaining == 11
        assert (event["status"], event["reason"]) == (result.attempt.status, result.attempt.reason)
        assert event["run_ref"] == runner.request.run_ref
        return result

    @property
    def path(self):
        return [label for label, _ in self.requests]


@pytest.fixture
def nodes(isolated, monkeypatch):
    lab = NodeLab()
    lab.install(monkeypatch)
    for key, value in (("kg_max_seed_candidates", 3), ("kg_max_total_seeds", 30),
                       ("kg_max_triples_per_seed", 50), ("kg_max_total_triples", 50)):
        monkeypatch.setattr(get_config(), key, value)
    return lab


def reject_batch(nodes, step):
    result = nodes.perform()
    expected = {"exact": ["exact"], "fallback": ["exact", "fallback"], "hop": ["exact", "hop"]}
    assert nodes.path == expected[step] and not nodes.calls["kg_load"]
    assert (result.attempt.status, result.attempt.reason) == ("error", "invalid_response")
    assert not result.candidates and not result.extras


@pytest.mark.parametrize("step", ["exact", "fallback", "hop"])
@pytest.mark.parametrize("bad", [None, {}, "", (), False, 0, [None], [{}], ["接口"]])
def test_kg_nodes_not_empty(nodes, step, bad):
    """TEST-153 / SC-153 假空集合与坏行不能降级为空命中、触发模糊回退或伪造成功。"""
    if step == "fallback":
        nodes.rows["exact"] = []
    nodes.rows[step] = bad
    reject_batch(nodes, step)


@pytest.mark.parametrize("step", ["exact", "fallback"])
@pytest.mark.parametrize("row", [
    {"name": "接口"}, {"item_name": "A1"},
    dict(SEED, item_name="B2"), dict(SEED, item_name="A10"),
    dict(SEED, item_name=""), dict(SEED, item_name=None), dict(SEED, item_name=["A1"]),
    dict(SEED, name=None), dict(SEED, name=False), dict(SEED, name=7),
    dict(SEED, name=[]), dict(SEED, name=""), dict(SEED, name="  "),
    dict(SEED, name="接\n口"), dict(SEED, name="接口\x00"),
])
def test_kg_nodes_seed_invalid(nodes, step, row):
    """TEST-153 / SC-153 只有合法名称和当前授权商品才能进入关系查询。"""
    if step == "fallback":
        nodes.rows["exact"] = []
    nodes.rows[step] = [row]
    reject_batch(nodes, step)


@pytest.mark.parametrize("row", [
    {"head": "接口", "tail": "端口"}, {"head": "接口", "rel": "包含"},
    {"rel": "包含", "tail": "接口"},
    dict(EDGE, head=None), dict(EDGE, tail=False), dict(EDGE, rel=1),
    dict(EDGE, rel=[]), dict(EDGE, head=""), dict(EDGE, tail=" "), dict(EDGE, rel=" "),
    dict(EDGE, rel="包\n含"), dict(EDGE, tail="出\x00口"),
    dict(EDGE, rel="MENTIONED_IN"), dict(EDGE, item_name="B2"),
    dict(EDGE, item_name=None), dict(EDGE, item_name=""),
    dict(EDGE, head="电源"), dict(EDGE, head="接口2", tail="其他接口"),
])
def test_kg_nodes_hop_invalid(nodes, row):
    """TEST-153 / SC-153 禁止孤立、错归属、切片关联或无效的一跳把新节点带入原片查询。"""
    nodes.rows["hop"] = [row]
    reject_batch(nodes, "hop")


@pytest.mark.parametrize("step", ["exact", "fallback", "hop"])
@pytest.mark.parametrize("bad", [None, {}, "other_product"])
def test_kg_nodes_mixed(nodes, step, bad):
    """TEST-153 / SC-153 混合返回须报告坏行，只让合法种子和相邻关系继续。"""
    if step == "fallback":
        nodes.rows["exact"] = []
    if bad == "other_product":
        bad = {**(EDGE if step == "hop" else SEED), "item_name": "B2"}
    nodes.rows[step] = [bad, EDGE if step == "hop" else SEED]
    result = nodes.perform()
    assert result.attempt.status == "ok" and result.attempt.warnings["invalid"] >= 1
    assert result.extras["kg_seed_nodes"] == [SEED]
    assert nodes.path.count("hop") == nodes.path.count("refs") == nodes.calls["kg_load"] == 1
    assert nodes.requests[-2][1]["seed"] == "接口" and nodes.requests[-2][1]["item_name"] == "A1"
    expected = [{"item_name": "A1", "name": "接口", "w": 2.}]
    if step == "hop":
        expected.append({"item_name": "A1", "name": "端口", "w": 1.})
    assert nodes.requests[-1][1]["nodes"] == expected
    assert "B2" not in result.model_dump_json()


@pytest.mark.parametrize("step", ["exact", "fallback", "hop"])
@pytest.mark.parametrize("extra", ["PRIVATE", object(), float("nan")])
def test_kg_nodes_project(nodes, step, extra):
    """TEST-153 / SC-153 仅投影允许字段，额外不可序列化值不得影响单次结算或进入响应。"""
    if step == "fallback":
        nodes.rows["exact"] = []
    nodes.rows[step] = [dict(EDGE if step == "hop" else SEED, irrelevant=extra)]
    result = nodes.perform()
    assert result.attempt.status == "ok" and not result.attempt.warnings.get("invalid")
    assert result.extras["kg_seed_nodes"] == [SEED]
    expected = ["[A1] 接口 -(包含)-> 端口"] if step == "hop" else []
    assert result.extras["kg_triples"] == expected
    assert "irrelevant" not in result.model_dump_json()


@pytest.mark.parametrize("step", ["exact", "fallback", "hop"])
def test_kg_nodes_limit(nodes, step):
    """TEST-153 / SC-153 先检查返回规模，再去重。默认种子 3、单种子关系 50，超一条整批拒绝。"""
    if step == "fallback":
        nodes.rows["exact"] = []
    cap = 50 if step == "hop" else 3
    nodes.rows[step] = [EDGE if step == "hop" else SEED] * (cap + 1)
    reject_batch(nodes, step)
    assert nodes.requests[-1][1]["limit"] == cap


@pytest.mark.parametrize("key,step", [
    ("kg_max_seed_candidates", "fallback"), ("kg_max_total_seeds", "fallback"),
    ("kg_max_triples_per_seed", "hop"), ("kg_max_total_triples", "hop"),
])
def test_kg_nodes_host_limit(nodes, monkeypatch, key, step):
    """TEST-153 / SC-153 宿主缩小单次或汇总配额后，不得截断后继续派发。"""
    monkeypatch.setattr(get_config(), key, 1)
    if step == "fallback":
        nodes.rows["exact"] = []
        nodes.rows["fallback"] = [dict(SEED, name="接口甲"), dict(SEED, name="接口乙")]
    else:
        nodes.rows["hop"] = [EDGE, dict(EDGE, tail="输出")]
    reject_batch(nodes, step)


@pytest.mark.parametrize("step", ["exact", "fallback", "hop"])
def test_kg_nodes_at_limit(nodes, step):
    """TEST-153 / SC-153 恰好达到上限允许继续，种子和边都按完整身份去重。"""
    if step == "fallback":
        nodes.rows["exact"] = []
    if step == "hop":
        nodes.rows["hop"] = [dict(EDGE, tail=f"端口{i}") for i in range(50)]
    else:
        nodes.rows[step] = [SEED] * 3
    result = nodes.perform()
    assert result.attempt.status == "ok" and result.extras["kg_seed_nodes"] == [SEED]
    assert len(result.extras["kg_triples"]) == (50 if step == "hop" else 0)
    assert nodes.path.count("hop") == nodes.path.count("refs") == nodes.calls["kg_load"] == 1


def test_kg_nodes_empty(nodes):
    """TEST-153 / SC-153 合法空精确结果只触发一次模糊查询，无种子时停止。"""
    nodes.rows["exact"] = []
    result = nodes.perform()
    assert result.attempt.status == "empty" and not result.attempt.warnings
    assert nodes.path == ["exact", "fallback"] and not nodes.calls["kg_load"]
    assert not result.candidates and not result.extras["kg_seed_nodes"]


def test_kg_nodes_seed_only(nodes):
    """TEST-153 / SC-153 空关系可凭种子查找原片，不能把合法空集当作故障。"""
    result = nodes.perform()
    assert result.attempt.status == "ok" and not result.attempt.warnings
    assert nodes.path == ["exact", "hop", "refs"] and nodes.calls["kg_load"] == 1
    assert result.candidates[0].chunk_id == str(IDS["A1"])
    assert nodes.requests[-1][1]["nodes"] == [dict(SEED, w=2.)]


def test_kg_nodes_both_directions(nodes):
    """TEST-153 / SC-153 双向边均可用，缺省商品沿用当前事务绑定，重复关系不增权。"""
    nodes.rows["hop"] = [EDGE, dict(EDGE, item_name="A1"), dict(EDGE, head="输入", tail="接口")]
    result = nodes.perform()
    assert result.attempt.status == "ok" and not result.attempt.warnings.get("invalid")
    assert result.extras["kg_triples"] == ["[A1] 接口 -(包含)-> 端口", "[A1] 输入 -(包含)-> 接口"]
    assert nodes.requests[-1][1]["nodes"] == [
        dict(SEED, w=2.), dict(SEED, name="端口", w=1.), dict(SEED, name="输入", w=1.)]


@pytest.mark.parametrize("entry", ["node", "adapter"])
def test_kg_nodes_legacy(nodes, entry):
    """TEST-153 / SC-153 工具候选之外的原始节点和固定图适配器继续返回已有种子附加信息。"""
    from knowledge.processor.query_process.nodes.query_kg import QueryKgNode
    from knowledge.test.query.test_retrieval_adapters import branch

    nodes.rows["exact"] = [dict(SEED, tag="legacy")]
    if entry == "node":
        result = QueryKgNode(get_config()).process({"original_query": "A1 接口", "item_names": ["A1"]})
    else:
        result = branch("kg").extras
    assert result["kg_seed_nodes"] == nodes.rows["exact"]
    assert nodes.path == ["exact", "hop", "refs"] and nodes.calls["kg_load"] == 1


@pytest.mark.parametrize("step, name, valid", [
    ("exact", "电源", False), ("exact", "音频接口", False),
    ("fallback", "电源", False), ("fallback", "音频接口", True),
])
def test_kg_nodes_identity(nodes, step, name, valid):
    """TEST-153 / SC-153 精确种子与对齐实体同名，模糊种子也必须符合原查询条件。"""
    if step == "fallback":
        nodes.rows["exact"] = []
    nodes.rows[step] = [dict(SEED, name=name)]
    if not valid:
        reject_batch(nodes, step)
    else:
        result = nodes.perform()
        assert result.attempt.status == "ok" and nodes.requests[-2][1]["seed"] == name
