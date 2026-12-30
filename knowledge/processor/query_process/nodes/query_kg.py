"""知识图谱查询节点

从用户查询中抽取实体，经 Milvus 对齐后在 Neo4j 中检索相关子图，
最终回填切片文本内容。
"""

import os
import json
import math
from typing import List, Dict, Any, Set, Tuple, Optional

from langchain_core.messages import SystemMessage, HumanMessage

from knowledge.processor.query_process.base import BaseNode, setup_logging
from knowledge.processor.query_process.state import QueryGraphState
from knowledge.processor.query_process.prompt import ENTITY_EXTRACT_SYSTEM_PROMPT

NodeRef = Dict[str, str]
Triple = Dict[str, str]


class QueryKgNode(BaseNode):
    """知识图谱查询节点。

    流程: 预处理 → LLM抽取实体 → Milvus对齐 → Neo4j种子查找
         → 一跳扩展 → 切片关联 → Milvus文本回填 → 三元组转文本
    """

    name = "query_kg"
    candidate_graph = False  # 只有 ToolRun 创建的独立实例启用候选校验。

    # 权重
    W_SEED = 2.0
    W_NEIGHBOR = 1.0

    def process(self, state: QueryGraphState) -> QueryGraphState:
        if self.candidate_graph and self.config.kg_max_total_chunks > 16383:
            raise ValueError("invalid_chunk_window")

        # 1. 预处理
        question = state.get("rewritten_query") or state.get("original_query", "")
        item_names = self._clean_item_names(state.get("item_names"))
        for name in item_names:
            question = question.replace(name, "")

        if not question.strip():
            self.logger.warning("问题为空，跳过KG查询")
            return {}

        # 2. LLM 实体抽取
        self.log_step("step_1", "LLM 抽取实体")
        self.check_client()
        entities = self._extract_entities(question, self.tool_llm(json_mode=True))
        self.logger.info("抽取实体数=%d", len(entities))

        # 3. Milvus 实体对齐
        self.log_step("step_2", "Milvus 对齐实体")
        align_result = self._align_entities(entities, item_names) if entities else {}
        aligned = align_result.get("aligned_entities", entities)
        self.logger.info("对齐实体数=%d", len(aligned))

        # 4. Neo4j 种子节点查找
        self.log_step("step_3", "Neo4j 种子节点 + 扩展一跳")
        seed_nodes = self._find_seed_nodes(aligned, item_names)
        self.logger.info(f"种子节点: {len(seed_nodes)}")

        # 5. 一跳扩展
        triples = self._expand_one_hop(seed_nodes)
        self.logger.info(f"三元组: {len(triples)}")

        # 6. 获取关联切片
        kg_chunk_hits = self._get_chunk_refs(seed_nodes, triples)

        # 7. Milvus 文本回填
        self.log_step("step_4", "整理输出")
        kg_chunks = self._fetch_chunk_texts(kg_chunk_hits)

        return {
            "kg_chunks": kg_chunks,
            "kg_triples": self._triples_to_docs(triples),
            "kg_seed_nodes": seed_nodes,
            "kg_entities": entities,
            "kg_aligned_entities": aligned,
            "kg_alignments": align_result.get("alignments", []),
        }

    # ================================================================== #
    #                     1. 预处理                                        #
    # ================================================================== #

    @staticmethod
    def _clean_item_names(item_names: Any) -> List[str]:
        """清理商品名称：兼容 None/str/list，返回去重列表。"""
        if not item_names:
            return []
        if isinstance(item_names, str):
            return [item_names.strip()] if item_names.strip() else []

        seen: Set[str] = set()
        return [
            s for x in item_names
            if (s := str(x).strip()) and s not in seen and not seen.add(s)
        ]

    # ================================================================== #
    #                     2. LLM 实体抽取                                  #
    # ================================================================== #

    @staticmethod
    def _valid_entity_text(value) -> bool:
        import unicodedata

        return (type(value) is str and bool(value.strip())
                and all(unicodedata.category(c) not in {"Cc", "Cf", "Cs", "Zl", "Zp"} for c in value))

    def _extract_entities(self, question: str, llm_client) -> List[str]:
        """LLM 抽取实体并解析 JSON。"""
        resp = self.invoke_tool_model(
            llm_client,
            [SystemMessage(content=ENTITY_EXTRACT_SYSTEM_PROMPT),
             HumanMessage(content=f"用户问题：{question}")],
        )

        if self.candidate_graph:
            # 在转换为字典之前核对键数，否则重复 entities 会被最后一项覆盖。
            def only_entities(pairs):
                if len(pairs) != 1 or pairs[0][0] != "entities":
                    raise ValueError("invalid_response")
                return dict(pairs)

            body = getattr(resp, "content", None)
            if not isinstance(body, str):
                raise ValueError("invalid_response")
            try:
                data = json.loads(body, object_pairs_hook=only_entities)
            except RecursionError:
                raise ValueError("invalid_response") from None
            if (not isinstance(data, dict) or not isinstance(data["entities"], list)
                    or not all(self._valid_entity_text(e) for e in data["entities"])):
                raise ValueError("invalid_response")
            names = list(dict.fromkeys(e.strip() for e in data["entities"]))
            if len(names) > 8:
                raise ValueError("invalid_response")
            return names

        data = json.loads((resp.content or "").strip())
        if hasattr(self, "diagnostics"):
            if (not isinstance(data, dict) or not isinstance(data.get("entities"), list)
                    or any(not isinstance(e, str) for e in data["entities"])):
                raise ValueError("invalid_response")
            return list(dict.fromkeys(e.strip() for e in data["entities"] if e.strip()))

        entities = list({
            e.strip() for e in data.get("entities", []) if e.strip()
        })
        return entities


    # ================================================================== #
    #                     3. Milvus 实体对齐                              #
    # ================================================================== #

    def _alignment_hits(self, groups, item_names, top_k):
        # PyMilvus 的 SearchResult、HybridHits 和 Hits 都是 list 的子类。
        self._check_batch(groups, 1)
        hits = groups[0] if groups else []
        self._check_batch(hits, top_k)
        valid = []
        for hit in hits:
            try:
                if not isinstance(hit, dict):
                    raise ValueError
                # Hit.get 在顶层缺字段时会回查 entity，不能借用内层的排序分。
                score, doc = dict.get(hit, "distance"), dict.get(hit, "entity")
                if (type(score) not in (int, float) or not math.isfinite(score)
                        or not isinstance(doc, dict)
                        or not self._valid_entity_text(doc.get("entity_name"))
                        or ("item_name" in doc and (type(doc["item_name"]) is not str
                                                    or doc["item_name"] not in item_names))):
                    raise ValueError
            except (ValueError, OverflowError):
                self._invalid_row()
                continue
            valid.append({"distance": score, "entity": {"entity_name": doc["entity_name"]}})
        return valid

    def _align_entities(
        self, entities: List[str], item_names: List[str], top_k: int = 5,
    ) -> Dict[str, Any]:
        """向量检索对齐实体名称。"""
        from knowledge.tools.embedding_utils import generate_hybrid_embeddings
        from knowledge.tools.milvus_utils import (
            get_milvus_client, build_hybrid_search_requests, execute_hybrid_search,
        )

        collection_name = self.config.entity_name_collection or os.getenv(
            "ENTITY_NAME_COLLECTION", "kb_graph_entity_names_v2"
        )
        self.check_client()
        client = get_milvus_client()
        if not client:
            raise RuntimeError("实体存储不可用")

        min_score = self.config.kg_entity_align_min_score
        if min_score is None or (not hasattr(self, "diagnostics") and not min_score):
            min_score = float(os.getenv("KG_ENTITY_ALIGN_MIN_SCORE", "0.6"))
        expr = self._build_filter_expr(item_names)

        self.check_client()
        emb = getattr(self, "encode", generate_hybrid_embeddings)(entities)

        alignments: List[Dict] = []
        aligned: List[str] = []
        seen: Set[str] = set()
        candidate = self.candidate_graph

        def failed(entity, exc):
            # 单项对齐错误可以降级，已中止的任务不能借此继续派发。
            self.check_client()
            if hasattr(self, "diagnostics") and isinstance(exc, TimeoutError):
                raise exc
            if candidate:
                self._invalid_row()
            alignments.append({"original": entity, "aligned": None, "reason": "alignment_error"})

        for idx, entity in enumerate(entities):
            dense = emb["dense"][idx]
            sparse = emb["sparse"][idx]

            try:
                reqs = build_hybrid_search_requests(
                    dense_vector=dense,
                    sparse_vector=sparse,
                    dense_search_params={"metric_type": "COSINE"},
                    sparse_search_params={"metric_type": "IP"},
                    filter_expr=expr,
                    top_k=top_k,
                )

                self.check_client()
                res = execute_hybrid_search(
                    client=client,
                    collection_name=collection_name,
                    search_requests=reqs,
                    ranker_weights=(0.5, 0.5),
                    output_fields=["entity_name", "item_name"],
                )

            except Exception as exc:
                failed(entity, exc)
                continue

            # 返回批次超限是整批协议错误，不能被单实体降级逻辑吞掉。
            if candidate:
                hits = self._alignment_hits(res, item_names, top_k)
            try:
                if not candidate:
                    hits = res[0] if res else []
                if not candidate and hasattr(self, "diagnostics"):
                    valid = []
                    for hit in hits:
                        score = hit.get("distance") if isinstance(hit, dict) else None
                        entity_doc = hit.get("entity") if isinstance(hit, dict) else None
                        if (type(score) not in (int, float) or not math.isfinite(score)
                                or not isinstance(entity_doc, dict)
                                or not isinstance(entity_doc.get("entity_name"), str)
                                or not entity_doc["entity_name"].strip()
                                or (entity_doc.get("item_name") and entity_doc["item_name"] not in item_names)):
                            self.diagnostics["invalid"] = self.diagnostics.get("invalid", 0) + 1
                            continue
                        valid.append(hit)
                    hits = valid
                best = self._pick_best_hit(hits, min_score)

                if best:
                    name = best["entity"]["entity_name"]
                    if name not in seen:
                        seen.add(name)
                        aligned.append(name)
                    alignments.append({
                        "original": entity, "aligned": name, "score": best["distance"]
                    })
                else:
                    alignments.append({
                        "original": entity, "aligned": None, "reason": "no_hit"
                    })

            except Exception as exc:
                failed(entity, exc)

        if not aligned and any(a.get("reason") == "alignment_error" for a in alignments):
            raise RuntimeError("实体对齐失败")
        return {"aligned_entities": aligned, "alignments": alignments}

    @staticmethod
    def _pick_best_hit(hits: List[Dict], min_score: float) -> Optional[Dict]:
        """从命中列表中选分数最高且超过阈值的。"""
        if not hits:
            return None
        best = max(hits, key=lambda h: h.get("distance", 0))
        if best.get("distance", 0) >= min_score:
            return best
        return None

    # ================================================================== #
    #                     Neo4j 连接                                       #
    # ================================================================== #

    def _neo4j_session(self):
        """获取 Neo4j session（上下文管理器）。"""
        from contextlib import contextmanager
        from knowledge.tools.neo4j_utils import get_neo4j_driver

        @contextmanager
        def _session():
            self.check_client()
            driver = get_neo4j_driver()
            self.check_client()
            with driver.session(database=self.config.neo4j_database) as s:
                yield s

        return _session()

    def _read_rows(self, client, statement, **params):
        """事务回调可能重入，提交查询与拉取结果分别核对。"""
        self.check_client()
        result = client.run(statement, **params)
        self.check_client()
        rows = result.data()
        if self.candidate_graph:
            self._check_batch(rows, params["limit"])
        return rows

    def _invalid_row(self):
        self.diagnostics["invalid"] = self.diagnostics.get("invalid", 0) + 1

    def _check_batch(self, rows, limit):
        if not isinstance(rows, list) or len(rows) > limit:
            self._invalid_row()
            raise ValueError("invalid_response")

    # ================================================================== #
    #                     4. Neo4j 种子节点查找                            #
    # ================================================================== #

    def _find_seed_nodes(
        self, entities: List[str], item_names: List[str],
        per_entity: Optional[int] = None, max_total: Optional[int] = None,
    ) -> List[NodeRef]:
        """在 Neo4j 中查找种子节点（精确 → 模糊）。"""
        if not entities or not item_names:
            return []

        per_entity = per_entity or self.config.kg_max_seed_candidates
        max_total = max_total or self.config.kg_max_total_seeds

        with self._neo4j_session() as session:
            seeds: List[NodeRef] = []
            seen: Set[Tuple[str, str]] = set()

            for name in entities:
                self.check_client()
                rows = session.execute_read(
                    self._tx_find_seeds, name, item_names,
                    min(per_entity, max_total - len(seeds)) if self.candidate_graph else per_entity
                )

                for s in rows:
                    key = (s["item_name"], s["name"])
                    if key not in seen:
                        seen.add(key)
                        seeds.append(s)

                    if self.candidate_graph and len(seeds) > max_total:
                        raise ValueError("invalid_response")
                    if not self.candidate_graph and len(seeds) >= max_total:
                        return seeds

                if len(seeds) >= max_total:
                    return seeds

            return seeds


    def _tx_find_seeds(self, tx, name: str, item_names: List[str], limit: int):
        """事务: 精确匹配 → 模糊匹配。"""
        seeds = self._read_rows(tx, """
            MATCH (n:Entity)
            WHERE n.name = $name AND n.item_name IN $item_names
            RETURN n.name AS name, n.item_name AS item_name
            LIMIT $limit
        """, name=name, item_names=item_names, limit=limit)

        if seeds:
            return self._seed_rows(seeds, name, item_names, exact=True)

        rows = self._read_rows(tx, """
            MATCH (n:Entity)
            WHERE n.name IS NOT NULL
              AND toLower(n.name) CONTAINS toLower($name)
              AND n.item_name IN $item_names
            RETURN n.name AS name, n.item_name AS item_name
            LIMIT $limit
        """, name=name, item_names=item_names, limit=limit)
        return self._seed_rows(rows, name, item_names, exact=False)

    def _seed_rows(self, rows, name, items, *, exact):
        if not self.candidate_graph:
            return rows
        # 与事务匹配条件一致，只投影后续查询和回执需要的字段。
        seeds = []
        for row in rows:
            key = row.get("name") if isinstance(row, dict) else None
            if (not self._valid_entity_text(key) or row.get("item_name") not in items
                    or (key != name if exact else name.lower() not in key.lower())):
                self._invalid_row()
                continue
            seeds.append({"item_name": row["item_name"], "name": key})
        return seeds

    # ================================================================== #
    #                     5. 一跳扩展                                      #
    # ================================================================== #

    def _expand_one_hop(
        self, seed_nodes: List[NodeRef],
        per_seed: Optional[int] = None, max_total: Optional[int] = None,
    ) -> List[Triple]:
        """扩展种子节点的一跳关系。"""
        if not seed_nodes:
            return []

        per_seed = per_seed or self.config.kg_max_triples_per_seed
        max_total = max_total or self.config.kg_max_total_triples

        with self._neo4j_session() as session:
            triples: List[Triple] = []
            seen: Set[Tuple[str, ...]] = set()

            for s in seed_nodes:
                self.check_client()
                rows = session.execute_read(
                    self._tx_expand_triples,
                    s["name"], s["item_name"],
                    min(per_seed, max_total - len(triples)) if self.candidate_graph else per_seed
                )

                for tr in rows:
                    key = (tr["item_name"], tr["head"], tr["rel"], tr["tail"])
                    if key not in seen:
                        seen.add(key)
                        triples.append(tr)

                    if self.candidate_graph and len(triples) > max_total:
                        raise ValueError("invalid_response")
                    if not self.candidate_graph and len(triples) >= max_total:
                        return triples

                if len(triples) >= max_total:
                    return triples

            return triples


    def _tx_expand_triples(self, tx, seed_name: str, item_name: str, limit: int):
        """事务: 双向一跳扩展。"""
        rows = self._read_rows(tx, """
            MATCH (seed:Entity {name: $seed, item_name: $item_name})
            CALL (seed) {
              MATCH (seed)-[r]->(nbr:Entity)
              WHERE type(r) <> 'MENTIONED_IN'
                AND nbr.item_name = $item_name
              RETURN seed.name AS head, type(r) AS rel, nbr.name AS tail

              UNION

              MATCH (nbr:Entity)-[r]->(seed)
              WHERE type(r) <> 'MENTIONED_IN'
                AND nbr.item_name = $item_name
              RETURN nbr.name AS head, type(r) AS rel, seed.name AS tail
            }
            RETURN head, rel, tail LIMIT $limit
        """, seed=seed_name, item_name=item_name, limit=limit)

        if self.candidate_graph:
            valid = []
            for row in rows:
                if (not isinstance(row, dict) or row.get("item_name", item_name) != item_name
                        or not all(self._valid_entity_text(row.get(k)) for k in ("head", "rel", "tail"))
                        or seed_name not in (row["head"], row["tail"]) or row["rel"] == "MENTIONED_IN"):
                    self._invalid_row()
                    continue
                valid.append(row)
            if rows and not valid:
                raise ValueError("invalid_response")
            rows = valid

        return [
            {"head": r["head"], "rel": r["rel"],
             "tail": r["tail"], "item_name": item_name}
            for r in rows
        ]

    # ================================================================== #
    #                     6. 获取关联切片                                  #
    # ================================================================== #

    def _get_chunk_refs(
        self, seed_nodes: List[NodeRef], triples: List[Triple],
        max_chunks: Optional[int] = None,
    ) -> List[Dict[str, Any]]:
        """通过 MENTIONED_IN 关系获取关联切片 ID（带权重排序）。"""
        nodes = self._build_weighted_nodes(seed_nodes, triples)
        if not nodes:
            return []

        max_chunks = max_chunks or self.config.kg_max_total_chunks

        with self._neo4j_session() as session:
            rows = self._read_rows(session, """
                UNWIND $nodes AS n
                MATCH (e:Entity {name: n.name, item_name: n.item_name})
                      -[:MENTIONED_IN]->(c:Chunk {item_name: n.item_name})
                WITH c, sum(n.w) AS score, count(DISTINCT e) AS cnt
                RETURN c.id AS chunk_id, c.item_name AS item_name,
                       score, cnt
                ORDER BY score DESC, cnt DESC, chunk_id ASC
                LIMIT $limit
            """, nodes=nodes, limit=max_chunks)

        if self.candidate_graph:
            from ..retrieval.contracts import decimal_id

            allowed = {node["item_name"] for node in nodes}
            hits = []
            for rank, row in enumerate(rows, 1):
                try:
                    if not isinstance(row, dict):
                        raise ValueError
                    item, score = row.get("item_name"), row.get("score")
                    if (type(item) is not str or item not in allowed or type(score) not in (int, float)
                            or not math.isfinite(score)):
                        raise ValueError
                    chunk_id = decimal_id(row.get("chunk_id"))
                except (ValueError, OverflowError):
                    self._invalid_row()
                    continue
                hits.append({"_rank": rank, "distance": float(score),
                             "entity": {"chunk_id": chunk_id, "item_name": item}})
            return hits

        return [
            {
                "id": None,
                "distance": float(r.get("score", 0)),
                "entity": {
                    "chunk_id": str(r["chunk_id"]),
                    "item_name": str(r["item_name"])
                }
            }
            for r in rows
        ]


    @staticmethod
    def _build_weighted_nodes(
        seed_nodes: List[NodeRef], triples: List[Triple],
        w_seed: float = 2.0, w_neighbor: float = 1.0,
    ) -> List[Dict[str, Any]]:
        """构建带权重的节点列表（种子权重 > 邻居权重）。"""
        weights: Dict[Tuple[str, str], float] = {}

        for s in seed_nodes or []:
            key = (s["item_name"], s["name"])
            weights[key] = max(weights.get(key, 0), w_seed)

        for tr in triples or []:
            it = tr["item_name"]
            for n in (tr["head"], tr["tail"]):
                key = (it, n)
                weights[key] = max(weights.get(key, 0), w_neighbor)

        return [
            {"item_name": it, "name": n, "w": w}
            for (it, n), w in weights.items()
        ]

    # ================================================================== #
    #                     7. Milvus 文本回填                              #
    # ================================================================== #

    def _checked_documents(self, rows, valid):
        """候选回填只信任平面正文和版本字段。商品、分数与原始位次由引用确定。"""
        from ..retrieval.contracts import decimal_id

        self._check_batch(rows, self.config.kg_max_total_chunks)
        owners = {str(key): ent["item_name"] for key, ent, *_ in valid}
        fields = ("content", "title", "snapshot", "version")
        for row in rows:
            try:
                if not isinstance(row, dict):
                    raise ValueError
                ref = decimal_id(row.get("chunk_id"))
                if (ref not in owners or row.get("item_name", owners[ref]) != owners[ref]
                        or any(type(row.get(k, "")) is not str for k in fields)):
                    raise ValueError
            except ValueError:
                self._invalid_row()
                continue
            if row.get("content", "").strip():
                yield {"chunk_id": ref, "item_name": owners[ref],
                       **{k: row[k] for k in fields if k in row}}

    def _fetch_chunk_texts(self, hits: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """从 Milvus 回填切片文本。"""
        from knowledge.tools.milvus_utils import fetch_chunks_by_ids, get_milvus_client

        if not hits:
            return []

        collection_name = self.config.chunks_collection or os.getenv(
            "CHUNKS_COLLECTION", "kb_chunks_v2"
        )

        valid = []
        for rank, hit in enumerate(hits, 1):
            ent = hit.get("entity") or {}
            raw = ent.get("chunk_id")
            digits = str(raw).removeprefix("-")
            if (type(raw) in (str, int) and len(digits) <= 19 and digits.isascii()
                    and digits.isdecimal() and -(2**63) <= int(raw) < 2**63):
                position = hit["_rank"] if self.candidate_graph else rank
                valid.append((int(raw), ent, position, hit.get("distance")))
        ids = list(dict.fromkeys(key for key, *_ in valid))
        rows = []
        if ids:
            self.check_client()
            client = get_milvus_client()
            self.check_client()
            rows = fetch_chunks_by_ids(
                client=client, collection_name=collection_name, chunk_ids=ids,
                output_fields=["chunk_id", "content", "title", "item_name"],
                manual_fields=getattr(self, "manual_fields", None),
                before_request=self.check_client,
                row_limit=(self.config.kg_max_total_chunks + 1
                           if self.candidate_graph else None),
            )
        governed = hasattr(self, "diagnostics")
        if self.candidate_graph:
            rows = self._checked_documents(rows, valid)
        by_id = {}
        if governed:
            from ..retrieval.contracts import decimal_id
            for row in rows:
                if not isinstance(row, dict) or not row.get("content"):
                    continue
                try:
                    ref = decimal_id(row.get("chunk_id"))
                except ValueError:
                    continue
                # 同号异文均交给证据池隔离，不能依赖数据库返回顺序。
                if row not in by_id.setdefault(ref, []):
                    by_id[ref].append(row)
        else:
            by_id = {str(r["chunk_id"]): [r] for r in rows if r.get("content")}
        result = []
        missing = 0
        for key, ent, rank, score in valid:
            matched = by_id.get(str(key), [])
            if (self.candidate_graph
                    and len(result) + len(matched) > self.config.kg_max_total_chunks):
                self._invalid_row()
                raise ValueError("invalid_response")
            if not matched:
                missing += 1
            for row in matched:
                merged = {**row, "chunk_id": str(key)}
                if governed:
                    merged.update(_rank=rank, distance=score)
                if ent.get("item_name") and not merged.get("item_name"):
                    merged["item_name"] = ent["item_name"]
                result.append(merged)
        if governed:
            invalid = self.diagnostics.get("invalid", 0) + len(hits) - len(valid)
            self.diagnostics.update(invalid=invalid, missing=missing, valid=len(result))
        if missing or len(valid) != len(hits):
            self.logger.warning("KG invalid=%d missing=%d", len(hits) - len(valid), missing)
        return result

    # ================================================================== #
    #                     8. 三元组转文本                                  #
    # ================================================================== #

    @staticmethod
    def _triples_to_docs(triples: List[Triple]) -> List[str]:
        """三元组 → 去重文本描述。"""
        seen: Set[str] = set()
        docs: List[str] = []

        for tr in triples:
            h, r, t = tr.get("head", ""), tr.get("rel", ""), tr.get("tail", "")
            if not all([h, r, t]):
                continue

            it = tr.get("item_name", "")
            doc = f"[{it}] {h} -({r})-> {t}" if it else f"{h} -({r})-> {t}"

            if doc not in seen:
                seen.add(doc)
                docs.append(doc)

        return docs

    # ================================================================== #
    #                    过滤表达式构建                                    #
    # ================================================================== #

    @staticmethod
    def _build_filter_expr(item_names: Optional[List[str]]) -> Optional[str]:
        if not item_names:
            return None
        quoted = ", ".join(f'"{v}"' for v in item_names)
        return f"item_name in [{quoted}]"


# ================================================================== #
#                        兼容入口                                      #
# ================================================================== #

_node_instance = QueryKgNode()


def node_query_kg(state: QueryGraphState) -> QueryGraphState:
    return _node_instance(state)


# ================================================================== #
#                        测试入口                                      #
# ================================================================== #

if __name__ == "__main__":
    import uuid
    from dotenv import load_dotenv

    load_dotenv()
    setup_logging()

    print("=" * 60)
    print("知识图谱查询节点测试")
    print("=" * 60)

    test_state = {
        "session_id": f"test_{uuid.uuid4().hex[:8]}",
        "task_id": f"task_{uuid.uuid4().hex[:8]}",
        #"rewritten_query": "华为MateBook B5-440电脑如何打开护眼模式？",
        "rewritten_query": "华为MateBook B5-440电脑怎么连接到电视、显示器或投影仪?",
        #"original_query": "你们的华为电脑MateBook B5-440怎么打开护眼模式？",
        "original_query": "华为MateBook B5-440电脑怎么连接到电视、显示器或投影仪?",
        "item_names": ["华为MateBook B5-440笔记本电脑"],
    }

    print("\n【输入状态】:")
    print(f"  rewritten_query: {test_state['rewritten_query']}")
    print(f"  item_names: {test_state['item_names']}")
    print("-" * 60)

    try:
        result = node_query_kg(test_state)

        print("\n[第1步] LLM 原始抽取实体 (kg_entities):")
        print(f"   {result.get('kg_entities', [])}")

        print("\n[第2步] Milvus 对齐后实体 (kg_aligned_entities):")
        print(f"   {result.get('kg_aligned_entities', [])}")

        print("\n[第3步] Neo4j 命中的种子节点 (kg_seed_nodes):")
        for seed in result.get("kg_seed_nodes", []):
            print(f"   - {seed}")

        triples = result.get("kg_triples", [])
        print(f"\n[第4步] 扩展的一跳知识三元组 (共 {len(triples)} 条):")
        for t in triples[:5]:
            print(f"   - {t}")
        if len(triples) > 5:
            print(f"   - ... (省略其余 {len(triples) - 5} 条)")

        chunks = result.get("kg_chunks", [])
        print(f"\n[第5步] 最终召回的切片 (共 {len(chunks)} 条):")
        for i, chunk in enumerate(chunks[:10], 1):
            print(f"   [{i}] ID: {chunk.get('chunk_id')}")
            print(f"       商品: {chunk.get('item_name')}")
            content = chunk.get("content", "")
            print(f"       内容: {content}")
            print()

    except Exception as e:
        print(f"\n执行失败: {e}")
        import traceback
        traceback.print_exc()
