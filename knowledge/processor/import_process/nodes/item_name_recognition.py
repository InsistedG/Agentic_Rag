"""
商品名称识别节点

从文档切片中调用 LLM 识别商品/产品名称，
使用 BGE-M3 生成混合嵌入（稠密 + 稀疏向量），
持久化到 Milvus 向量数据库，回填 item_name 到 state 和 chunks。
"""

import json
import unicodedata
from typing import List, Tuple

from langchain_core.messages import SystemMessage, HumanMessage
from pymilvus import DataType

from knowledge.processor.import_process.base import BaseNode, setup_logging
from knowledge.processor.import_process.state import ImportGraphState
from knowledge.processor.import_process.config import get_config
from knowledge.processor.import_process.exceptions import EmbeddingError, LLMError, MilvusError, ValidationError
from knowledge.processor.import_process.nodes.import_milvus import _component, _receipt_ids
from knowledge.processor.import_process.nodes.writers.milvus_entity_writer import _nonzero, _sparse_rows, _values

from knowledge.tools.llm_utils import get_llm_client
from knowledge.tools.embedding_utils import get_bge_m3_model
from knowledge.tools.milvus_utils import get_milvus_client
from knowledge.tools.model_response import final_text

# BGE-M3 输出的稠密向量维度
BGE_M3_DIM = 1024

_FIELDS = {"title", "content", "file_title"}


def _valid_text(value: str, *, required=False) -> bool:
    if type(value) is not str or (required and not value.strip()):
        return False
    try:
        return len(value.encode("utf-8")) <= 65535
    except UnicodeEncodeError:
        return False


def _product_name(raw: str) -> str:
    """只验证单个名称的格式，不用文件名猜测型号。"""
    if type(raw) is not str:
        raise ValueError("invalid_response")
    value = raw.strip()
    if value.startswith('"'):
        # JSON 字符串先解码，避免把转义的换行、空白当成商品名。
        value = json.loads(value).strip()
    elif value.startswith(("'", "“", "‘")):
        end = {"'": "'", "“": "”", "‘": "’"}[value[0]]
        if len(value) < 2 or not value.endswith(end) or end in value[1:-1]:
            raise ValueError("invalid_quotes")
        value = value[1:-1].strip()
    if (not _valid_text(value, required=True)
            or value[0] in "\"'“‘[{`" or value[-1] in "”’"
            or value.casefold() in {"null", "none", "false", "true", "未知", "无法识别", "无法识别商品名称", "n/a"}
            or any(unicodedata.category(c) in {"Cc", "Cf", "Zl", "Zp"} for c in value)):
        raise ValueError("invalid_name")
    return value


def _matches_collection(description, name: str) -> bool:
    """兼容原有商品集合与 SDK 自动生成的动态列，主键类型与切片不同。"""
    expected = {
        "pk": (DataType.VARCHAR, {"max_length": 100}),
        "file_title": (DataType.VARCHAR, {"max_length": 65535}),
        "item_name": (DataType.VARCHAR, {"max_length": 65535}),
        "dense_vector": (DataType.FLOAT_VECTOR, {"dim": BGE_M3_DIM}),
        "sparse_vector": (DataType.SPARSE_FLOAT_VECTOR, {}),
    }
    if (not isinstance(description, dict) or description.get("collection_name") != name
            or description.get("auto_id") is not True or type(description.get("enable_dynamic_field")) is not bool
            or description.get("functions", []) != [] or type(description.get("fields")) is not list):
        return False
    seen = set()
    for field in description["fields"]:
        key = field["name"]
        dynamic = key == "$meta" and description["enable_dynamic_field"]
        if key in seen or (key not in expected and not dynamic):
            return False
        dtype, params = (DataType.JSON, {}) if dynamic else expected[key]
        if (type(field["type"]) not in (int, DataType) or field["type"] != dtype
                or field.get("is_dynamic", False) is not dynamic
                or field.get("is_primary", False) is not (key == "pk")
                or field.get("auto_id", False) is not (key == "pk")
                or any(field.get(flag, False) is not False for flag in (
                    "nullable", "is_partition_key", "is_clustering_key", "is_function_output"))
                or field["params"] != params or any(type(v) is not int for v in field["params"].values())):
            return False
        seen.add(key)
    return expected.keys() <= seen


class ItemNameRecognitionNode(BaseNode):
    """核对整批来源，识别并按配置写入商品，最后回填给切片编码节点。"""

    name = "item_name_recognition"

    # ------------------------------------------------------------------ #
    #                           主流程                                     #
    # ------------------------------------------------------------------ #

    def process(self, state: ImportGraphState) -> ImportGraphState:
        config = get_config()

        # Step 1: 验证输入
        file_title, chunks = self._validate_inputs(state)

        # Step 2: 构造识别上下文
        if type(config.item_name_chunk_k) is not int or config.item_name_chunk_k < 1:
            raise ValidationError("商品识别窗口无效", node_name=self.name)
        context = self._build_context(chunks, config.item_name_chunk_k)

        # Step 3: 调用 LLM 识别
        item_name = self._recognize_item_name(file_title, context, config)

        collection = config.item_name_collection
        if type(collection) is not str or collection != collection.strip():
            raise ValidationError("商品集合配置无效", node_name=self.name)
        if collection:
            if not _valid_text(config.milvus_url, required=True):
                raise ValidationError("商品库连接配置不完整", node_name=self.name)
            dense, sparse = self._generate_vectors(item_name)
            self._save_to_milvus(collection, {
                "file_title": file_title, "item_name": item_name,
                "dense_vector": dense, "sparse_vector": sparse,
            })

        # 只有本次核对的副本交给后继。失败时原状态不获得推测的商品名。
        self._backfill_item_name(state, chunks, item_name)
        return state

    @staticmethod
    def _backfill_item_name(state: ImportGraphState, chunks: list[dict], item_name: str) -> None:
        for chunk in chunks:
            chunk["item_name"] = item_name
        state.update(item_name=item_name, chunks=chunks)

    # ------------------------------------------------------------------ #
    #                       Step 1: 验证输入                               #
    # ------------------------------------------------------------------ #

    def _validate_inputs(
        self, state: ImportGraphState
    ) -> Tuple[str, List[dict]]:
        self.log_step("step_1", "验证输入")

        file_title = state.get("file_title", "")
        chunks = state.get("chunks", [])

        if not _valid_text(file_title, required=True) or state.get("item_name", "") != "":
            raise ValidationError("文件或商品归属无效", node_name=self.name)

        if type(chunks) is not list or not chunks:
            raise ValidationError(
                "chunks 为空或无效，请确认 document_split 节点已执行",
                node_name=self.name,
            )

        # 模型只读前 K 片，但所有片都会获得同一归属。先检查末片，再冻结本次输入。
        seen, rows = set(), []
        for chunk in chunks:
            if type(chunk) is not dict or id(chunk) in seen:
                raise ValidationError("分块记录无效或重复", node_name=self.name)
            seen.add(id(chunk))
            row = chunk.copy()
            part = row.get("part", 0)
            if (not _FIELDS <= row.keys() <= _FIELDS | {"parent_title", "part"}
                    or type(row["file_title"]) is not str or row["file_title"] != file_title
                    or not _valid_text(row["content"], required=True)
                    or not _valid_text(row["title"]) or not _valid_text(row.get("parent_title", ""))
                    or type(part) is not int or not -128 <= part <= 127):
                raise ValidationError("分块内容或文件来源无效", node_name=self.name)
            rows.append(row)
        return file_title, rows

    # ------------------------------------------------------------------ #
    #                    Step 2: 构造识别上下文                              #
    # ------------------------------------------------------------------ #

    def _build_context(
        self, chunks: List[dict], k: int, max_chars: int = 2500
    ) -> str:
        self.log_step("step_2", "构造识别上下文")

        parts = []
        total = 0

        for i, chunk in enumerate(chunks[:k]):
            if not isinstance(chunk, dict):
                continue

            title = (chunk.get("title") or "").strip()
            content = (chunk.get("content") or "").strip()

            if not (title or content):
                continue

            # 截断过长内容，保留首部关键信息
            if len(content) > 800:
                content = content[:800] + "..."

            piece = f"【切片{i + 1}】\n标题：{title}\n内容：{content}"
            parts.append(piece)
            total += len(piece)

            if total >= max_chars:
                break

        context = "\n\n".join(parts)[:max_chars]
        self.logger.debug(f"构造上下文长度: {len(context)} 字符")
        return context

    # ------------------------------------------------------------------ #
    #                   Step 3: 调用 LLM 识别                              #
    # ------------------------------------------------------------------ #

    def _recognize_item_name(
        self, file_title: str, context: str, config
    ) -> str:
        self.log_step("step_3", "调用 LLM 识别")

        prompt = f"""请从以下信息中识别出商品名称与型号：
文件名：{file_title}

正文切片（用于辅助识别）：
{context}

要求：
1. 返回内容为字符串形式，最好是带品牌、型号和名称的完整商品名称。比如：苏伯尓5000W大功率电磁炉；
2. 返回结果应该只包含商品名称，不要添加任何解释或其他内容；
3. 如果无法识别商品名称，请返回空字符串。"""

        try:
            llm = get_llm_client(model=config.item_model, json_mode=False)
            resp = llm.invoke([
                SystemMessage(content="你是商品识别专家，只输出字符串。"),
                HumanMessage(content=prompt),
            ])

            return _product_name(final_text(resp, limit=6 * 65535 + 2, allow_legacy=True))
        except Exception:
            raise LLMError("商品名称未确认，请核对识别结果与资料归属", node_name=self.name) from None

    # ------------------------------------------------------------------ #
    #                  商品向量准备与单行写入确认
    # ------------------------------------------------------------------ #

    def _generate_vectors(self, item_name: str) -> tuple[list[float], dict]:
        try:
            vectors = get_bge_m3_model().encode_documents([item_name])
            row, = vectors["dense"]
            dense = _values(row)
            sparse, = _sparse_rows(vectors["sparse"], 1)
            if (type(dense) is not list or len(dense) != BGE_M3_DIM or not all(map(_component, dense))
                    or not _nonzero(dense) or not _nonzero(sparse.values())):
                raise ValueError("invalid_vector")
            return dense, sparse
        except Exception:
            raise EmbeddingError("商品向量准备失败，请核对编码结果", node_name=self.name) from None

    def _save_to_milvus(self, collection_name: str, row: dict) -> None:
        try:
            client = get_milvus_client()
            exists = client.has_collection(collection_name=collection_name)
            if exists is False:
                self._create_item_name_collection(client, collection_name)
            elif exists is not True:
                raise ValueError("unknown_collection")
            description = client.describe_collection(collection_name=collection_name)
            if not _matches_collection(description, collection_name):
                raise ValueError("unexpected_schema")
        except Exception:
            raise MilvusError("商品集合未确认，请核对连接与字段", node_name=self.name) from None

        try:
            receipt = client.insert(collection_name=collection_name, data=[row])
            # VARCHAR 自动主键应为服务端创建的十进制字符串，不能误收 INT64 切片回执。
            key, = _receipt_ids(receipt, 1)
            if type(receipt["ids"][0]) is not str or key.startswith("-"):
                raise ValueError("invalid_product_key")
        except Exception:
            raise MilvusError("商品写入未确认，请先核对存储状态", node_name=self.name) from None

    def _create_item_name_collection(self, client, collection_name: str):
        """创建 item_name 集合的 Schema 和索引"""
        schema = client.create_schema(enable_dynamic_field=False)
        schema.add_field(
            field_name="pk", datatype=DataType.VARCHAR,
            is_primary=True, auto_id=True, max_length=100,
        )
        schema.add_field(
            field_name="file_title", datatype=DataType.VARCHAR,
            max_length=65535,
        )
        schema.add_field(
            field_name="item_name", datatype=DataType.VARCHAR,
            max_length=65535,
        )
        schema.add_field(
            field_name="dense_vector", datatype=DataType.FLOAT_VECTOR,
            dim=BGE_M3_DIM,
        )
        schema.add_field(
            field_name="sparse_vector",
            datatype=DataType.SPARSE_FLOAT_VECTOR,
        )

        # 索引配置
        index_params = client.prepare_index_params()
        index_params.add_index(
            field_name="dense_vector",
            index_name="dense_vector_index",
            index_type="AUTOINDEX",
            metric_type="IP",
        )
        index_params.add_index(
            field_name="sparse_vector",
            index_name="sparse_inverted_index",
            index_type="SPARSE_INVERTED_INDEX",
            metric_type="IP",
        )

        client.create_collection(
            collection_name=collection_name,
            schema=schema,
            index_params=index_params,
        )
        self.logger.info("商品集合创建完成")


if __name__ == "__main__":
    # 本地自测不读取历史资料，也不向模型或存储发起请求。
    setup_logging()
    assert _product_name('"D2 扩展坞"') == "D2 扩展坞"
    try:
        _product_name("")
    except ValueError:
        print("已拒绝空识别结果")
    else:
        raise AssertionError("空识别结果未被拒绝")
