"""TEST-288 / SC-288 仅以合成消息核对 PyMilvus 客户端编解码，无网络或真实索引。"""
from copy import deepcopy
from struct import iter_unpack
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from pymilvus import MilvusClient
from pymilvus.client.abstract import MutationResult
from pymilvus.client.prepare import Prepare
from pymilvus.client.types import OmitZeroDict
from pymilvus.exceptions import DataNotMatchException, ExceptionsMessage
from pymilvus.grpc_gen import milvus_pb2, schema_pb2


NAME = "sdk_receipt_synthetic"
TEXT = ("content", "title", "item_name", "file_title", "parent_title")
BOUNDARIES = (2**53 + 1, -(2**63), 0, 2**63 - 1)


def _project(docs):
    """保留冻结清单，另建符合 BGE 输出结构的合成行。主键只由存储分配。"""
    return [dict(content=d["content"], title=d["title"], item_name=d["item_name"],
                 file_title=d["title"], parent_title="测试章节", part=i,
                 dense_vector=[0.0] * i + [1.0] + [0.0] * (1023 - i), sparse_vector={i + 1: 1.0})
            for i, d in enumerate(docs)]


def _decode(wire):
    """独立读取真实 InsertRequest 的逐列值，不从输入对象回填模拟存储。"""
    size = wire.num_rows
    fields = {f.field_name: f for f in wire.fields_data}
    assert len(fields) == len(wire.fields_data) == 8
    assert "chunk_id" not in fields and wire.collection_name == NAME
    columns = {key: fields[key].scalars.string_data.data for key in TEXT}
    columns["part"] = fields["part"].scalars.int_data.data
    assert all(len(col) == size for col in columns.values())
    dense = fields["dense_vector"].vectors
    sparse = fields["sparse_vector"].vectors.sparse_float_vector.contents
    assert dense.dim == 1024 and len(dense.float_vector.data) == size * dense.dim
    assert len(sparse) == size
    for i in range(size):
        row = {k: col[i] for k, col in columns.items()}
        row["dense_vector"] = dense.float_vector.data[i * dense.dim:(i + 1) * dense.dim]
        row["sparse_vector"] = dict(iter_unpack("<If", sparse[i]))
        yield row


class _Collection:
    """只复用客户端的公开方法，跳过真实构造函数和传输层。"""
    create_schema = MilvusClient.create_schema
    prepare_index_params = MilvusClient.prepare_index_params

    def __init__(self):
        self.schema = None
        self.rows = {}
        self.attempts = 0
        self.fault = None
        self.receipt = None

    def has_collection(self, collection_name):
        assert collection_name == NAME
        return self.schema is not None

    def create_collection(self, collection_name, schema, index_params):
        assert collection_name == NAME and self.schema is None
        request = Prepare.create_collection_request(collection_name, schema)
        self.wire_schema = schema_pb2.CollectionSchema.FromString(request.schema)
        self.schema = schema.to_dict()
        self.indexes = {p.field_name: p.get_index_configs() for p in index_params}

    def insert(self, **kwargs):
        self.receipt = MilvusClient.insert(self, **kwargs)
        return self.receipt

    def _get_connection(self):
        return self

    def _generate_call_context(self):
        return None

    def insert_rows(self, collection_name, data, *, partition_name, timeout, context):
        self.attempts += 1
        assert collection_name == NAME and context is None
        request = Prepare.row_insert_param(collection_name, data, partition_name, self.schema["fields"])
        wire = milvus_pb2.InsertRequest.FromString(request.SerializeToString())
        keys = []
        for row in _decode(wire):
            i = len(self.rows)
            key = BOUNDARIES[i] if i < len(BOUNDARIES) else 2**53 + i
            self.rows[key] = row
            keys.append(key)
            if self.fault == "partial":
                raise ConnectionError("SYNTH_LOST")
        if self.fault == "lost":
            raise TimeoutError("SYNTH_LOST")
        if self.fault == "duplicate":
            keys[-1] = keys[0]
        if self.fault == "short":
            keys.pop()
        reply = milvus_pb2.MutationResult(insert_cnt=wire.num_rows)
        if self.fault == "count":
            reply.insert_cnt -= 1
        reply.IDs.int_id.data.extend(keys)
        return MutationResult(milvus_pb2.MutationResult.FromString(reply.SerializeToString()))


@pytest.fixture
def sdk(isolated, monkeypatch):
    import dotenv
    monkeypatch.setattr(dotenv, "load_dotenv", lambda *args, **kwargs: False)
    from knowledge.processor.import_process.nodes import import_milvus
    from knowledge.test.query.bge_cases import corpus

    store = _Collection()
    store.connect = Mock(return_value=store)
    config = SimpleNamespace(chunks_collection=NAME)
    monkeypatch.setattr(import_milvus, "get_config", lambda: config)
    monkeypatch.setattr(import_milvus, "get_milvus_client", store.connect)
    return import_milvus.ImportMilvusNode(config), store, corpus(), import_milvus.MilvusError


def test_import_chunk_sdk_duplicate(sdk):
    """TEST-288 / SC-288 模拟响应损坏，两条已落库记录不能被同一个主键覆盖。"""
    node, store, docs, error = sdk
    batch = _project(docs[:2])
    store.fault = "duplicate"
    with pytest.raises(error):
        node({"chunks": batch})
    assert len(store.rows) == 2 and store.attempts == 1
    assert all("chunk_id" not in d for d in batch)


def test_import_chunk_sdk_corpus(sdk):
    """TEST-288 / SC-288 核对冻结原片之外的写入投影、实传列、索引参数及主键顺序。"""
    node, store, docs, _ = sdk
    frozen = deepcopy(docs)
    batch = _project(docs)
    expected = deepcopy(batch)
    assert not store.rows and len(batch) == 45
    assert node({"chunks": batch})["chunks"] == batch
    assert docs == frozen and store.attempts == 1
    assert isinstance(store.receipt, OmitZeroDict)
    assert list(store.receipt["ids"]) == list(store.rows)
    assert list(store.rows.values()) == expected
    keys = [d["chunk_id"] for d in batch]
    assert keys == list(map(str, store.rows)) and tuple(keys[:4]) == tuple(map(str, BOUNDARIES))
    assert set(keys).isdisjoint(d["chunk_id"] for d in frozen)
    schema = store.wire_schema
    fields = {f.name: f for f in schema.fields}
    assert schema.name == NAME and len(schema.fields) == len(fields) == 9
    assert [f.name for f in schema.fields if f.is_primary_key or f.autoID] == ["chunk_id"]
    pk = fields["chunk_id"]
    assert pk.is_primary_key and pk.autoID and pk.data_type == schema_pb2.Int64
    assert all(fields[k].data_type == schema_pb2.VarChar and not fields[k].nullable for k in TEXT)
    assert all({p.key: p.value for p in fields[k].type_params}["max_length"] == "65535" for k in TEXT)
    assert fields["part"].data_type == schema_pb2.Int8
    assert fields["sparse_vector"].data_type == schema_pb2.SparseFloatVector
    assert fields["dense_vector"].data_type == schema_pb2.FloatVector
    assert {p.key: p.value for p in fields["dense_vector"].type_params}["dim"] == "1024"
    assert store.indexes == {
        "dense_vector": {"index_type": "AUTOINDEX", "metric_type": "IP"},
        "sparse_vector": {"index_type": "SPARSE_INVERTED_INDEX", "metric_type": "IP",
                          "inverted_index_algo": "DAAT_MAXSCORE"},
    }


def test_import_chunk_sdk_edge_columns(sdk):
    """TEST-288 / SC-288 端点上的 UTF-8 长度、INT8 和稀疏维号在 SDK 编解码后仍一一对应。"""
    node, store, docs, _ = sdk
    batch = _project(docs[:2])
    batch[0].update(part=-128, title="字" * 21845, sparse_vector={2**32 - 2: .5, 0: .25})
    batch[1].update(part=127, parent_title="", title="")
    expected = deepcopy(batch)
    node({"chunks": batch})
    assert list(store.rows.values()) == expected
    assert [row["chunk_id"] for row in batch] == list(map(str, BOUNDARIES[:2]))


def test_import_chunk_sdk_missing_file(sdk):
    """TEST-288 / SC-288 客户端可序列化缺列，节点必须在建集合前拒绝。"""
    node, store, docs, error = sdk
    batch = _project(docs)
    for row in batch:
        row["file_title"] = None
    fields = node._build_schema(MilvusClient, 1024).to_dict()["fields"]
    request = Prepare.row_insert_param(NAME, batch, "", fields)
    counts = {f.field_name: len(f.scalars.string_data.data) for f in request.fields_data if f.field_name in TEXT}
    assert request.num_rows == counts["content"] == 45 and counts["file_title"] == 0
    with pytest.raises(error):
        node({"chunks": batch})
    assert store.schema is None and not store.rows and store.attempts == 0
    store.connect.assert_not_called()


def test_import_chunk_sdk_extra_field(sdk):
    """TEST-288 / SC-288 以实际序列化的 Schema 核对动态列策略，额外键不能触发连接。"""
    node, store, docs, error = sdk
    batch = _project(docs[:2])
    batch[-1]["unexpected_column"] = "SYNTH"
    schema = node._build_schema(MilvusClient, 1024)
    request = Prepare.create_collection_request(NAME, schema)
    wire = schema_pb2.CollectionSchema.FromString(request.schema)
    assert not wire.enable_dynamic_field
    with pytest.raises(DataNotMatchException) as exc:
        Prepare.row_insert_param(NAME, batch, "", schema.to_dict()["fields"],
                                 enable_dynamic=wire.enable_dynamic_field)
    assert ExceptionsMessage.InsertUnexpectedField % "unexpected_column" in str(exc.value)
    with pytest.raises(error):
        node({"chunks": batch})
    store.connect.assert_not_called()
    assert store.schema is None and not store.rows and store.attempts == 0


def test_import_chunk_sdk_resubmit(sdk):
    """TEST-288 / SC-288 同型号两份资料各自映射，显式重导为追加，携带旧主键不再提交。"""
    node, store, docs, error = sdk
    first = _project(docs[:2])
    second = _project(docs[2:5])
    for row in second:
        row["file_title"] += "增补"
    repeated = deepcopy(first)
    expected = deepcopy(first + second + repeated)
    assert len({d["item_name"] for d in expected}) == 1 and len({d["file_title"] for d in expected}) == 2
    for batch in (first, second, repeated):
        node({"chunks": batch})
    assert [d["chunk_id"] for d in first + second + repeated] == list(map(str, store.rows))
    with pytest.raises(error):
        node({"chunks": first})
    assert list(store.rows.values()) == expected and store.attempts == 3


@pytest.mark.parametrize("fault,written", [("partial", 1), ("lost", 3), ("short", 3), ("count", 3)])
def test_import_chunk_sdk_uncertain(sdk, fault, written):
    """TEST-288 / SC-288 旧资料应保留，不确定已写几行时禁止自动补写或部分回填。"""
    node, store, docs, error = sdk
    first = _project(docs[:2])
    node({"chunks": first})
    old = deepcopy(store.rows)
    batch = _project(docs[2:5])
    original = deepcopy(batch)
    store.fault = fault
    with pytest.raises(error) as exc:
        node({"chunks": batch})
    assert "SYNTH_LOST" not in str(exc.value)
    assert store.attempts == 2 and batch == original
    assert all(store.rows[key] == row for key, row in old.items())
    assert list(store.rows.values())[len(old):] == original[:written]
