"""TEST-262 / SC-262 真实 PyMilvus 解码合成返回包。全程使用隔离客户端。"""
import pytest
from pymilvus.client.search_result import Hit, SearchResult
from pymilvus.grpc_gen import schema_pb2

from knowledge.test.query.phase2_fixtures import Lab
from knowledge.test.query.test_agent_tools import action, run


ID = 2**53 + 1


def _sdk(primary, nested, *, pk="chunk_id"):
    """主键走 ids，原片投影走 fields_data。两者独立设置以注入单行错位。"""
    data = schema_pb2.SearchResultData(
        primary_field_name=pk, topks=[len(primary)], scores=[.9] * len(primary),
        output_fields=["chunk_id", "content", "item_name", "title"],
    )
    data.ids.int_id.data.extend(primary)
    for name, text in (("item_name", "A1"), ("content", "SYNTH"), ("title", "A1")):
        field = data.fields_data.add(field_name=name, type=schema_pb2.VarChar)
        field.scalars.string_data.data.extend([text] * len(primary))
    if nested is not None:
        field = data.fields_data.add(field_name="chunk_id", type=schema_pb2.Int64)
        field.scalars.long_data.data.extend(nested)
    result = SearchResult(data)
    assert all(isinstance(hit, Hit) for hit in result[0])
    assert [hit.id for hit in result[0]] == primary
    return result


@pytest.fixture(params=["embedding", "hyde"])
def retrieve(request, isolated, monkeypatch):
    lab = Lab()
    lab.install(monkeypatch)

    def perform(response):
        def search(**options):
            assert options["collection_name"] == "chunks"
            assert "chunk_id" in options["output_fields"]
            lab.count("hybrid")
            return response

        monkeypatch.setattr(lab, "hybrid_search", search)
        tool = request.param
        result = run().perform(*action(tool=tool))
        assert result.attempt.started and result.attempt.channel == tool
        assert lab.calls["hybrid"] == lab.calls["encode"] == 1
        assert lab.calls["hyde_model"] == int(tool == "hyde")
        return result

    return perform


def _check(result, expected, *, invalid=0):
    assert [(row.chunk_id, row.rank) for row in result.candidates] == expected
    assert result.counts.get("invalid", 0) == invalid and result.counts["valid"] == len(expected)
    assert result.attempt.warnings == ({"invalid": invalid} if invalid else {})
    status = ("ok", "") if expected else ("error", "invalid_response")
    assert (result.attempt.status, result.attempt.reason) == status


@pytest.mark.parametrize("value", [-(2**63), 0, ID, 2**63 - 1])
def test_milvus_hit_identity_matches(retrieve, value):
    result = retrieve(_sdk([value], [value]))
    _check(result, [(str(value), 1)])
    assert result.candidates[0].integer_id


@pytest.mark.parametrize("value", [ID - 1, ID + 1, -ID])
def test_milvus_hit_identity_conflict(retrieve, value):
    _check(retrieve(_sdk([ID], [value])), [], invalid=1)


def test_milvus_hit_identity_mixed(retrieve):
    hits = _sdk([ID - 1, ID + 2, ID + 3, ID + 4], [ID, ID + 2, ID, ID + 4])
    _check(retrieve(hits), [(str(ID + 2), 2), (str(ID + 4), 4)], invalid=2)


@pytest.mark.parametrize("pk", ["id", "other_id"])
def test_milvus_hit_identity_other_pk(retrieve, pk):
    hits = _sdk([7], [ID], pk=pk)
    hit = hits[0][0]
    assert "chunk_id" not in hit and hit.get("chunk_id") == ID  # SDK 会回退到内层。
    _check(retrieve(hits), [(str(ID), 1)])


@pytest.mark.parametrize("pk", ["id", "chunk_id"])
def test_milvus_hit_identity_missing_column(retrieve, pk):
    _check(retrieve(_sdk([ID], None, pk=pk)), [], invalid=1)


@pytest.mark.parametrize("invalid", [True, None, 1., "１", "1.0", 2**63, -(2**63) - 1])
@pytest.mark.parametrize("side", ["outer", "inner"])
def test_milvus_hit_identity_invalid(retrieve, invalid, side):
    # 布尔与浮点故意选取与整数 1 相等的值，不能只依赖 Python 相等比较。
    hits = _sdk([1], [1])
    row = hits[0][0]
    target = row if side == "outer" else row["entity"]
    target["chunk_id"] = invalid
    _check(retrieve(hits), [], invalid=1)


def test_milvus_hit_identity_legacy_shapes(retrieve):
    entity = dict(content="SYNTH", item_name="A1", title="A1")
    rows = [dict(entity, chunk_id=ID), {"entity": dict(entity, chunk_id=str(ID + 1))},
            {"chunk_id": str(-ID), "entity": dict(entity, chunk_id=-ID)},
            {"chunk_id": ID + 2, "entity": dict(entity, chunk_id=str(ID + 2))}]
    _check(retrieve([rows]), [(str(ID), 1), (str(ID + 1), 2), (str(-ID), 3), (str(ID + 2), 4)])
