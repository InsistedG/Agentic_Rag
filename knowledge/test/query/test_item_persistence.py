"""TEST-311 / SC-311 商品识别、双向量和单行回执。仅真实 SDK 编解码，无外部服务。"""
from copy import deepcopy
import logging
from struct import iter_unpack
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pytest
from pymilvus import DataType, MilvusClient
from pymilvus.client.abstract import CollectionSchema, MutationResult
from pymilvus.client.prepare import Prepare
from pymilvus.client.types import OmitZeroDict
from pymilvus.grpc_gen import milvus_pb2, schema_pb2

from knowledge.processor.import_process.exceptions import ImportProcessError


NAME = "synthetic_products"
PRIVATE = "SYNTH_PRIVATE"
ITEM = "D2 扩展坞"
FILE = PRIVATE + "_manual"
MAX_ID = str(2**63 - 1)


def _schema():
    return dict(collection_name=NAME, auto_id=True, enable_dynamic_field=False, fields=[
        dict(name="pk", type=DataType.VARCHAR, params={"max_length": 100}, auto_id=True, is_primary=True),
        dict(name="file_title", type=DataType.VARCHAR, params={"max_length": 65535}),
        dict(name="item_name", type=DataType.VARCHAR, params={"max_length": 65535}),
        dict(name="dense_vector", type=DataType.FLOAT_VECTOR, params={"dim": 1024}),
        dict(name="sparse_vector", type=DataType.SPARSE_FLOAT_VECTOR, params={}),
    ])


@pytest.fixture
def product(isolated, monkeypatch, caplog):
    from knowledge.processor.import_process.nodes import item_name_recognition as module

    caplog.set_level(logging.INFO)
    config = SimpleNamespace(item_name_collection=NAME, milvus_url="http://synthetic.invalid",
                             item_model="synthetic", item_name_chunk_k=3)
    state = dict(file_title=FILE, item_name="", chunks=[
        dict(file_title=FILE, title="# D2", content="# D2\n\n" + PRIVATE),
        dict(file_title=FILE, title="## 接口", content="HDMI", parent_title="# D2", part=0),
    ])
    model = Mock(spec_set=["invoke"])
    model.invoke.return_value = SimpleNamespace(content=ITEM)
    encoder = Mock(spec_set=["encode_documents"])
    csr = SimpleNamespace(format="csr", shape=(1, 128), indptr=np.array([0, 2]),
                          indices=np.array([27, 8]), data=np.array([3., 4.]))
    vectors = dict(dense=np.eye(1, 1024, dtype=np.float32), sparse=csr)
    encoder.encode_documents.return_value = vectors
    client = Mock(spec_set=["has_collection", "describe_collection", "create_collection",
                            "create_schema", "prepare_index_params", "load_collection", "insert"])
    client.has_collection.return_value = True
    client.describe_collection.return_value = _schema()
    client.insert.return_value = {"insert_count": 1, "ids": [MAX_ID]}
    connect, get_encoder = Mock(return_value=client), Mock(return_value=encoder)
    monkeypatch.setattr(module, "get_config", lambda: config)
    monkeypatch.setattr(module, "get_llm_client", lambda **kwargs: model)
    monkeypatch.setattr(module, "get_bge_m3_model", get_encoder)
    monkeypatch.setattr(module, "get_milvus_client", connect)
    return SimpleNamespace(node=module.ItemNameRecognitionNode(config), config=config, client=client,
                           connect=connect, get_encoder=get_encoder, encoder=encoder, vectors=vectors,
                           state=state, before=deepcopy(state), logs=caplog)


def _reject(p):
    with pytest.raises(ImportProcessError) as caught:
        p.node.process(p.state)
    assert p.state == p.before
    text = str(caught.value) + p.logs.text
    assert PRIVATE not in text and ITEM not in text and MAX_ID not in text


def _accept(p):
    result = p.node.process(p.state)
    assert result["item_name"] == ITEM
    assert result["chunks"] == [dict(row, item_name=ITEM) for row in p.before["chunks"]]
    assert PRIVATE not in p.logs.text and ITEM not in p.logs.text and MAX_ID not in p.logs.text


@pytest.mark.parametrize("url", ["", "http://synthetic.invalid"])
def test_item_persistence_disabled(product, url):
    p = product
    p.config.item_name_collection = ""
    p.config.milvus_url = url
    _accept(p)
    p.get_encoder.assert_not_called()
    p.connect.assert_not_called()


@pytest.mark.parametrize("field,value", [
    ("item_name_collection", None), ("item_name_collection", "  "), ("item_name_collection", False),
    ("milvus_url", ""), ("milvus_url", " "), ("milvus_url", None), ("milvus_url", 12),
])
def test_item_persistence_config(product, field, value):
    setattr(product.config, field, value)
    _reject(product)
    product.connect.assert_not_called()


@pytest.mark.parametrize("bad", [
    None, {}, {"dense": []}, {"sparse": None}, {"dense": np.eye(2, 1024)}, {"dense": np.eye(1, 768)},
    {"dense": np.eye(1, 1025)}, {"dense": np.zeros((1, 1024))}, {"dense": np.eye(1, 1024, dtype=bool)},
    *({"dense": [[1.] * 1023 + [v]]} for v in [True, None, "1", 1e40, float("nan"), float("inf")]),
])
def test_item_persistence_vectors(product, bad):
    p = product
    p.encoder.encode_documents.return_value = {**p.vectors, **bad} if bad else bad
    _reject(p)
    p.client.insert.assert_not_called()


@pytest.mark.parametrize("field,value", [
    ("format", "csc"), ("shape", (2, 128)), ("shape", (1, 8)), ("shape", (1, 2**32)),
    ("indptr", [1, 2]), ("indptr", [0, 1]), ("indptr", [0, 1, 2]), ("indptr", [0., 2.]),
    ("indices", [-1, 2]), ("indices", [1, 128]), ("indices", [2, 2]), ("indices", [1., 2.]),
    ("indices", [2]), ("data", [3.]), ("data", [0., 0.]), ("data", [True, False]),
    ("data", [-1., 2.]), ("data", [1., float("inf")]), ("data", [2., float("nan")]),
])
def test_item_persistence_csr(product, field, value):
    setattr(product.vectors["sparse"], field, np.array(value) if isinstance(value, list) else value)
    _reject(product)
    product.client.insert.assert_not_called()


@pytest.mark.parametrize("where", ["get_encoder", "encode", "connect", "has_collection",
                                   "create_collection", "describe_collection", "insert"])
def test_item_persistence_faults(product, where):
    p = product
    if where == "create_collection":
        p.client.has_collection.return_value = False
    methods = {"get_encoder": p.get_encoder, "encode": p.encoder.encode_documents, "connect": p.connect}
    method = methods[where] if where in methods else getattr(p.client, where)
    method.side_effect = TimeoutError(PRIVATE)
    _reject(p)
    assert method.call_count == 1
    assert p.client.insert.call_count == int(where == "insert")


@pytest.mark.parametrize("response", [None, 0, 1, "true", {}])
def test_item_persistence_unknown_collection(product, response):
    product.client.has_collection.return_value = response
    _reject(product)
    product.client.create_collection.assert_not_called()
    product.client.insert.assert_not_called()


@pytest.mark.parametrize("field,change", [
    (None, {"collection_name": "other"}), (None, {"auto_id": False}), (None, {"auto_id": 1}),
    (None, {"fields": None}), (None, {"fields": []}), (None, {"enable_dynamic_field": "true"}),
    ("pk", {"type": DataType.INT64}), ("pk", {"is_primary": False}), ("pk", {"auto_id": False}),
    ("pk", {"params": {"max_length": 12}}), ("file_title", {"params": {"max_length": 200}}),
    ("item_name", {"type": DataType.INT64}), ("item_name", {"params": {"max_length": 65535.}}),
    ("item_name", {"is_primary": True}), ("item_name", {"nullable": True}),
    ("dense_vector", {"params": {"dim": 768}}), ("dense_vector", {"params": {"dim": "1024"}}),
    ("dense_vector", {"type": DataType.FLOAT16_VECTOR}), ("sparse_vector", {"type": DataType.FLOAT_VECTOR}),
    ("sparse_vector", {"is_function_output": True}),
])
def test_item_persistence_incompatible(product, field, change):
    schema = product.client.describe_collection.return_value
    target = schema if field is None else next(r for r in schema["fields"] if r["name"] == field)
    target.update(change)
    _reject(product)
    product.client.insert.assert_not_called()


@pytest.mark.parametrize("change", ["pk", "file_title", "item_name", "dense_vector", "sparse_vector",
                                    "extra", "duplicate", "dynamic_wrong_type"])
def test_item_persistence_columns(product, change):
    schema = product.client.describe_collection.return_value
    fields = schema["fields"]
    if change == "duplicate":
        fields.append(deepcopy(fields[-1]))
    elif change == "extra":
        fields.append(dict(name="unknown", type=DataType.INT64, params={}))
    elif change == "dynamic_wrong_type":
        schema["enable_dynamic_field"] = True
        fields.append(dict(name="$meta", type=DataType.INT64, params={}, is_dynamic=True))
    else:
        schema["fields"] = [f for f in fields if f["name"] != change]
    _reject(product)
    product.client.insert.assert_not_called()


@pytest.mark.parametrize("response", [
    None, {}, {"insert_count": 1}, {"ids": ["1"]},
    *({"insert_count": n, "ids": ["1"]} for n in [None, False, True, 0, 2, 1., "1"]),
    *({"insert_count": 1, "ids": ids} for ids in [[], None, "1", b"1", ["1", "2"], [1], [False], [1.],
                                                  [""], ["０"], ["01"], ["+1"], ["-0"], ["-1"],
                                                  ["1 "], ["1.0"], ["1_2"], [str(2**63)], [PRIVATE]]),
])
def test_item_persistence_unconfirmed(product, response):
    product.client.insert.return_value = response
    _reject(product)
    assert product.client.insert.call_count == 1


@pytest.mark.parametrize("dynamic,meta", [(False, False), (True, False), (True, True)])
def test_item_persistence_existing(product, dynamic, meta):
    p = product
    schema = p.client.describe_collection.return_value
    schema["enable_dynamic_field"] = dynamic
    if meta:
        schema["fields"].append(dict(name="$meta", type=DataType.JSON, params={}, is_dynamic=True))
    schema["fields"].reverse()
    for field in schema["fields"]:
        field["type"] = int(field["type"])
    observed = []

    def insert(**kwargs):
        observed.append(deepcopy(p.state))
        return {"insert_count": 1, "ids": [MAX_ID]}

    p.client.insert.side_effect = insert
    _accept(p)
    assert observed == [p.before]
    p.encoder.encode_documents.assert_called_once_with([ITEM])
    p.client.describe_collection.assert_called_once()
    p.client.create_collection.assert_not_called()
    p.client.insert.assert_called_once_with(collection_name=NAME, data=[
        dict(item_name=ITEM, file_title=FILE, dense_vector=np.eye(1, 1024)[0].tolist(),
             sparse_vector={27: .6, 8: .8})])


class _SDK:
    """调用客户端原有方法，但只把请求发往内存中的协议替身。"""
    create_schema = MilvusClient.create_schema
    prepare_index_params = MilvusClient.prepare_index_params
    describe_collection = MilvusClient.describe_collection

    def __init__(self, key):
        self.key = key
        self.transport = SimpleNamespace(describe_collection=self._describe, insert_rows=self._insert)
        self.events = []

    def _get_connection(self):
        return self.transport

    def _generate_call_context(self, **kwargs):
        return None

    def has_collection(self, collection_name):
        assert collection_name == NAME
        return hasattr(self, "schema")

    def load_collection(self, collection_name):
        assert self.has_collection(collection_name)

    def create_collection(self, collection_name, schema, index_params):
        assert collection_name == NAME and not self.has_collection(collection_name)
        self.events.append("create")
        req = Prepare.create_collection_request(collection_name, schema)
        self.wire = schema_pb2.CollectionSchema.FromString(req.schema)
        self.schema = schema.to_dict()
        self.indexes = {p.field_name: p.get_index_configs() for p in index_params}

    def _describe(self, collection_name, **kwargs):
        assert collection_name == NAME
        self.events.append("describe")
        for i, field in enumerate(self.wire.fields, 100):
            field.fieldID = i
        response = milvus_pb2.DescribeCollectionResponse(schema=self.wire, collectionID=42)
        return CollectionSchema(raw=milvus_pb2.DescribeCollectionResponse.FromString(
            response.SerializeToString())).dict()

    def insert(self, **kwargs):
        self.receipt = MilvusClient.insert(self, **kwargs)
        return self.receipt

    def _insert(self, collection_name, data, *, partition_name, **kwargs):
        self.events.append("insert")
        req = Prepare.row_insert_param(collection_name, data, partition_name, self.schema["fields"],
                                       enable_dynamic=self.wire.enable_dynamic_field)
        self.row = milvus_pb2.InsertRequest.FromString(req.SerializeToString())
        reply = milvus_pb2.MutationResult(insert_cnt=self.row.num_rows)
        if isinstance(self.key, str):
            reply.IDs.str_id.data.append(self.key)
        else:
            reply.IDs.int_id.data.append(self.key)
        return MutationResult(milvus_pb2.MutationResult.FromString(reply.SerializeToString()))


@pytest.mark.parametrize("key", ["0", str(2**53 + 1), MAX_ID, 7, "007", str(2**63)])
def test_item_persistence_sdk(product, key):
    """TEST-311 / SC-311 验证 VARCHAR 自动主键的实际 SDK 编解码及错误类型。"""
    client = _SDK(key)
    product.connect.return_value = client
    if key in ("0", str(2**53 + 1), MAX_ID):
        _accept(product)
    else:
        _reject(product)
    assert client.events == ["create", "describe", "insert"]
    assert isinstance(client.receipt, OmitZeroDict)
    assert client.receipt["insert_count"] == 1 and list(client.receipt["ids"]) == [key]
    assert not client.wire.enable_dynamic_field
    fields = {f.name: f for f in client.wire.fields}
    assert len(fields) == len(client.wire.fields) == 5
    assert [f.name for f in client.wire.fields if f.is_primary_key or f.autoID] == ["pk"]
    assert fields["pk"].autoID and fields["pk"].is_primary_key
    for f in _schema()["fields"]:
        column = fields[f["name"]]
        assert column.data_type == f["type"]
        assert {p.key: int(p.value) for p in column.type_params} == f["params"]
    assert client.indexes == {
        "dense_vector": {"index_type": "AUTOINDEX", "metric_type": "IP"},
        "sparse_vector": {"index_type": "SPARSE_INVERTED_INDEX", "metric_type": "IP"},
    }
    assert client.row.num_rows == 1 and client.row.collection_name == NAME
    columns = {f.field_name: f for f in client.row.fields_data}
    assert len(client.row.fields_data) == 4 and columns.keys() == fields.keys() - {"pk"}
    assert list(columns["item_name"].scalars.string_data.data) == [ITEM]
    assert list(columns["file_title"].scalars.string_data.data) == [FILE]
    dense = columns["dense_vector"].vectors
    assert dense.dim == 1024 and list(dense.float_vector.data) == np.eye(1, 1024)[0].tolist()
    sparse, = columns["sparse_vector"].vectors.sparse_float_vector.contents
    assert dict(iter_unpack("<If", sparse)) == pytest.approx({27: .6, 8: .8})
