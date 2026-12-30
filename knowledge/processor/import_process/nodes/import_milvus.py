"""
Milvus 向量导入节点

将向量化后的切片数据批量导入 Milvus，自动创建集合和索引，
并将 Milvus 生成的 chunk_id 回填到业务数据中。
"""

import json
import os
from collections.abc import Sequence
from typing import List, Dict

from pymilvus import DataType

from knowledge.processor.import_process.base import BaseNode, setup_logging
from knowledge.processor.import_process.state import ImportGraphState
from knowledge.processor.import_process.config import get_config
from knowledge.processor.import_process.exceptions import MilvusError
from knowledge.tools.milvus_utils import get_milvus_client


_FLOAT32_MAX = float.fromhex("0x1.fffffep127")
_TEXT_FIELDS = ("content", "file_title", "item_name", "title", "parent_title")
_ROW_FIELDS = frozenset((*_TEXT_FIELDS, "part", "dense_vector", "sparse_vector"))


def _component(value):
    # 归一化的稀疏权重可为 numpy.float64，布尔值不能当作向量分量。
    return (type(value) is int or isinstance(value, float)) and -_FLOAT32_MAX <= value <= _FLOAT32_MAX


def _valid_row(row, dim):
    if type(row) is not dict or row.keys() != _ROW_FIELDS:
        return False
    for name in _TEXT_FIELDS:
        text = row.get(name)
        if type(text) is not str or (name in ("content", "file_title", "item_name") and not text.strip()):
            return False
        try:
            if len(text.encode("utf-8")) > 65535:
                return False
        except UnicodeEncodeError:
            return False
    part = row.get("part")
    dense, sparse = row.get("dense_vector"), row.get("sparse_vector")
    return (type(part) is int and -128 <= part <= 127
            and type(dense) is list and len(dense) > 0 and (dim is None or len(dense) == dim)
            and all(map(_component, dense))
            and type(sparse) is dict and len(sparse) > 0
            and all(type(k) is int and 0 <= k < 2**32 - 1 and _component(v) and v >= 0
                    for k, v in sparse.items()))


def _receipt_ids(result, count):
    """按行表顺序收齐主键后再回填。PyMilvus 的 ids 可能是 Protobuf 序列。"""
    if not isinstance(result, dict) or type(result.get("insert_count")) is not int or result["insert_count"] != count:
        raise ValueError("invalid_insert_count")
    raw = result.get("ids")
    if (not isinstance(raw, Sequence) or isinstance(raw, (str, bytes, bytearray, memoryview))
            or len(raw) != count):
        raise ValueError("invalid_insert_ids")
    ids = []
    for value in raw:
        if type(value) is int:
            number = value
        elif type(value) is str and 1 <= len(value) <= 20 and value.isascii():
            number = int(value)
            if str(number) != value:
                raise ValueError("invalid_insert_id")
        else:
            raise ValueError("invalid_insert_id")
        if not -(2**63) <= number < 2**63:
            raise ValueError("invalid_insert_id")
        ids.append(str(number))
    if len(ids) != count or len(set(ids)) != count:
        raise ValueError("incomplete_insert_ids")
    return ids


class ImportMilvusNode(BaseNode):
    """
    Milvus 向量导入节点

    处理流程：
    1. 校验 chunks（非空 + 含向量）
    2. 连接 Milvus
    3. 集合不存在则自动创建（Schema + 索引）
    4. 批量插入数据
    5. 回填 chunk_id 到每个 chunk
    6. 写回 state
    """

    name = "import_milvus"

    # ================================================================== #
    #                           主流程                                     #
    # ================================================================== #

    def process(self, state: ImportGraphState) -> ImportGraphState:
        config = get_config()
        chunks = state.get("chunks", [])

        # Step 1: 校验
        if type(chunks) is list and not chunks:
            self.logger.warning("chunks 为空，跳过导入")
            return state

        vector_dim = self._get_vector_dim(chunks)
        for field in ("item_name", "file_title"):
            owner = state.get(field, "")
            if type(owner) is not str or (owner and any(row[field] != owner for row in chunks)):
                raise MilvusError("切片来源与本次导入不一致，请核对商品和文件", node_name=self.name)
        total = len(chunks)
        self.log_step("step_1", f"准备导入 {total} 条数据，向量维度: {vector_dim}")

        # Step 2-5: 连接 → 建集合 → 插入 → 回填
        try:
            client = get_milvus_client()
            collection_name = config.chunks_collection

            if not client.has_collection(collection_name=collection_name):
                self.log_step("step_2", f"创建集合: {collection_name}")
                self._create_collection(client, collection_name, vector_dim)
        except Exception:
            # 任务服务会展示异常文本，不能带出连接详情和原文。
            raise MilvusError("切片库初始化失败，请核对连接和集合状态", node_name=self.name) from None

        self.log_step("step_3", "执行插入")
        self._insert_and_backfill_ids(client, collection_name, chunks)

        # Step 6: 写回 state
        state["chunks"] = chunks
        self.logger.info(f"导入完成，{total} 条数据已写入集合 {collection_name}")
        return state

    # ================================================================== #
    #                     2. 集合创建                                      #
    # ================================================================== #

    def _create_collection(
        self, client, collection_name: str, vector_dim: int
    ):
        """创建 Milvus 集合（Schema + 双向量索引）。"""
        schema = self._build_schema(client, vector_dim)
        index_params = self._build_index_params(client)

        client.create_collection(
            collection_name=collection_name,
            schema=schema,
            index_params=index_params,
        )
        self.logger.info(f"集合 {collection_name} 创建完成")

    def _build_schema(self, client, vector_dim: int):
        """构建集合 Schema（1 主键 + 6 标量 + 2 向量）。"""
        schema = client.create_schema(enable_dynamic_fields=True)

        # 主键（INT64 自增）
        schema.add_field(
            field_name="chunk_id",
            datatype=DataType.INT64,
            is_primary=True,
            auto_id=True,
        )
        # 标量字段
        schema.add_field(field_name="content", datatype=DataType.VARCHAR, max_length=65535)
        schema.add_field(field_name="title", datatype=DataType.VARCHAR, max_length=65535)
        schema.add_field(field_name="parent_title", datatype=DataType.VARCHAR, max_length=65535)
        schema.add_field(field_name="part", datatype=DataType.INT8)
        schema.add_field(field_name="file_title", datatype=DataType.VARCHAR, max_length=65535)
        schema.add_field(field_name="item_name", datatype=DataType.VARCHAR, max_length=65535)

        # 向量字段
        schema.add_field(field_name="sparse_vector", datatype=DataType.SPARSE_FLOAT_VECTOR)
        schema.add_field(field_name="dense_vector", datatype=DataType.FLOAT_VECTOR, dim=vector_dim)

        return schema

    def _build_index_params(self, client):
        """构建双向量索引（稠密 AUTOINDEX + 稀疏倒排索引）。"""
        index_params = client.prepare_index_params()

        # 稠密向量：自动选择最优算法
        index_params.add_index(
            field_name="dense_vector",
            index_name="dense_vector_index",
            index_type="AUTOINDEX",
            metric_type="IP",
        )
        # 稀疏向量：倒排索引 + DAAT_MAXSCORE 动态剪枝
        index_params.add_index(
            field_name="sparse_vector",
            index_name="sparse_inverted_index",
            index_type="SPARSE_INVERTED_INDEX",
            metric_type="IP",
            params={"inverted_index_algo": "DAAT_MAXSCORE"},
        )

        return index_params

    # ================================================================== #
    #                  3. 数据插入与 chunk_id 回填                         #
    # ================================================================== #

    @staticmethod
    def _get_vector_dim(chunks: List[Dict]) -> int:
        if type(chunks) is not list or not chunks:
            raise MilvusError("切片批次格式不正确", node_name="import_milvus")
        seen = set()
        dim = None
        for index, row in enumerate(chunks, 1):
            if id(row) in seen or not _valid_row(row, dim):
                raise MilvusError(f"第 {index} 条切片不符合入库要求，请核对来源与向量",
                                  node_name="import_milvus")
            seen.add(id(row))
            dim = len(row["dense_vector"])
        return dim

    def _insert_and_backfill_ids(
        self, client, collection_name: str, chunks: List[Dict]
    ):
        """批量插入并回填 Milvus 自动生成的 chunk_id。"""
        try:
            result = client.insert(collection_name=collection_name, data=[row.copy() for row in chunks])
            inserted_ids = _receipt_ids(result, len(chunks))
        except Exception:
            # 远端可能已经写入。不得自动重试或让下游图谱使用后备标识。
            raise MilvusError("切片写入结果未确认，已停止建图。请先核对入库情况，避免重复导入",
                              node_name=self.name) from None
        for chunk, chunk_id in zip(chunks, inserted_ids, strict=True):
            chunk["chunk_id"] = chunk_id
        self.logger.info(f"已核对并回填 {len(inserted_ids)} 个 chunk_id")


# ================================================================== #
#                              测试                                   #
# ================================================================== #

if __name__ == "__main__":
    setup_logging()
    node = ImportMilvusNode()

    # 模拟向量化后的 chunks
    mock_chunks = [
        {
            "content": "测试内容",
            "title": "测试标题",
            "parent_title": "root",
            "part": 0,
            "file_title": "test.pdf",
            "item_name": "测试商品",
            "dense_vector": [0.1] * 1024,
            "sparse_vector": {1: 0.5, 2: 0.3},
        }
    ]

    try:
        result = node.process({"chunks": mock_chunks})
        chunks_out = result.get("chunks", [])
        print(f"\n导入完成，{len(chunks_out)} 条数据")
        for c in chunks_out:
            print(f"  chunk_id: {c.get('chunk_id', '未回填')}")
            print(f"  title: {c.get('title', '')}")
    except Exception as e:
        print(f"测试失败: {e}")
