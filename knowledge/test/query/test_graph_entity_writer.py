"""TEST-302 / SC-302 真实 PyMilvus 编解码，替身模型和存储，不连接实际服务。"""
from copy import deepcopy
import logging
from struct import iter_unpack
from threading import Lock
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pytest
from pymilvus import DataType, MilvusClient
from pymilvus.client.abstract import CollectionSchema, MutationResult
from pymilvus.client.prepare import Prepare
from pymilvus.client.types import OmitZeroDict
from pymilvus.grpc_gen import milvus_pb2, schema_pb2

from knowledge.processor.import_process.exceptions import MilvusError


NAME = "synthetic_entities"
PRIVATE = "SYNTH_PRIVATE"
ITEM = '设备 "A"\\B\n' + PRIVATE
SOURCE = "9223372036854775807"
TEXT = PRIVATE + "一" * 300
ENTITIES = [{"name": "接口"}, {"name": "主机"}, {"name": "接口"}]


@pytest.fixture
def sample(isolated, monkeypatch):
    from knowledge.processor.import_process.nodes.writers import milvus_entity_writer as module

    # 允许真实 BGE 返回 ndarray，稀疏数据模拟 SciPy CSR 的公开字段。
    sparse = SimpleNamespace(shape=(2, 128), format="csr", indptr=np.array([0, 2, 3]),
                             indices=np.array([8, 5, 7]), data=np.array([3., 4., 2.]))
    model = Mock(spec_set=["encode_documents"])
    model.encode_documents.return_value = dict(dense=np.eye(2, 1024, dtype=np.float32), sparse=sparse)
    monkeypatch.setattr(module, "get_bge_m3_model", lambda: model)
    client = Mock(spec_set=["has_collection", "load_collection", "delete", "insert"])
    client.has_collection.return_value = True
    client.delete.return_value = {"delete_count": 0}
    client.insert.return_value = {"insert_count": 2, "ids": [0, 2**53 + 1]}
    return module.MilvusEntityWriter(NAME), model, client


def _prepare(writer):
    return writer.prepare_rows(ENTITIES, SOURCE, TEXT, ITEM)


def test_graph_entity_writer_prepare(sample):
    writer, model, client = sample
    lock = Lock()

    def encode(names):
        assert lock.locked()
        assert names == ["接口", "主机"]
        return model.encode_documents.return_value

    model.encode_documents.side_effect = encode
    rows = writer.prepare_rows(ENTITIES, SOURCE, TEXT, ITEM, lock)
    model.encode_documents.assert_called_once()
    assert not lock.locked() and not client.mock_calls
    assert rows == [
        dict(entity_name=name, dense_vector=dense, sparse_vector=sparse, context=TEXT[:200],
             source_chunk_id=SOURCE, item_name=ITEM)
        for name, dense, sparse in zip(["接口", "主机"], np.eye(2, 1024).tolist(),
                                        [{8: .6, 5: .8}, {7: 1.}], strict=True)
    ]
    assert writer.insert_prepared(client, rows) == ["0", "9007199254740993"]
    client.insert.assert_called_once_with(collection_name=NAME, data=rows)


@pytest.mark.parametrize("source", ["0", str(-(2**63)), SOURCE, str(2**53 + 1)])
def test_graph_entity_writer_compatible(sample, source):
    writer, model, client = sample
    model.encode_documents.return_value["dense"] = np.eye(2, 1024).tolist()
    assert writer.insert(client, ENTITIES, source, TEXT, ITEM) is None
    assert [name for name, *_ in client.mock_calls] == ["has_collection", "load_collection", "insert"]
    assert [r["source_chunk_id"] for r in client.insert.call_args.kwargs["data"]] == [source, source]


@pytest.mark.parametrize("key,value", [
    ("entities", []), ("entities", [1]), ("entities", [{"name": " "}]), ("entities", [{"name": 1}]),
    ("entities", [{"name": "字" * 21846}]), ("entities", [{"name": "S"}, {}]),
    ("item_name", " "), ("item_name", None), ("item_name", "\ud800"), ("item_name", "字" * 21846),
    ("content", ""), ("content", False), ("content", "\udfff"),
    *(("chunk_id", value) for value in [None, True, 1, 1., "1 ", "+1", "01", "-0", "０", "hash",
                                         str(2**63), str(-(2**63)-1)]),
], ids=lambda v: "oversize" if isinstance(v, str) and len(v) > 80 else None)
def test_graph_entity_writer_source(sample, key, value):
    writer, model, client = sample
    args = dict(entities=ENTITIES, chunk_id=SOURCE, content=TEXT, item_name=ITEM)
    args[key] = value
    with pytest.raises(MilvusError):
        writer.insert(client, **args)
    assert not client.mock_calls and not model.mock_calls


@pytest.mark.parametrize("fault", [
    None, [], [[0.] * 1024], np.eye(3, 1024), np.eye(2, 1023), np.eye(2, 1025),
    [[0.] * 1024, [1.]], np.eye(2, 1024, dtype=bool),
    *([[1.] * 1024, [bad] + [1.] * 1023] for bad in [False, "1", None, float("nan"), float("inf"), 1e40]),
])
def test_graph_entity_writer_dense(sample, fault):
    writer, model, client = sample
    model.encode_documents.return_value["dense"] = fault
    with pytest.raises(MilvusError):
        writer.insert(client, ENTITIES, SOURCE, TEXT, ITEM)
    assert not client.mock_calls


@pytest.mark.parametrize("key,value", [
    ("format", "csc"), ("shape", (2,)), ("shape", (3, 10)), ("shape", (2, 8)),
    ("shape", (1, 99)), ("shape", (2, 2**32)), ("shape", (2., 128)),
    *(("indptr", v) for v in [[0, 1], [0, 1, 2, 3], [1, 2, 3], [0, 0, 3], [0, 2, 2],
                               [0, 4, 3], [0, -1, 3], [0., 2., 3.]]),
    *(("indices", v) for v in [[1, 2], [1, 2, 3, 4], [-1, 2, 3], [1, 1, 2], [1., 2., 3.], [0, 10, 128]]),
    *(("data", v) for v in [[1., 1.], [1., 1., 1., 1.], [1., 1., 0.], [True, True, True],
                             [1., 1., -1.], [1., 1., float("inf")], [float("nan"), 1., 2.]]),
])
def test_graph_entity_writer_sparse(sample, key, value):
    writer, model, client = sample
    setattr(model.encode_documents.return_value["sparse"], key, value if key in ("shape", "format") else np.array(value))
    with pytest.raises(MilvusError):
        writer.insert(client, ENTITIES, SOURCE, TEXT, ITEM)
    assert not client.mock_calls


@pytest.mark.parametrize("field,value", [
    ("context", "其他"), ("entity_name", "接口"), ("item_name", "其他"),
    ("source_chunk_id", "0"), ("pk", 4), ("dense_vector", [1.]),
    ("sparse_vector", {}), ("sparse_vector", {True: 1.}), ("sparse_vector", {2**32-1: 1.}),
    ("sparse_vector", {1: float("nan")}),
])
def test_graph_entity_writer_damaged_rows(sample, field, value):
    writer, _, client = sample
    rows = _prepare(writer)
    rows[-1][field] = value
    with pytest.raises(MilvusError):
        writer.insert_prepared(client, rows)
    assert not client.mock_calls


@pytest.mark.parametrize("result", [
    {}, None, {"insert_count": 1, "ids": [1, 2]}, {"insert_count": 2., "ids": [1, 2]},
    *({"insert_count": 2, "ids": ids} for ids in [[1], [1, 2, 3], [1, "1"], [False, 3],
                                                  [1., 2], [1, "02"], [2**63, 3], ["x", 3]]),
])
def test_graph_entity_writer_receipt(sample, result):
    writer, _, client = sample
    client.insert.return_value = result
    with pytest.raises(MilvusError):
        writer.insert_prepared(client, _prepare(writer))
    assert client.insert.call_count == 1


@pytest.mark.parametrize("where", ["encode_documents", "has_collection", "load_collection", "delete", "insert"])
def test_graph_entity_writer_faults(sample, caplog, where):
    caplog.set_level(logging.INFO)
    writer, model, client = sample
    getattr(model if where == "encode_documents" else client, where).side_effect = TimeoutError(PRIVATE)
    with pytest.raises(MilvusError) as caught:
        if where == "delete":
            writer.clear(client, ITEM)
        else:
            writer.insert(client, ENTITIES, SOURCE, TEXT, ITEM)
    assert PRIVATE not in str(caught.value) + caplog.text
    calls = [name for name, *_ in model.mock_calls + client.mock_calls]
    assert calls[-1] == where and calls.count(where) == 1


@pytest.mark.parametrize("result", [None, {}, [], {"delete_count": -1}, {"delete_count": True}])
def test_graph_entity_writer_clear_unconfirmed(sample, result):
    writer, _, client = sample
    client.delete.return_value = result
    with pytest.raises(MilvusError):
        writer.clear(client, ITEM)
    assert client.delete.call_count == 1


@pytest.mark.parametrize("item", ["", " ", None, 1, "\ud800", "字" * 21846], ids=["empty", "space", "none", "int", "surrogate", "oversize"])
def test_graph_entity_writer_clear_scope(sample, item):
    writer, _, client = sample
    with pytest.raises(MilvusError):
        writer.clear(client, item)
    client.delete.assert_not_called()


@pytest.mark.parametrize("unknown", [None, "false", 1, [], {}, object()])
def test_graph_entity_writer_unknown_collection(sample, unknown):
    writer, _, client = sample
    client.has_collection.return_value = unknown
    with pytest.raises(MilvusError):
        writer.ensure_ready(client)
    assert [name for name, *_ in client.mock_calls] == ["has_collection"]


@pytest.mark.parametrize("field,value", [
    ("dense", np.zeros((2, 1024))), ("dense", np.eye(2, 1024, dtype=np.float32) * 1e-50),
    ("dense", [[0.] * 1023 + [1e-100], [1.] * 1024]), ("sparse", None),
])
def test_graph_entity_writer_empty_vectors(sample, field, value):
    writer, model, _ = sample
    model.encode_documents.return_value[field] = value
    with pytest.raises(MilvusError):
        _prepare(writer)


@pytest.mark.parametrize("field,value", [("dense_vector", [0.] * 1024), ("sparse_vector", {3: 1e-100})])
def test_graph_entity_writer_storage_underflow(sample, field, value):
    writer, _, client = sample
    rows = _prepare(writer)
    rows[-1][field] = value
    with pytest.raises(MilvusError):
        writer.insert_prepared(client, rows)
    assert not client.mock_calls


class _Sdk:
    """复用 SDK 的写入和删除，连接层只编码请求并返回本地构造的响应。"""
    create_schema = MilvusClient.create_schema
    prepare_index_params = MilvusClient.prepare_index_params
    insert = MilvusClient.insert
    describe_collection = MilvusClient.describe_collection

    def _get_connection(self):
        return self.transport

    def _generate_call_context(self, **kwargs):
        return None

    def has_collection(self, collection_name):
        assert collection_name == NAME
        return hasattr(self, "schema")

    def create_collection(self, collection_name, schema, index_params):
        self.schema = schema.to_dict()
        request = Prepare.create_collection_request(collection_name, schema)
        self.wire_schema = schema_pb2.CollectionSchema.FromString(request.schema)

    def load_collection(self, collection_name):
        assert collection_name == NAME and self.has_collection(collection_name)
        self.loaded = True

    def delete(self, **kwargs):
        self.receipt = MilvusClient.delete(self, **kwargs)
        return self.receipt


@pytest.mark.parametrize("delete_count", [0, 2])
def test_graph_entity_writer_sdk(sample, caplog, delete_count):
    writer, _, _ = sample
    store = _Sdk()
    caplog.set_level(logging.INFO)

    def delete(*, collection_name, expression, expr_params, **kwargs):
        # 同 PyMilvus GrpcHandler.delete 默认值，Prepared Request 不接受缺失的一致性级别。
        req = Prepare.delete_request(collection_name, expression, consistency_level=0, expr_params=expr_params)
        store.deleted = milvus_pb2.DeleteRequest.FromString(req.SerializeToString())
        return MutationResult(milvus_pb2.MutationResult(delete_cnt=delete_count))

    def insert_rows(collection_name, data, *, partition_name, **kwargs):
        req = Prepare.row_insert_param(collection_name, data, partition_name, store.schema["fields"],
                                       enable_dynamic=store.wire_schema.enable_dynamic_field)
        store.inserted = milvus_pb2.InsertRequest.FromString(req.SerializeToString())
        reply = milvus_pb2.MutationResult(insert_cnt=len(data))
        reply.IDs.int_id.data.extend([-(2**63), 2**63 - 1])
        return MutationResult(milvus_pb2.MutationResult.FromString(reply.SerializeToString()))

    store.transport = SimpleNamespace(delete=delete, insert_rows=insert_rows)
    rows = _prepare(writer)
    expected = deepcopy(rows)
    writer.ensure_ready(store)
    assert store.loaded
    assert [f.name for f in store.wire_schema.fields if f.is_primary_key or f.autoID] == ["pk"]
    writer.clear(store, ITEM)
    assert isinstance(store.receipt, OmitZeroDict) and store.receipt["delete_count"] == delete_count
    request = store.deleted
    assert request.collection_name == NAME and request.expr == "item_name == {item}"
    assert list(request.expr_template_values) == ["item"]
    assert request.expr_template_values["item"].string_val == ITEM
    assert writer.insert_prepared(store, rows) == [str(-(2**63)), SOURCE]
    assert store.inserted.num_rows == 2 and store.inserted.collection_name == NAME
    fields = {f.field_name: f for f in store.inserted.fields_data}
    assert "pk" not in fields
    for field in ("entity_name", "context", "item_name", "source_chunk_id"):
        assert list(fields[field].scalars.string_data.data) == [row[field] for row in expected]
    dense = fields["dense_vector"].vectors
    assert dense.dim == 1024 and len(dense.float_vector.data) == 2048
    sparse = fields["sparse_vector"].vectors.sparse_float_vector.contents
    for i, row in enumerate(expected):
        assert dense.float_vector.data[1024*i:1024*(i+1)] == row["dense_vector"]
        assert dict(iter_unpack("<If", sparse[i])) == pytest.approx(row["sparse_vector"])
    assert PRIVATE not in caplog.text


@pytest.fixture
def target(sample):
    writer, _, _ = sample
    store = _Sdk()
    writer.ensure_ready(store)
    # 模拟服务端分配字段号，保留原有建表的其余元数据。复用 SDK 反序列化和字段转换。
    for number, field in enumerate(store.wire_schema.fields, 100):
        field.fieldID = number
    response = milvus_pb2.DescribeCollectionResponse(schema=store.wire_schema, collectionID=42)
    wire = milvus_pb2.DescribeCollectionResponse.FromString(response.SerializeToString())
    description = CollectionSchema(raw=wire).dict()
    store.transport = Mock(spec_set=["describe_collection"])
    store.transport.describe_collection.return_value = description
    return writer, store, description


@pytest.mark.parametrize("dynamic", [False, True])
@pytest.mark.parametrize("numeric", [False, True])
def test_graph_entity_writer_target_sdk(target, dynamic, numeric):
    writer, store, description = target
    assert description["collection_name"] == NAME and description["auto_id"] is True
    assert description["enable_dynamic_field"] is True
    fields = {field["name"]: field for field in description["fields"]}
    assert fields["pk"]["is_primary"] and fields["pk"]["auto_id"]
    assert fields["pk"]["type"] == DataType.INT64
    assert fields["dense_vector"]["params"] == {"dim": 1024}
    assert fields["context"]["params"] == {"max_length": 65535}
    if dynamic:
        description["fields"].append(dict(name="$meta", type=DataType.JSON, is_dynamic=True, params={}))
    if numeric:
        for field in description["fields"]:
            field["type"] = int(field["type"])
    description["fields"].reverse()
    assert writer.verify_target(store) is None
    store.transport.describe_collection.assert_called_once_with(NAME, timeout=None, context=None)


@pytest.mark.parametrize("missing", [
    "pk", "entity_name", "dense_vector", "sparse_vector", "context", "item_name", "source_chunk_id",
])
def test_graph_entity_writer_target_missing(target, missing):
    writer, store, description = target
    description["fields"] = [f for f in description["fields"] if f["name"] != missing]
    with pytest.raises(MilvusError):
        writer.verify_target(store)


@pytest.mark.parametrize("field,update", [
    (None, {"collection_name": "other"}), (None, {"auto_id": False}), (None, {"auto_id": 1}),
    (None, {"functions": [{"name": PRIVATE}]}), (None, {"enable_dynamic_field": False}),
    (None, {"fields": None}), (None, {"fields": []}),
    ("pk", {"name": "key"}), ("pk", {"type": DataType.VARCHAR}), ("pk", {"auto_id": False}),
    ("pk", {"auto_id": 1}), ("pk", {"is_primary": False}), ("pk", {"is_primary": 1}),
    ("pk", {"type": 5.}), ("pk", {"nullable": True}),
    ("dense_vector", {"type": DataType.FLOAT16_VECTOR}), ("dense_vector", {"params": {}}),
    ("dense_vector", {"params": {"dim": 768}}), ("dense_vector", {"params": {"dim": 1024.}}),
    ("dense_vector", {"params": {"dim": "1024"}}), ("sparse_vector", {"type": DataType.FLOAT_VECTOR}),
    ("sparse_vector", {"params": {"dim": 1024}}), ("sparse_vector", {"is_function_output": True}),
    ("context", {"is_primary": True}), ("context", {"auto_id": True}), ("context", {"nullable": True}),
    ("item_name", {"is_dynamic": True}), ("entity_name", {"type": DataType.INT64}),
    ("source_chunk_id", {"is_partition_key": True}), ("item_name", {"is_clustering_key": True}),
    ("context", {"params": {"max_length": 65535.}}), ("context", {"params": {}}),
    *((name, {"params": {"max_length": 256}}) for name in ("entity_name", "context", "item_name", "source_chunk_id")),
])
def test_graph_entity_writer_target_mismatch(target, field, update):
    writer, store, description = target
    row = description if field is None else next(f for f in description["fields"] if f["name"] == field)
    row.update(update)
    with pytest.raises(MilvusError):
        writer.verify_target(store)


@pytest.mark.parametrize("extra", [
    "duplicate", "dynamic_duplicate", dict(name="unexpected", type=DataType.INT64, params={}),
    dict(name="unexpected", type=DataType.JSON, params={}, is_dynamic=True),
    dict(name="$meta", type=DataType.INT64, params={}, is_dynamic=True),
    dict(name="$meta", type=DataType.JSON, params={}),
])
def test_graph_entity_writer_target_extra(target, extra):
    writer, store, description = target
    fields = description["fields"]
    if extra == "duplicate":
        fields.append(deepcopy(fields[-1]))
    elif extra == "dynamic_duplicate":
        fields.extend([dict(name="$meta", type=DataType.JSON, params={}, is_dynamic=True)] * 2)
    else:
        fields.append(extra)
    with pytest.raises(MilvusError):
        writer.verify_target(store)


@pytest.mark.parametrize("response", [None, [], {}, TimeoutError(PRIVATE)])
def test_graph_entity_writer_target_error(target, response, caplog):
    writer, store, _ = target
    store.transport.describe_collection.side_effect = [response]
    with pytest.raises(MilvusError) as caught:
        writer.verify_target(store)
    assert PRIVATE not in str(caught.value) + caplog.text
    assert store.transport.describe_collection.call_count == 1
