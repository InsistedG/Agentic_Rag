"""重排序节点

使用 Reranker 模型对 RRF 融合截断后的候选进行精排，
并通过断崖检测实现动态 TopK 截断。
"""

from typing import List, Dict, Any

from knowledge.processor.query_process.base import BaseNode, setup_logging
from knowledge.processor.query_process.state import QueryGraphState


class RerankNode(BaseNode):
    """重排序节点。

    流程: 合并多源文档 → Reranker 计算相关性 → 断崖检测动态截断
    """

    name = "rerank"

    def process(self, state: QueryGraphState) -> QueryGraphState:
        question = state.get("rewritten_query") or state.get("original_query", "")

        if getattr(self, "retrieval", None) is not None:
            from ..retrieval.evidence import select

            table = state["task_rankings"]["root"]
            rows = [dict(doc, _key=rank["key"]) for doc, rank in zip(
                state["rrf_chunks"], table["fused"], strict=True)]
            docs, reason = self.rank_task(question, rows)
            by_key = {doc.pop("_key"): doc for doc in docs}
            selection = select({"root": list(by_key)}, self.config.rerank_max_top_k)
            selected = [by_key[key] for key in selection["selected"]]
            return {"reranked_docs": selected,
                    "task_rankings": {"root": {**table, **selection, "reason": reason}}}

        # Step 2-3: 投影融合结果
        doc_items = self._merge_docs(state)

        # Step 4-5: Reranker 精排
        self.log_step("step_1", f"重排序 {len(doc_items)} 篇文档")
        scored_docs = self._rerank(question, doc_items)

        # Step 6: 断崖检测动态截断
        topk_docs = self._cliff_cutoff(scored_docs)

        self.logger.info(f"重排序完成: {len(doc_items)} → {len(topk_docs)}")
        return {"reranked_docs": topk_docs}

    # ================================================================== #
    #                      文档合并                                        #
    # ================================================================== #

    def rank_task(self, question, rows):
        """候选路径先校验整组分数，任一坏分都按融合原序有界降级。"""
        import math
        docs = self._merge_docs({"rrf_chunks": rows})
        if not docs:
            return [], ""
        ranked = self._rerank(question, docs)
        if len(ranked) != len(docs) or any(
            row.get("score") is None or not math.isfinite(row["score"]) for row in ranked
        ):
            fallback = [{**doc, "score": None} for doc in docs]
            return self._cliff_cutoff(fallback), "rerank_failed"
        return self._cliff_cutoff(ranked), ""

    def _merge_docs(self, state: QueryGraphState) -> List[Dict[str, Any]]:
        """只消费通过融合截断的候选，保留来源与各路贡献。"""
        return [
            {**doc, "text": doc["content"], "doc_id": doc.get("chunk_id"),
             "source": doc.get("source", "local"), "title": doc.get("title", ""),
             "url": doc.get("url", "")}
            for doc in state.get("rrf_chunks") or []
            if isinstance(doc, dict) and doc.get("content")
        ]

    def _rerank(
        self, question: str, doc_items: List[Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        """计算相关性得分并排序，失败时降级返回原序。"""
        if not doc_items or not question:
            return []

        try:
            from knowledge.tools.reranker_utils import get_reranker_model

            reranker = get_reranker_model()
            if reranker is None:
                self.logger.warning("Reranker 未加载，返回原序")
                return [{**item, "score": None} for item in doc_items]

            # 构建 Query-Document 对
            pairs = [[question, item["text"]] for item in doc_items]

            # 批量计算得分
            scores = reranker.compute_score(pairs)

            # 附加得分并排序
            scored = [
                {**item, "score": float(s)}
                for item, s in zip(doc_items, scores, strict=True)
            ]
            scored.sort(key=lambda x: x["score"], reverse=True)
            return scored

        except Exception:
            self.logger.error("重排序失败，降级为原序")
            return [{**item, "score": None} for item in doc_items]

    # ================================================================== #
    #                    断崖检测动态截断                                   #
    # ================================================================== #

    def _cliff_cutoff(
        self, scored_docs: List[Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        """断崖检测截断：相邻得分差距超过阈值时截断。"""
        if not scored_docs:
            return []

        max_topk = min(self.config.rerank_max_top_k, len(scored_docs))
        min_topk = self.config.rerank_min_top_k
        gap_abs = self.config.rerank_gap_abs
        gap_ratio = self.config.rerank_gap_ratio

        topk = max_topk
        for i in range(min_topk - 1, max_topk - 1):
            s1 = scored_docs[i].get("score")
            s2 = scored_docs[i + 1].get("score")
            if s1 is None or s2 is None:
                continue

            gap = s1 - s2
            rel = gap / (abs(s1) + 1e-6)

            if gap >= gap_abs or rel >= gap_ratio:
                topk = i + 1
                self.logger.debug(
                    f"断崖检测: 位置 {i+1}, gap={gap:.4f}, rel={rel:.4f}"
                )
                break

        return scored_docs[:topk]


# ================================================================== #
#                        兼容入口                                      #
# ================================================================== #

_node_instance = RerankNode()


def node_rerank(state: QueryGraphState) -> QueryGraphState:
    return _node_instance(state)


# ================================================================== #
#                        测试入口                                      #
# ================================================================== #

if __name__ == "__main__":
    from dotenv import load_dotenv
    load_dotenv()
    setup_logging()

    print("=" * 60)
    print("重排序节点测试")
    print("=" * 60)

    mock_state = {
        "rewritten_query": "怎么测这块主板的短路问题？",
        "rrf_chunks": [
            {
                "chunk_id": "local_1", "title": "主板维修手册",
                "content": "主板短路通常表现为通电后风扇转一下就停，可以使用万用表的蜂鸣档测量。",
            },
            {
                "chunk_id": "local_2", "title": "闲聊",
                "content": "今天中午去吃猪脚饭吧，这块主板外观很漂亮。",
            },
        ],
        "web_search_docs": [
            {
                "url": "https://example.com/repair", "title": "短路查修指南",
                "snippet": "主板通电前先打各主供电电感的对地阻值，阻值偏低就是短路。",
            },
            {
                "url": "https://example.com/news", "title": "科技新闻",
                "snippet": "苹果发布新款手机，A系列芯片性能提升20%。",
            },
        ],
    }

    print(f"\n【输入状态】")
    print(f"  查询: {mock_state['rewritten_query']}")
    print(f"  本地文档: {len(mock_state['rrf_chunks'])} 篇")
    print(f"  网络文档: {len(mock_state['web_search_docs'])} 篇")
    print("-" * 60)

    result = node_rerank(mock_state)

    print(f"\n【重排序结果】共 {len(result.get('reranked_docs', []))} 篇")
    for i, doc in enumerate(result.get("reranked_docs", []), 1):
        score = doc.get("score")
        score_str = f"{score:.4f}" if score is not None else "N/A"
        print(f"  [{i}] score={score_str} | {doc['source']:5} | {doc['text'][:60]}...")
