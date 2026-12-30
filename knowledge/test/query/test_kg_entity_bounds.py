"""受控图谱候选的实体抽取、请求数与对齐返回边界。"""
import json
from types import SimpleNamespace

import pytest

from knowledge.processor.query_process.agent.service import DecisionService
from knowledge.test.query.agent_samples import SamplePlanner
from knowledge.test.query.phase2_fixtures import Lab
from knowledge.test.query.test_agent_tools import action, run


def _body(names):
    return json.dumps({"entities": names}, ensure_ascii=False, separators=(",", ":"))


def _hit(name="接口", score=.95, **fields):
    return {"entity": {"entity_name": name, **fields}, "distance": score}


class EntityLab(Lab):
    def __init__(self):
        super().__init__()
        self.body = _body(["接口"])
        self.encoded = []
        self.seeds = []
        self.respond = lambda i: [[_hit()]]
        self.no_seeds = False

    def invoke(self, prompt):
        self.count("model")
        return SimpleNamespace(content=self.body)

    def encode(self, texts):
        self.encoded.extend(texts)
        return super().encode(texts)

    def hybrid_search(self, **options):
        self.count("align")
        return self.respond(self.calls["align"])

    def run(self, statement, **params):
        if "name" in params:
            self.seeds.append((params["name"], params["item_names"]))
            rows = [] if self.no_seeds else [{"name": params["name"], "item_name": "A1"}]
            return SimpleNamespace(data=lambda: rows)
        return super().run(statement, **params)


@pytest.fixture
def inputs(isolated, monkeypatch):
    lab = EntityLab()
    lab.install(monkeypatch)
    return lab


def _retrieve():
    events = []
    service = DecisionService(run(observer=events.append), SamplePlanner())
    result = service.run.perform(*action(tool="kg"))
    assert len(events) == 1 and service.run.remaining == 11
    assert service.budget.tool_calls == 1
    return result


def _rejected(result):
    assert (result.attempt.status, result.attempt.reason) == ("error", "invalid_response")
    assert not result.candidates and not result.extras


@pytest.mark.parametrize("body", [
    '{"entities":[],"entities":["接口"]}', '{"entities":["接口"],"entities":[]}',
    '{"other":true,"entities":["接口"]}', '{"entities":["接口"],"extra":null}',
    '{}', '[]', 'null', '{"entities":"接口"}', '{"entities":[false]}',
    '{"entities":[null,"接口"]}', '{"entities":[{"entities":[]}]}',
    '{"entities":["   "]}', '{"entities":["接口",""]}', '{"entities":["\\ud800"]}',
    *(_body(["接口", f"屏{mark}幕"]) for mark in ("\0", "\t", "\n", "\x7f", "\x85", "\u202e", "\u200b", "\u2028", "\u2029")),
    _body(list("123456789")), _body([str(i) for i in range(300)]),
])
def test_kg_inputs_reject(inputs, body):
    """TEST-152 / SC-152 错误格式、控制符或过量实体，在编码前整批拒绝。"""
    assert len(body.encode("utf-8")) <= 2048
    inputs.body = body
    _rejected(_retrieve())
    assert inputs.calls == {"model": 1} and not inputs.encoded and not inputs.seeds


@pytest.mark.parametrize("count", [0, 1, 8])
def test_kg_inputs_count(inputs, count):
    """TEST-152 / SC-152 稳定去重后计数，每个独立对齐最多发生一次精确和一次模糊查询。"""
    values = [f"条目{i}" for i in range(count)]
    inputs.body = _body([f" {name} " for name in values] + values[::-1] + values)
    inputs.no_seeds = True
    inputs.respond = lambda i: [[_hit(f"实体{i}")]]
    result = _retrieve()
    assert result.attempt.status == "empty" and not result.attempt.warnings
    assert inputs.encoded == result.extras["kg_entities"] == values
    assert inputs.calls["align"] == count and inputs.calls["encode"] == int(bool(count))
    assert inputs.seeds == [(f"实体{i}", ["A1"]) for i in range(1, count + 1) for _ in range(2)]
    assert not inputs.calls["kg_load"]


def test_kg_inputs_single_exact_limit(inputs):
    """TEST-152 / SC-152 允许单一合法实体恰好填满原模型回复额度。"""
    text = "x" * (2048 - len(_body([""]).encode("utf-8")))
    inputs.body = _body([text])
    assert len(inputs.body.encode("utf-8")) == 2048
    assert _retrieve().attempt.status == "ok"
    assert inputs.encoded == [text] and inputs.calls["align"] == 1


def test_kg_inputs_old_entry(inputs):
    """TEST-152 / SC-152 原节点和旧适配器的抽取兼容行为保持。"""
    from knowledge.processor.query_process.nodes.query_kg import QueryKgNode
    from knowledge.test.query.test_retrieval_adapters import branch

    names = list("123456789")
    inputs.body = json.dumps({"entities": names, "legacy": True})
    assert set(QueryKgNode()._extract_entities("接口", inputs)) == set(names)
    assert branch("kg").attempt.status == "ok" and inputs.encoded == names


@pytest.mark.parametrize("groups", [None, False, {}, "", (), [None], [{}], [()], [True]])
def test_kg_inputs_group_shape(inputs, groups):
    """TEST-152 / SC-152 非法返回容器不能变成正常空结果。"""
    inputs.respond = lambda i: groups
    result = _retrieve()
    _rejected(result)
    assert result.attempt.warnings == {"invalid": 1}
    assert not inputs.seeds and not inputs.calls["kg_load"]


@pytest.mark.parametrize("bad", [[[], []], [[_hit()], []], [[], [_hit()]], [[_hit()] * 6]])
@pytest.mark.parametrize("index", [1, 2])
def test_kg_inputs_group_limit(inputs, bad, index):
    """TEST-152 / SC-152 一次对齐超限即整批拒绝，早先或之后的好行不得将其掩盖。"""
    inputs.body = _body(["接口", "电源"])
    inputs.respond = lambda i: bad if i == index else [[_hit()]]
    result = _retrieve()
    _rejected(result)
    assert result.attempt.warnings == {"invalid": 1}
    assert inputs.calls["align"] == index and not inputs.seeds


@pytest.mark.parametrize("groups", [[], [[]], [[_hit(score=.1)]]])
def test_kg_inputs_empty(inputs, groups):
    """TEST-152 / SC-152 零组、单组无结果和低分均为正常空。"""
    inputs.respond = lambda i: groups
    result = _retrieve()
    assert result.attempt.status == "empty" and not result.attempt.warnings
    assert not result.candidates and not inputs.seeds


@pytest.mark.parametrize("bad", [
    None, False, {}, {"distance": .9}, {"entity": {"entity_name": "x"}},
    _hit(""), _hit("   "), _hit(None), _hit("X\nY"), _hit("\u200b"), _hit("\udfff"),
    _hit(score=True), _hit(score="1"), _hit(score=10**500),
    _hit(score=float("nan")), _hit(score=float("inf")),
    *(_hit(item_name=value) for value in ("B2", "", None, False, [], 1)),
])
@pytest.mark.parametrize("mixed", [False, True])
def test_kg_inputs_rows(inputs, bad, mixed):
    """TEST-152 / SC-152 错属、缺名、控制字符和坏分逐项拒绝，只保留合法授权结果。"""
    valid = _hit("正确", .8, item_name="A1", extra=object())
    inputs.respond = lambda i: [[bad, valid] if mixed else [bad]]
    result = _retrieve()
    assert result.attempt.warnings == {"invalid": 1}
    if mixed:
        assert result.attempt.status == "ok" and inputs.seeds == [("正确", ["A1"])]
        assert result.extras["kg_aligned_entities"] == ["正确"]
        assert result.extras["kg_alignments"] == [{"original": "接口", "aligned": "正确", "score": .8}]
    else:
        _rejected(result)
        assert not inputs.seeds


@pytest.mark.parametrize("failure", [RuntimeError, ValueError])
def test_kg_inputs_alignment_partial(inputs, failure):
    """TEST-152 / SC-152 单实体服务错误允许保留其他对齐，移除内部上下文前有警告。"""
    inputs.body = _body(["接口", "电源"])

    def lookup(i):
        if i == 1:
            raise failure("SYNTHETIC_PRIVATE")
        return [[_hit("正确")]]

    inputs.respond = lookup
    result = _retrieve()
    assert result.attempt.status == "ok" and result.attempt.warnings == {"invalid": 1}
    assert inputs.seeds == [("正确", ["A1"])] and "SYNTHETIC_PRIVATE" not in repr(result)


def test_kg_inputs_top_five(inputs):
    """TEST-152 / SC-152 五条恰好达限，旧库缺型号只在原授权商品内查种子。"""
    inputs.body = _body(["接口", "电源"])
    inputs.respond = lambda i: [[_hit(f"实体{n}", .6 + n * .05) for n in range(5)]]
    result = _retrieve()
    assert result.attempt.status == "ok" and not result.attempt.warnings
    assert len(result.extras["kg_alignments"]) == 2 and inputs.seeds == [("实体4", ["A1"])]


@pytest.mark.parametrize("legacy", [False, True])
def test_kg_inputs_sdk(inputs, legacy):
    """TEST-152 / SC-152 离线构造 PyMilvus 真实 SearchResult、HybridHits、Hits 和 Hit。"""
    from pymilvus.client.search_result import Hits, SearchResult
    from pymilvus.grpc_gen import schema_pb2

    data = schema_pb2.SearchResultData(topks=[1], scores=[.9], output_fields=["entity_name"])
    data.ids.int_id.data.append(1)
    field = data.fields_data.add(field_name="entity_name", type=schema_pb2.VarChar)
    field.scalars.string_data.data.append("接口")
    response = SearchResult(data)
    if legacy:
        response[0] = Hits(topk=1, pks=[1], distances=[.9], fields={"entity_name": (["接口"], field)},
                           output_fields=["entity_name"], pk_name="id")
    inputs.respond = lambda i: response
    result = _retrieve()
    assert result.attempt.status == "ok" and not result.attempt.warnings
    assert inputs.seeds == [("接口", ["A1"])]


def test_kg_inputs_sdk_nested_score(inputs):
    """TEST-152 / SC-152 真实 Hit 的嵌套字段兼容逻辑不能补造缺失的返回分数。"""
    from pymilvus.client.search_result import Hit

    hit = Hit({"id": 1, "entity": {"distance": .9, "entity_name": "接口"}}, pk_name="id")
    inputs.respond = lambda i: [[hit]]
    _rejected(_retrieve())
    assert not inputs.seeds
