"""Milvus 实体向量。先为整份手册准备数据，再由图谱节点安排商品范围的更新。"""
from contextlib import nullcontext

from pymilvus import DataType

from knowledge.processor.import_process.exceptions import MilvusError
from knowledge.processor.import_process.nodes.import_milvus import _component, _receipt_ids
from knowledge.tools.embedding_utils import get_bge_m3_model
from knowledge.tools.normalize_sparse_vector import normalize_sparse_vector


def _text(value):
    return type(value) is str and bool(value.strip()) and len(value.encode("utf-8")) <= 65535


def _source(chunk_id):
    # 同上游切片回执使用规范十进制字符串，禁止哈希或浮点数替代。
    if type(chunk_id) is not str or not 1 <= len(chunk_id) <= 20 or not chunk_id.isascii():
        return False
    number = int(chunk_id)
    return -(2**63) <= number < 2**63 and str(number) == chunk_id


def _nonzero(values):
    # 存储使用 IEEE 754 float32。最小次正规数的一半及以下会舍入到零。
    return any(abs(v) > 2**-150 for v in values)


def _values(values):
    """保留原始类型。ndarray 及单个 numpy 标量均由 tolist 转成 Python 值。"""
    return values.tolist() if hasattr(values, "tolist") else values


def _sparse_rows(matrix, count):
    shape = _values(matrix.shape)
    offsets, indices, data = (_values(v) for v in (matrix.indptr, matrix.indices, matrix.data))
    if (getattr(matrix, "format", "csr") != "csr" or len(shape) != 2
            or any(type(n) is not int for n in shape) or shape[0] != count or not 0 < shape[1] < 2**32
            or len(offsets) != count + 1 or any(type(n) is not int for n in offsets)
            or offsets[0] != 0 or offsets[-1] != len(indices) or len(data) != len(indices)
            or any(type(k) is not int or not 0 <= k < shape[1] for k in indices)
            or any(not _component(v) or v < 0 for v in data)):
        raise ValueError("invalid_csr")
    for start, end in zip(offsets, offsets[1:]):
        values = dict(zip(indices[start:end], data[start:end], strict=True))
        if end <= start or len(values) != end - start or not any(values.values()):
            raise ValueError("invalid_sparse_row")
        yield normalize_sparse_vector(values)


def _validate_rows(records):
    """一次写入只允许同一原片，避免清理后才发现行不完整或来源混杂。"""
    if type(records) is not list or not records:
        raise ValueError("empty_records")
    first = records[0]
    source = first["source_chunk_id"], first["item_name"], first["context"]
    if not _source(source[0]) or not _text(source[1]) or not _text(source[2]) or len(source[2]) > 200:
        raise ValueError("invalid_source")
    seen = set()
    fields = {"source_chunk_id", "item_name", "context", "entity_name", "dense_vector", "sparse_vector"}
    for row in records:
        name = row["entity_name"]
        dense, sparse = row["dense_vector"], row["sparse_vector"]
        if (type(row) is not dict or row.keys() != fields
                or (row["source_chunk_id"], row["item_name"], row["context"]) != source
                or not _text(name) or name in seen
                or type(dense) is not list or len(dense) != 1024 or not all(map(_component, dense))
                or not _nonzero(dense) or type(sparse) is not dict or not _nonzero(sparse.values())
                or any(type(k) is not int or not 0 <= k < 2**32 - 1 or not _component(v) or v < 0
                       for k, v in sparse.items())):
            raise ValueError("invalid_entity_row")
        seen.add(name)


def _valid_target(description, collection_name):
    """匹配 SDK describe_collection 的字段，允许独立元数据和可选的系统动态列。"""
    if (not isinstance(description, dict) or description.get("collection_name") != collection_name
            or description.get("auto_id") is not True or description.get("enable_dynamic_field") is not True
            or description.get("functions", []) != [] or type(description.get("fields")) is not list):
        return False
    expected = {
        "pk": DataType.INT64, "dense_vector": DataType.FLOAT_VECTOR,
        "sparse_vector": DataType.SPARSE_FLOAT_VECTOR, "entity_name": DataType.VARCHAR,
        "source_chunk_id": DataType.VARCHAR, "item_name": DataType.VARCHAR, "context": DataType.VARCHAR,
    }
    seen = set()
    for field in description["fields"]:
        name = field["name"]
        dynamic = name == "$meta"
        dtype = DataType.JSON if dynamic else expected.get(name)
        params = field["params"]
        if (name in seen or dtype is None or type(field["type"]) not in (int, DataType)
                or field["type"] != dtype or not isinstance(params, dict)
                or field.get("is_dynamic", False) is not dynamic
                or field.get("is_primary", False) is not (name == "pk")
                or field.get("auto_id", False) is not (name == "pk")
                or any(field.get(flag, False) is not False for flag in (
                    "nullable", "is_partition_key", "is_clustering_key", "is_function_output"))):
            return False
        for key, required in (("dim", 1024 if dtype == DataType.FLOAT_VECTOR else None),
                              ("max_length", 65535 if dtype == DataType.VARCHAR else None)):
            if required is None:
                if key in params:
                    return False
            elif type(params.get(key)) is not int or params[key] != required:
                return False
        seen.add(name)
    return expected.keys() <= seen


class MilvusEntityWriter:
    """对外只报告失败阶段，不记录商品、片段、表达式和底层异常。"""

    def __init__(self, collection_name: str):
        self.collection_name = collection_name

    def prepare_rows(self, entities, chunk_id, content, item_name, embedding_lock=None) -> list[dict]:
        """仅在本机编码，无存储操作。按名称首次出现的顺序去重。"""
        try:
            if (not _source(chunk_id) or not _text(content) or not _text(item_name)
                    or type(entities) is not list or not entities or any(not _text(e["name"]) for e in entities)):
                raise ValueError("invalid_entities")
            names = list(dict.fromkeys(e["name"] for e in entities))
            with embedding_lock if embedding_lock is not None else nullcontext():
                vectors = get_bge_m3_model().encode_documents(names)
            sparse = _sparse_rows(vectors["sparse"], len(names))
            records = [
                dict(entity_name=name, dense_vector=_values(dense), sparse_vector=weights,
                     source_chunk_id=chunk_id, context=content[:200], item_name=item_name)
                for name, dense, weights in zip(names, vectors["dense"], sparse, strict=True)
            ]
            _validate_rows(records)
            return records
        except Exception:
            raise MilvusError("实体向量准备失败，请核对切片来源与模型输出") from None

    def ensure_ready(self, client) -> None:
        """在替换旧实体以前完成建表及加载。"""
        try:
            self._ensure_collection(client)
            client.load_collection(collection_name=self.collection_name)
        except Exception:
            raise MilvusError("实体集合初始化失败，请核对连接和集合状态") from None

    def verify_target(self, client) -> None:
        """替换前核对实际集合，结构不匹配时保留旧记录，不在此重建。"""
        try:
            target = client.describe_collection(collection_name=self.collection_name)
            if not _valid_target(target, self.collection_name):
                raise ValueError("unexpected_entity_schema")
        except Exception:
            raise MilvusError("实体集合结构未确认，请核对目标集合与字段") from None

    def clear(self, milvus_client, item_name: str) -> None:
        """只按本商品清理。商品名通过 SDK 传为独立字符串参数。"""
        try:
            if not _text(item_name):
                raise ValueError("invalid_item")
            result = milvus_client.delete(collection_name=self.collection_name,
                                          filter="item_name == {item}", filter_params={"item": item_name})
            if not isinstance(result, dict) or type(result.get("delete_count")) is not int or result["delete_count"] < 0:
                raise ValueError("invalid_delete_count")
        except Exception:
            raise MilvusError("实体清理未确认，请先核对存储状态") from None

    def insert_prepared(self, client, records) -> list[str]:
        """只提交已准备的单片行。异常或回执不完整时禁止自动重传。"""
        try:
            _validate_rows(records)
            count = len(records)
            result = client.insert(collection_name=self.collection_name, data=records)
            return _receipt_ids(result, count)
        except Exception:
            raise MilvusError("实体写入未确认，请先核对存储状态") from None

    def insert(self, milvus_client, entities, chunk_id, content, item_name, embedding_lock=None) -> None:
        """保留独立写入入口，不清理现有记录。"""
        records = self.prepare_rows(entities, chunk_id, content, item_name, embedding_lock)
        self.ensure_ready(milvus_client)
        self.insert_prepared(milvus_client, records)

    def _ensure_collection(self, client) -> None:
        """幂等创建实体集合（含 Schema 和双向量索引）。"""
        exists = client.has_collection(self.collection_name)
        if type(exists) is not bool:
            raise ValueError("unknown_collection")
        if exists:
            return

        schema = client.create_schema(enable_dynamic_field=True)
        schema.add_field(field_name="pk",            datatype=DataType.INT64,
                         is_primary=True, auto_id=True)
        schema.add_field(field_name="entity_name",   datatype=DataType.VARCHAR,
                         max_length=65535)
        schema.add_field(field_name="dense_vector",  datatype=DataType.FLOAT_VECTOR,
                         dim=1024)
        schema.add_field(field_name="sparse_vector", datatype=DataType.SPARSE_FLOAT_VECTOR)
        schema.add_field(field_name="source_chunk_id", datatype=DataType.VARCHAR,
                         max_length=65535)
        schema.add_field(field_name="context",       datatype=DataType.VARCHAR,
                         max_length=65535)
        schema.add_field(field_name="item_name",     datatype=DataType.VARCHAR,
                         max_length=65535)

        index_params = client.prepare_index_params()
        index_params.add_index(
            field_name="dense_vector",
            index_name="dense_vector_index",
            index_type="IVF_FLAT",
            metric_type="COSINE",
            params={"nlist": 128},
        )
        index_params.add_index(
            field_name="sparse_vector",
            index_name="sparse_vector_index",
            index_type="SPARSE_INVERTED_INDEX",
            metric_type="IP",
        )

        client.create_collection(
            collection_name=self.collection_name,
            schema=schema,
            index_params=index_params,
        )
