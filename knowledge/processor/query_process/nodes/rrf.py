"""RRF 融合排序节点

使用 Reciprocal Rank Fusion 算法融合多路检索结果。
"""

import hashlib
from typing import List, Dict, Any

from knowledge.processor.query_process.base import BaseNode, setup_logging
from knowledge.processor.query_process.state import QueryGraphState


class RrfNode(BaseNode):
    """RRF 融合排序节点。

    流程: 收集四路检索结果 → RRF 加权融合 → 按得分降序返回
    """

    name = "rrf"

    def process(self, state: QueryGraphState) -> QueryGraphState:
        if getattr(self, "retrieval", None) is not None:
            from ..retrieval.contracts import EvidencePool
            from ..retrieval.evidence import fuse, materialize

            import json
            pool = EvidencePool.model_validate_json(json.dumps(state["evidence_pool"], allow_nan=False))
            rows = fuse(pool, self.config).get("root", [])
            return {"rrf_chunks": materialize(pool, rows), "task_rankings": {"root": {"fused": rows}}}

        channels = {
            "embedding": self._extract_entities(state.get("embedding_chunks")),
            "hyde": self._extract_entities(state.get("hyde_embedding_chunks")),
            "kg": self._extract_entities(state.get("kg_chunks")),
            "web": self._normalize_web_docs(state.get("web_search_docs")),
        }
        # Python 的稳定排序按固定渠道顺序、原位置打破同分。
        pool = {}
        for channel, hits in channels.items():
            weight = getattr(self.config, f"rrf_{channel}_weight")
            for rank, hit in enumerate(hits, 1):
                raw = hit.get("chunk_id")
                if raw is None or not str(raw).strip() or not (hit.get("content") or "").strip():
                    continue
                source = "web" if channel == "web" else "local"
                cid = str(raw).strip()
                digits = cid.removeprefix("-")
                if source == "local" and digits.isascii() and digits.isdecimal() and len(digits) <= 19:
                    cid = str(int(cid))
                key = (source, hit.get("snapshot", ""), cid)
                doc = pool.setdefault(key, {
                    **hit, "chunk_id": cid, "source": source,
                    "rrf_score": 0.0, "contributions": {},
                })
                for field in ("title", "item_name"):
                    if hit.get(field) and not doc.get(field):
                        doc[field] = hit[field]
                if channel in doc["contributions"]:
                    continue
                value = weight / (self.config.rrf_k + rank)
                doc["rrf_score"] += value
                doc["contributions"][channel] = {"rank": rank, "weight": weight, "score": value}
        ranked = sorted(pool.values(), key=lambda d: -d["rrf_score"])
        return {"rrf_chunks": ranked[:self.config.rrf_max_results]}

    @staticmethod
    def _extract_entities(state_list) -> List[Dict[str, Any]]:
        """统一规整为带 chunk_id 的字典列表。

        兼容格式：
        - {"entity": {"chunk_id": ..., ...}, "distance": ...} → 取 entity
        - {"chunk_id": ..., "content": ...} → 直接使用
        """
        out: List[Dict[str, Any]] = []
        for doc in (state_list or []):
            entry = (doc.get("entity") or doc) if hasattr(doc, "get") else None
            # 保留原位置，坏记录不得提升后续命中的投票权。
            out.append(entry if hasattr(entry, "get") else {})
        return out

    @staticmethod
    def _normalize_web_docs(docs) -> List[Dict[str, Any]]:
        """网页无地址时按标题和正文区分，不构造可点击来源。"""
        out = []
        for doc in docs or []:
            if not isinstance(doc, dict):
                out.append({})
                continue
            body = (doc.get("snippet") or doc.get("content") or "").strip()
            if not body:
                out.append({})
                continue
            url = (doc.get("url") or "").strip()
            title = (doc.get("title") or "").strip()
            identity = "url:" + url if url else "text:" + title + "\n" + body
            out.append({"chunk_id": "web:" + hashlib.sha256(identity.encode()).hexdigest(),
                        "content": body, "url": url, "title": title})
        return out


# ================================================================== #
#                        兼容入口                                      #
# ================================================================== #

_node_instance = RrfNode()


def node_rrf(state: QueryGraphState) -> QueryGraphState:
    return _node_instance(state)


# ================================================================== #
#                        测试入口                                      #
# ================================================================== #

if __name__ == "__main__":
    setup_logging()

    print("=" * 60)
    print("RRF 融合节点测试")
    print("=" * 60)

    mock_state = {
        "embedding_chunks": [
            {"entity": {"chunk_id": "chunk_1", "content": "#1-向量"}},
            {"entity": {"chunk_id": "chunk_2", "content": "#2-向量"}},
            {"entity": {"chunk_id": "chunk_3", "content": "#3-向量"}},
        ],
        "hyde_embedding_chunks": [
            {"entity": {"chunk_id": "chunk_2", "content": "#1-HyDE"}},
            {"entity": {"chunk_id": "chunk_1", "content": "#2-HyDE"}},
            {"entity": {"chunk_id": "chunk_4", "content": "#3-HyDE"}},
        ],
        "kg_chunks": [
            {"chunk_id": "chunk_5", "content": "#1-KG"},
            {"chunk_id": "chunk_1", "content": "#2-KG"},
        ],
        "web_search_docs": [
            {"title": "网页1", "url": "https://a.com/1", "snippet": "s1"},
            {"title": "网页2", "url": "https://b.com/2", "snippet": "s2"},
        ],
    }

    print(f"\n【输入状态】")
    print(f"  embedding: {len(mock_state['embedding_chunks'])} 条")
    print(f"  hyde:      {len(mock_state['hyde_embedding_chunks'])} 条")
    print(f"  kg:        {len(mock_state['kg_chunks'])} 条")
    print(f"  web:       {len(mock_state['web_search_docs'])} 条")
    print("-" * 60)

    result = node_rrf(mock_state)

    print(f"\n【融合结果】共 {len(result['rrf_chunks'])} 条")
    for i, chunk in enumerate(result["rrf_chunks"], 1):
        cid = chunk.get("chunk_id", "?")
        title = chunk.get("title", "")
        content = chunk.get("content", "")
        label = title or content
        print(f"  [{i}] {cid}: {label[:80]}")
