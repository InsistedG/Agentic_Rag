"""
Neo4jGraphWriter — 图数据写入 Neo4j（双标签方案）

负责将清洗后的实体与关系写入 Neo4j 图数据库。

双标签方案：
- Entity 作为所有实体的收敛锚点（保证 MERGE 寻址一致）
- Device/Step/Warning 等作为原生语义标签（自带索引，查询快）

ensure_ready() 只探测目标库。replace_item() 在一个托管事务内替换同一商品的图。
保留 clear() 与 insert() 独立调用入口，两次独立调用之间没有事务保证。
"""

from typing import Dict, List

from knowledge.processor.import_process.exceptions import Neo4jError


ALLOWED_ENTITY_LABELS = frozenset({
    "Device", "Part", "Operation", "Step", "Warning", "Condition", "Tool",
})
ALLOWED_RELATION_TYPES = frozenset({
    "HAS_OPERATION", "HAS_PART", "HAS_STEP", "USES_TOOL", "HAS_WARNING",
    "NEXT_STEP", "AFFECTS", "REQUIRES", "MENTIONED_IN", "RELATED_TO",
})


def _text(value, *, optional=False):
    """在开始事务前发现无效文本，商品名和原片号保留原样。"""
    if type(value) is not str or (not optional and not value.strip()):
        raise ValueError("图谱字段无效")
    value.encode("utf-8")
    return value


class Neo4jGraphWriter:
    """负责将实体与关系写入 Neo4j。"""

    def __init__(self, database: str = ""):
        self.database = database

    # ================================================================== #
    #                      Cypher 模板（双标签）                            #
    # ================================================================== #

    CYPHER_CLEAR_ITEM = (
        "MATCH (n {item_name: $item_name}) DETACH DELETE n"
    )

    CYPHER_MERGE_CHUNK = (
        "MERGE (c:Chunk {id: $chunk_id, item_name: $item_name})"
    )

    CYPHER_MERGE_ENTITY_TEMPLATE = (
        "MERGE (n:Entity {{name: $name, item_name: $item_name}}) "
        "ON CREATE SET "
        "    n.source_chunk_id = $chunk_id, "
        "    n.description     = $description "
        "ON MATCH SET "
        "    n.description = CASE "
        "        WHEN $description <> \"\" THEN $description "
        "        ELSE coalesce(n.description, \"\") "
        "    END "
        "SET n:`{label}`"
    )

    CYPHER_LINK_ENTITY_TO_CHUNK = (
        "MATCH (n:Entity {name: $name, item_name: $item_name}) "
        "MATCH (c:Chunk  {id: $chunk_id, item_name: $item_name}) "
        "MERGE (n)-[:MENTIONED_IN]->(c)"
    )

    CYPHER_MERGE_RELATION_TEMPLATE = (
        "MATCH (h:Entity {{name: $head, item_name: $item_name}}) "
        "MATCH (t:Entity {{name: $tail, item_name: $item_name}}) "
        "MERGE (h)-[:{rel_type}]->(t)"
    )

    # ================================================================== #
    #                          公开方法                                    #
    # ================================================================== #

    def ensure_ready(self, driver) -> None:
        """先确认指定数据库可读。此探测无法保证后续提交成功。"""
        try:
            with self._session(driver) as session:
                session.run("RETURN 1").consume()
        except Exception:
            raise Neo4jError("Neo4j 目标库检查失败") from None

    def replace_item(self, driver, item_name: str, parts: list[tuple[str, list[dict], list[dict]]]) -> None:
        """预先核对整批数据，驱动重试时只重放本批图操作。"""
        try:
            prepared = self._prepare(parts)
            self._write(driver, item_name, prepared, clear=True)
        except Exception:
            raise Neo4jError("Neo4j 商品图更新失败") from None

    def clear(self, driver, item_name: str) -> None:
        """仅供旧调用方独立清理指定商品。"""
        try:
            self._write(driver, item_name, (), clear=True)
        except Exception:
            raise Neo4jError("Neo4j 清理失败") from None

    def insert(
        self,
        driver,
        entities: List[Dict],
        relations: List[Dict],
        chunk_id: str,
        item_name: str,
    ) -> None:
        """独立写入一个切片，保留旧版非数字片号和缺省关系类型。"""
        if not entities:
            raise ValueError("参数校验失败，实体列表为空")
        try:
            part = self._prepare([(chunk_id, entities, relations)], legacy=True)
            self._write(driver, item_name, part, clear=False)
        except Exception:
            raise Neo4jError("Neo4j 写入失败") from None

    @staticmethod
    def _prepare(parts, *, legacy=False):
        """仅白名单内的标签和关系类型可拼入模板，其他值一律使用参数。"""
        if type(parts) is not list or not parts:
            raise ValueError("图谱批次无效")
        prepared, seen = [], set()
        for part in parts:
            if type(part) is not tuple or len(part) != 3:
                raise ValueError("图谱切片无效")
            chunk_id, entities, relations = part
            _text(chunk_id)
            if not legacy:
                if (len(chunk_id) > 20 or not chunk_id.isascii() or str(int(chunk_id)) != chunk_id
                        or not -(2**63) <= int(chunk_id) < 2**63 or chunk_id in seen):
                    raise ValueError("图谱切片号无效")
                seen.add(chunk_id)
            if type(entities) is not list or not entities or type(relations) is not list:
                raise ValueError("图谱数据无效")
            nodes, edges = [], []
            for entity in entities:
                if type(entity) is not dict:
                    raise ValueError("实体格式无效")
                label = entity.get("label")
                if type(label) is not str or label not in ALLOWED_ENTITY_LABELS:
                    raise ValueError("实体格式无效")
                nodes.append((_text(entity.get("name")).strip(), label,
                              _text(entity.get("description", ""), optional=True).strip()))
            names = {name for name, _, _ in nodes}
            for rel in relations:
                if type(rel) is not dict:
                    raise ValueError("关系格式无效")
                head, tail = _text(rel.get("head")).strip(), _text(rel.get("tail")).strip()
                kind = rel.get("type", "RELATED_TO" if legacy else None)
                if type(kind) is not str or kind not in ALLOWED_RELATION_TYPES:
                    raise ValueError("关系格式无效")
                if not legacy and (head not in names or tail not in names):
                    raise ValueError("关系端点无效")
                edges.append((head, kind, tail))
            prepared.append((chunk_id, tuple(nodes), tuple(edges)))
        return tuple(prepared)

    def _session(self, driver):
        return driver.session(database=self.database) if self.database else driver.session()

    def _write(self, driver, item_name, prepared, *, clear):
        _text(item_name)
        with self._session(driver) as session:
            session.execute_write(self._write_graph_tx, item_name, prepared, clear)

    def _write_graph_tx(self, tx, item_name, parts, clear):
        # 逐条消费结果，读取阶段的失败也要交给驱动在当前事务内处理。
        if clear:
            tx.run(self.CYPHER_CLEAR_ITEM, item_name=item_name).consume()
        for chunk_id, nodes, edges in parts:
            tx.run(self.CYPHER_MERGE_CHUNK, chunk_id=chunk_id, item_name=item_name).consume()
            for name, label, description in nodes:
                tx.run(self.CYPHER_MERGE_ENTITY_TEMPLATE.format(label=label),
                       name=name, description=description, chunk_id=chunk_id, item_name=item_name).consume()
                tx.run(self.CYPHER_LINK_ENTITY_TO_CHUNK,
                       name=name, chunk_id=chunk_id, item_name=item_name).consume()
            for head, kind, tail in edges:
                tx.run(self.CYPHER_MERGE_RELATION_TEMPLATE.format(rel_type=kind),
                       head=head, tail=tail, item_name=item_name).consume()
