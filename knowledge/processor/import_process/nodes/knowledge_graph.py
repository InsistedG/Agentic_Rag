"""图谱导入。先完成全批来源、抽取、实体向量和连接检查，再按商品更新。"""

import json
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Dict, List, Any, Set

from knowledge.processor.import_process.base import BaseNode
from knowledge.processor.import_process.exceptions import ImportProcessError
from knowledge.processor.import_process.nodes.import_milvus import _receipt_ids
from knowledge.processor.import_process.nodes.writers import neo4j_graph_writer
from knowledge.processor.import_process.state import ImportGraphState

from knowledge.processor.import_process.nodes.writers import (
    MilvusEntityWriter,
    Neo4jGraphWriter,
)

from knowledge.tools.llm_utils import get_llm_client
from knowledge.tools.milvus_utils import get_milvus_client
from knowledge.tools.model_response import checked_content

from langchain_core.messages import SystemMessage, HumanMessage


# 同一进程里的不同图实例也可能重导同一商品。固定锁数量，哈希碰撞只会串行等待。
_UPDATE_LOCKS = tuple(threading.Lock() for _ in range(64))
_EMBEDDING_LOCK = threading.Lock()


def _text(value, *, optional=False):
    return (type(value) is str and (optional or bool(value.strip()))
            and len(value.encode("utf-8")) <= 65535)


def _unique_fields(pairs):
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ValueError("duplicate_field")
    return data


def _invalid_constant(_):
    raise ValueError("invalid_number")


class KnowledgeGraphNode(BaseNode):
    """知识图谱构建节点。

    对每个文本切片执行：LLM 实体/关系提取 → JSON 清洗 → Milvus 写入 → Neo4j 写入。
    任一准备故障均保留旧图，开始写入后的异常须逐库核对。
    依赖 MilvusEntityWriter / Neo4jGraphWriter 处理存储细节。
    """

    name = "knowledge_graph"

    MAX_ENTITY_NAME_LENGTH = 20

    # ================================================================== #
    #                       1. LLM 提取提示词                              #
    # ================================================================== #

    # SYSTEM_PROMPT = """你是知识图谱信息抽取器。给你一段设备操作手册的文本切片，你必须抽取实体与关系，并只输出一个 JSON 对象（不要输出解释、不要 Markdown）。
    #
    # ## 允许的实体类型（label）
    # - Device：设备整体（如"万用表""仪表"）
    # - Part：部件或零件（如"电池后盖""螺母""表笔"）
    # - Operation：操作/功能名称（如"电池安装""电阻测量"），通常对应章节标题
    # - Step：操作步骤，name 用"步骤N-动作短语"格式（如"步骤1-断开表笔"），description 存原文
    # - Warning：警告/注意事项，name 用"警告-核心要点"格式（如"警告-操作前断开电源"），description 存原文
    # - Condition：前置条件或约束（如"电阻小于30Ω"）
    # - Tool：工具（如"螺丝刀"）
    #
    # ## 实体命名规则（非常重要）
    # - name 必须简短，不超过15个字。这是硬性要求。
    # - 禁止将整句原文作为 name。
    # - Step 格式：name="步骤N-动作短语"，description="原文完整步骤"
    # - Warning 格式：name="警告-核心要点"，description="原文完整警告"
    # - 同名同类型的实体只保留一个，不要重复。
    #
    # ## 允许的关系类型（type）
    # - HAS_OPERATION：Device → Operation
    # - HAS_PART：Device → Part
    # - HAS_STEP：Operation → Step
    # - USES_TOOL：Step → Tool
    # - HAS_WARNING：Operation/Step → Warning
    # - NEXT_STEP：Step → Step（按步骤顺序串联）
    # - AFFECTS：Step → Part（该步骤操作了哪个部件）
    # - REQUIRES：Step/Operation → Condition
    #
    # ## 抽取原则
    # - 只抽取文本中明确出现或可直接对应的实体与关系，禁止臆造。
    # - 步骤编号(1/2/3)时：每条作为 Step，并按顺序生成 NEXT_STEP 关系链。
    # - 关系的 head 和 tail 必须使用实体的 name 值（简短名），不要用 description。
    # - 如果无法判断某个关系，不要输出该关系。
    #
    # ## 输出 JSON Schema
    # {
    #   "entities": [
    #     {"name": "简短名称", "label": "类型", "description": "可选，原文内容或补充说明"}
    #   ],
    #   "relations": [
    #     {"head": "头实体name", "tail": "尾实体name", "type": "关系类型"}
    #   ]
    # }"""

    SYSTEM_PROMPT = """你是知识图谱信息抽取器。给你一段设备操作手册的文本切片，你必须抽取实体与关系，并只输出一个 JSON 对象（不要输出解释、不要 Markdown）。

## 允许的实体类型（label）
- Device：设备整体（如"万用表""仪表""计算机"）
- Part：部件或零件（如"电池后盖""螺母""表笔""HDMI接口""触摸板"）
- Operation：操作/功能/设置项（如"电池安装""电阻测量""护眼模式""夜间模式""恢复出厂"）。包括：章节标题中的操作名、文中提到的软件功能/系统设置项、硬件操作动作
- Step：操作步骤，name 用"步骤N-动作短语"格式（如"步骤1-断开表笔"），description 存原文
- Warning：警告/注意事项，name 用"警告-核心要点"格式（如"警告-操作前断开电源"），description 存原文
- Condition：前置条件或约束（如"电阻小于30Ω"）
- Tool：工具/软件（如"螺丝刀""华为电脑管家""扩展坞"）

## 实体命名规则（非常重要）
- name 必须简短，不超过15个字。这是硬性要求。
- 禁止将整句原文作为 name。
- Step 格式：name="步骤N-动作短语"，description="原文完整步骤"
- Warning 格式：name="警告-核心要点"，description="原文完整警告"
- Operation 不能只抽标题——文中明确提到的功能名、设置项（如"护眼模式"、"蓝牙"、"WiFi"）也必须作为 Operation 抽取
- 同名同类型的实体只保留一个，不要重复。

## 允许的关系类型（type）
- HAS_OPERATION：Device → Operation
- HAS_PART：Device → Part
- HAS_STEP：Operation → Step
- USES_TOOL：Step → Tool
- HAS_WARNING：Operation/Step → Warning
- NEXT_STEP：Step → Step（按步骤顺序串联）
- AFFECTS：Step → Part（该步骤操作了哪个部件）
- REQUIRES：Step/Operation → Condition

## 抽取原则
- 只抽取文本中明确出现或可直接对应的实体与关系，禁止臆造。
- 步骤编号(1/2/3)时：每条作为 Step，并按顺序生成 NEXT_STEP 关系链。
- 关系的 head 和 tail 必须使用实体的 name 值（简短名），不要用 description。
- 如果无法判断某个关系，不要输出该关系。
- **重要：软件功能/系统设置项（如"护眼模式""夜间模式""飞行模式""省电模式"等）应该作为 Operation 抽取，不要遗漏。**

## 输出 JSON Schema
{
  "entities": [
    {"name": "简短名称", "label": "类型", "description": "可选，原文内容或补充说明"}
  ],
  "relations": [
    {"head": "头实体name", "tail": "尾实体name", "type": "关系类型"}
  ]
}"""

    ALLOWED_RELATION_TYPES = neo4j_graph_writer.ALLOWED_RELATION_TYPES
    ALLOWED_ENTITY_LABELS = neo4j_graph_writer.ALLOWED_ENTITY_LABELS

    def __init__(self, config=None):
        super().__init__(config)
        entity_collection = self.config.entity_name_collection
        self._milvus_writer = MilvusEntityWriter(entity_collection) if entity_collection else None
        self._neo4j_writer = Neo4jGraphWriter(database=self.config.neo4j_database)
        self._llm_semaphore = threading.Semaphore(2)   # LLM API 最多 2 并发

    # ================================================================== #
    #                        2. 主流程                                     #
    # ================================================================== #

    def process(self, state: ImportGraphState) -> ImportGraphState:
        chunks = state.get("chunks", [])
        if type(chunks) is list and not chunks:
            self.logger.info("空切片列表，跳过图谱更新")
            return state

        try:
            item, rows = self._sources(state, chunks)
            parts, batches = self._prepare(item, rows)
        except Exception:
            raise ImportProcessError("图谱准备失败，未开始替换，请核对切片和抽取结果",
                                     node_name=self.name) from None

        try:
            from knowledge.tools.neo4j_utils import get_neo4j_driver
            driver = get_neo4j_driver()
            self._neo4j_writer.ensure_ready(driver)
            client = None
            if self._milvus_writer is not None:
                client = get_milvus_client()
                self._milvus_writer.ensure_ready(client)
                self._milvus_writer.verify_target(client)
        except Exception:
            raise ImportProcessError("图谱存储未就绪，未开始替换，请核对连接和集合",
                                     node_name=self.name) from None

        try:
            with _UPDATE_LOCKS[hash(item) % len(_UPDATE_LOCKS)]:
                if self._milvus_writer is not None:
                    self._milvus_writer.clear(client, item)
                    seen = set()
                    for records in batches:
                        ids = self._milvus_writer.insert_prepared(client, records)
                        if seen.intersection(ids):
                            raise ValueError("duplicate_entity_id")
                        seen.update(ids)
                self._neo4j_writer.replace_item(driver, item, parts)
        except Exception:
            raise ImportProcessError("图谱写入未确认，请核对切片、实体向量和图数据后再处理",
                                     node_name=self.name) from None

        self.log_step("end", f"已更新 {len(parts)} 片图谱，跳过 {len(rows) - len(parts)} 片无实体内容")
        return state

    @staticmethod
    def _sources(state, chunks):
        """只接收原导入批次的已回填切片。抽取前冻结后续所需的字符串。"""
        item, title = state.get("item_name"), state.get("file_title")
        if (type(chunks) is not list or any(not _text(s) for s in (item, title))
                or item != item.strip() or any(ord(ch) < 32 for ch in item)):
            raise ValueError("invalid_source")
        rows = []
        for chunk in chunks:
            if (type(chunk) is not dict or type(chunk.get("item_name")) is not str
                    or type(chunk.get("file_title")) is not str or chunk["item_name"] != item
                    or chunk["file_title"] != title or not _text(chunk.get("content"))
                    or type(chunk.get("chunk_id")) is not str):
                raise ValueError("invalid_chunk")
            rows.append((chunk["chunk_id"], chunk["content"]))
        _receipt_ids({"insert_count": len(rows), "ids": [key for key, _ in rows]}, len(rows))
        return item, rows

    def _prepare(self, item, rows):
        """并发仅用于抽取。收齐所有片的结果后，按原文顺序编码，暂不写入。"""
        llm = get_llm_client(json_mode=True)

        def extract(row):
            return self._extract_graph_with_retry(row[1], llm)

        with ThreadPoolExecutor(max_workers=4) as pool:
            # 原文到规范名的对应关系仅属于本批次，按原片顺序核对，不能跨任务共享。
            originals = {}
            graphs = [self._parse_and_clean(raw, originals) for raw in pool.map(extract, rows)]
        parts, batches = [], []
        for (key, content), graph in zip(rows, graphs, strict=True):
            entities = graph["entities"]
            if not entities:
                continue
            parts.append((key, entities, graph["relations"]))
            if self._milvus_writer is not None:
                records = self._milvus_writer.prepare_rows(
                    entities, key, content, item, embedding_lock=_EMBEDDING_LOCK)
                if not records:
                    raise ValueError("empty_entity_vectors")
                batches.append(records)
        if not parts:
            raise ValueError("empty_graph")
        return parts, batches

    def _extract_graph_with_retry(self, content: str, llm) -> str:
        """LLM 提取实体与关系，指数退避重试，最多 3 次。受 _llm_semaphore 限流。"""
        with self._llm_semaphore:
            for attempt in range(1, 4):
                try:
                    response = llm.invoke([
                        SystemMessage(content=self.SYSTEM_PROMPT),
                        HumanMessage(content=f"文本切片\n\n{content}"),
                    ])
                except Exception:
                    if attempt < 3:
                        delay = 0.5 * (2 ** (attempt - 1))
                        self.logger.warning(
                            f"LLM 调用失败（第 {attempt} 次），{delay:.1f}s 后重试"
                        )
                        time.sleep(delay)
                    continue

                # 拒答、工具调用或截断不能靠重试变成另一份抽取。仅正常空答沿用旧重试。
                result = checked_content(response, allow_legacy=True)
                if result is not None and type(result) is not str:
                    raise ValueError("invalid_extraction")
                if result and result.strip():
                    return result.strip()

        self.logger.error("LLM 提取最终失败（3 次）")
        return ""

    # ================================================================== #
    #                   4. JSON 解析与清洗                                 #
    # ================================================================== #

    def _parse_and_clean(self, raw_text: str, originals=None) -> Dict[str, Any]:
        """显式空结果与结构故障分开处理，不打印响应、商品或客户端异常。"""
        if not raw_text:
            raise ValueError("no_reply")
        text = raw_text.strip()
        if text.startswith("```"):
            fence = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", text, re.DOTALL)
            if not fence:
                raise ValueError("broken_fence")
            text = fence[1]
        data = json.loads(text, object_pairs_hook=_unique_fields, parse_constant=_invalid_constant)
        if (type(data) is not dict or type(data.get("entities")) is not list
                or type(data.get("relations")) is not list):
            raise ValueError("invalid_extraction")
        if originals is None:
            originals = {}
        entities = self._clean_entities(data["entities"], originals)
        if not entities and (data["entities"] or data["relations"]):
            raise ValueError("no_valid_entities")
        relations = self._clean_relations(data["relations"], {e["name"] for e in entities}, originals)
        return {"entities": entities, "relations": relations}

    def _canonical_name(self, name, originals):
        original = name.strip()
        key = original[:self.MAX_ENTITY_NAME_LENGTH].rstrip()
        if originals.setdefault(key, original) != original:
            raise ValueError("ambiguous_short_name")
        return key

    def _clean_entities(self, entities: List[Dict], originals) -> List[Dict]:
        seen, cleaned = set(), []
        for entity in entities:
            if (type(entity) is not dict or not _text(entity.get("name"))
                    or not _text(entity.get("label"))
                    or not _text(entity.get("description", ""), optional=True)):
                raise ValueError("invalid_entity")
            label = entity["label"].strip()
            if label not in self.ALLOWED_ENTITY_LABELS:
                continue
            name = self._canonical_name(entity["name"], originals)
            if (name, label) in seen:
                continue
            seen.add((name, label))
            description = entity.get("description", "").strip()
            result = {"name": name, "label": label}
            if description:
                result["description"] = description
            cleaned.append(result)
        return cleaned

    def _clean_relations(self, relations: List[Dict], valid_entity_names: Set[str], originals) -> List[Dict]:
        cleaned = []
        for rel in relations:
            if (type(rel) is not dict or not _text(rel.get("head")) or not _text(rel.get("tail"))
                    or any(not _text(rel.get(k, ""), optional=True) for k in ("type", "label"))):
                raise ValueError("invalid_relation")
            head = self._canonical_name(rel["head"], originals)
            tail = self._canonical_name(rel["tail"], originals)
            if head not in valid_entity_names or tail not in valid_entity_names:
                continue
            kind = (rel.get("type") or rel.get("label") or "RELATED_TO").strip()
            if kind not in self.ALLOWED_RELATION_TYPES:
                kind = "RELATED_TO"
            cleaned.append({"head": head, "tail": tail, "type": kind})
        return cleaned


node_knowledge_graph = KnowledgeGraphNode()


if __name__ == "__main__":
    # 单独自测只运行响应解析，不连接外部服务。
    example = '{"entities":[{"name":"接口","label":"Part"}],"relations":[]}'
    result = node_knowledge_graph._parse_and_clean(example)
    assert result["entities"] == [{"name": "接口", "label": "Part"}]
    print("本机图谱响应校验通过")
