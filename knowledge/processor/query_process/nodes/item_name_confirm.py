"""商品名称确认节点

从用户查询query中提取商品名称，通过向量相似度匹配与数据库中已有商品对齐确认。
"""

import os
import time
import json
from typing import List, Dict, Any

from langchain_core.messages import SystemMessage, HumanMessage

from knowledge.utils.task_utils import session_guard
from knowledge.processor.query_process.base import BaseNode, query_llm, setup_logging
from knowledge.processor.query_process.state import QueryGraphState
from knowledge.processor.query_process.prompt import ITEM_NAME_EXTRACT_TEMPLATE


class ItemNameConfirmNode(BaseNode):
    """商品名称确认节点。

    流程: 获取历史 → LLM提取商品名 → 向量匹配 → 评分对齐 → 更新状态 → 写入历史
    """

    name = "item_name_confirm"

    def process(self, state: QueryGraphState) -> QueryGraphState:
        session_id = state.get("session_id", "")
        query = state.get("original_query", "")

        # 1. 获取历史记录
        offline = state.get("evaluation", False)
        with session_guard(state):
            history = [] if offline else self._get_history(session_id)
            memory = {} if offline else self._load_long_term_memory(session_id, query)
        try:
            extracted = self._extract_item_names(query, history, memory_context=memory.get("context", ""))
            names = extracted.get("item_names", [])
            rewritten_query = extracted.get("rewritten_query") or query
            accessories = extracted.get("accessories", [])
            if (not isinstance(accessories, list) or not isinstance(rewritten_query, str)
                    or any(not isinstance(x, str) or not x.strip() for x in names + accessories)):
                raise ValueError("商品解析结构无效")
            related = self._related_question(history) if extracted.get("resolves_previous") is True else None
            state["accessories"] = accessories
            result = self._match_and_align(names) if names else {}
            if related and names:
                # 补充型号时，原有已确认条件来自本会话紧邻的追问。
                previous = related.get("item_names", [])
                confirmed = list(dict.fromkeys(previous + result["confirmed_item_names"]))
                result["confirmed_item_names"] = confirmed
                mentions = {e.get("name") for e in result["entities"]}
                result["entities"] = [
                    {"mention": x, "name": x, "status": "confirmed", "options": []}
                    for x in previous if x not in mentions] + result["entities"]
                state["accessories"] = list(dict.fromkeys(related.get("accessories", []) + accessories))
                missing = [x for x in confirmed + state["accessories"] if x not in rewritten_query]
                if missing:
                    rewritten_query += "（相关条件：" + "、".join(missing) + "）"
            self._update_state(state, result, rewritten_query)
        except Exception:
            self.logger.warning("商品解析依赖失败")
            return {**state, "outcome": "failed", "error_code": "resolution_failed",
                    "answer": "商品识别服务暂不可用，请稍后重试。"}
        if not state.get("answer") and related:
            with session_guard(state):
                self._backfill_history_item_names(related, state["item_names"], session_id)
        state["memory_summary"] = memory.get("summary", "")
        state["memory_profile"] = memory.get("profile", {})
        state["memory_snippets"] = memory.get("snippets", [])

        # 5. 写入历史
        if not offline:
            with session_guard(state):
                self._write_history(state, session_id, rewritten_query)
        state["history"] = history
        state["retrieval_deadline"] = time.monotonic() + self.config.retrieval_timeout_s

        return state

    # ================================================================== #
    #                      历史记录操作                                    #
    # ================================================================== #

    def _get_history(self, session_id: str, limit: int = 10) -> List[Dict]:
        """获取历史会话记录。"""
        from knowledge.tools.mongo_history_utils import get_recent_messages
        try:
            return get_recent_messages(session_id, limit=limit)
        except Exception:
            self.logger.warning("获取历史记录失败")
            return []

    def _save_message(
            self, session_id: str, role: str, text: str,
            rewritten_query: str = "", item_names: List[str] = None,
            message_id: str = "", clarifies_message: str = "", accessories=None,
    ) -> str:
        """保存单条消息到历史记录。"""
        from knowledge.tools.mongo_history_utils import save_chat_message
        try:
            return save_chat_message(
                session_id=session_id,
                role=role,
                text=text,
                rewritten_query=rewritten_query,
                item_names=item_names or [],
                message_id=message_id, clarifies_message=clarifies_message, accessories=accessories,
            )
        except Exception:
            self.logger.warning("保存消息失败")
            return ""

    def _load_long_term_memory(self, session_id: str, query: str) -> Dict[str, Any]:
        """读取长期记忆摘要和相关历史片段，失败时降级为空。"""
        if not getattr(self.config, "long_term_memory_enabled", True):
            return {"summary": "", "profile": {}, "snippets": [], "context": ""}

        try:
            from knowledge.tools.chat_memory_utils import (
                format_memory_context,
                get_memory_summary,
                retrieve_memory_snippets,
            )

            summary_doc = get_memory_summary(session_id)
            snippets = retrieve_memory_snippets(
                session_id,
                query,
                top_k=getattr(self.config, "memory_recall_top_k", 3),
            )
            context = format_memory_context(
                summary_doc,
                snippets,
                getattr(self.config, "memory_summary_max_chars", 1500)
                + getattr(self.config, "memory_snippet_max_chars", 1200),
            )
            return {
                "summary": summary_doc.get("summary", ""),
                "profile": summary_doc.get("profile", {}),
                "snippets": snippets,
                "context": context,
            }
        except Exception:
            self.logger.warning("读取长期记忆失败")
            return {"summary": "", "profile": {}, "snippets": [], "context": ""}

    # ================================================================== #
    #                      LLM 提取商品名称                               #
    # ================================================================== #

    def _extract_item_names(
        self,
        query: str,
        history: List[Dict],
        memory_context: str = "",
    ) -> Dict[str, Any]:
        """使用 LLM 从查询和历史中提取商品名称。

        Returns:
            {"item_names": [...], "rewritten_query": "..."}
        """

        model = self.config.item_model or os.getenv("ITEM_MODEL", "")
        client = query_llm(model, json_mode=True)

        from knowledge.tools.mongo_history_utils import dialog_rows
        history_text = "".join(
            f"{msg.get('role', 'unknown')}: {msg.get('text', '')}\n"
            for msg in dialog_rows(history)
        )

        prompt = ITEM_NAME_EXTRACT_TEMPLATE.format(
            history_text=history_text,
            memory_context=memory_context or "无长期记忆",
            query=query,
        )

        try:
            response = client.invoke([
                SystemMessage(content="你是一个专业的客服助手，擅长理解用户意图和提取关键信息。"),
                HumanMessage(content=prompt),
            ])

            content = response.content.strip()
            if content.startswith("```"):
                content = content.split("```")[1].removeprefix("json").strip()

            result = json.loads(content)
            if not isinstance(result.get("item_names"), list):
                raise ValueError("商品列表无效")
            result.setdefault("rewritten_query", query)
            result["item_names"] = [n.strip() for n in result["item_names"]]
            return result

        except Exception:
            self.logger.error("LLM 提取商品名称失败")
            raise

    # ================================================================== #
    #                  向量匹配 + 评分对齐                                 #
    # ================================================================== #

    def _match_and_align(self, item_names: List[str]) -> Dict[str, Any]:
        """向量检索 + 评分对齐。

        Returns:
            {"confirmed_item_names": [...], "options": [...]}
        """
        query_results = self._vector_search(item_names)
        if len(query_results) != len(item_names):
            raise RuntimeError("商品匹配未完成")
        return self._align_by_score(query_results)

    def _vector_search(self, item_names: List[str]) -> List[Dict[str, Any]]:
        """批量向量检索商品名称。"""
        from knowledge.tools.embedding_utils import generate_hybrid_embeddings
        from knowledge.tools.milvus_utils import (
            get_milvus_client,
            build_hybrid_search_requests,
            execute_hybrid_search,
        )

        client = get_milvus_client()
        if not client:
            self.logger.error("无法连接到 Milvus")
            return []

        collection_name = self.config.item_name_collection or os.getenv(
            "ITEM_NAME_COLLECTION", "item_name_collection"
        )

        embeddings = generate_hybrid_embeddings(item_names)
        results = []

        max_options = self.config.item_name_max_options
        dense_w = self.config.item_name_dense_weight
        sparse_w = self.config.item_name_sparse_weight

        for i, name in enumerate(item_names):
            try:
                reqs = build_hybrid_search_requests(
                    dense_vector=embeddings["dense"][i],
                    sparse_vector=embeddings["sparse"][i],
                    top_k=max_options,
                )

                search_res = execute_hybrid_search(
                    client=client,
                    collection_name=collection_name,
                    search_requests=reqs,
                    ranker_weights=(dense_w, sparse_w),
                    top_k=max_options,
                    normalize_score=True,
                    output_fields=["item_name"],
                )

                matches = [
                    {"item_name": hit["entity"]["item_name"], "score": hit["distance"]}
                    for hit in (search_res[0] if search_res else [])
                ]

                results.append({"extracted_name": name, "matches": matches})

            except Exception:
                self.logger.error("查询商品名称失败")

        return results

    def _align_by_score(self, query_results: List[Dict]) -> Dict[str, Any]:
        """根据评分对齐商品名称。

        规则:
            - score > high_threshold 且唯一 → 直接确认
            - score > high_threshold 且多条 → 优先取与提取名完全匹配的，否则取最高分
            - mid_threshold ≤ score < high_threshold → 作为候选选项
            - score < mid_threshold → 忽略
        """
        high_threshold = self.config.item_name_high_confidence
        mid_threshold = self.config.item_name_mid_confidence
        max_options = self.config.item_name_max_options

        confirmed: List[str] = []
        options: List[str] = []
        entities = []

        for res in query_results:
            extracted = (res.get("extracted_name") or "").strip()

            matches = sorted(
                res.get("matches") or [],
                key=lambda m: m.get("score", 0),
                reverse=True,
            )

            entity = {"mention": extracted, "status": "missing", "options": []}
            entities.append(entity)

            high = [m for m in matches if m["score"] > high_threshold]
            mid = [m for m in matches if m["score"] >= mid_threshold]

            if high:
                exact = next(
                    (m for m in high if m["item_name"].strip() == extracted),
                    None
                )
                entity.update(status="confirmed", name=(exact or high[0])["item_name"])
                confirmed.append(entity["name"])
            elif mid:
                entity.update(status="ambiguous", options=[m["item_name"] for m in mid[:max_options]])
                options.extend(entity["options"])

        return {
            "entities": entities,
            "confirmed_item_names": confirmed,
            "options": options[:max_options],
        }

    # ================================================================== #
    #                      状态更新 & 历史写入                             #
    # ================================================================== #

    def _update_state(self, state, result, rewritten_query):
        state["entities"] = result.get("entities", [])
        state["item_names"] = result.get("confirmed_item_names", [])
        state["rewritten_query"] = rewritten_query
        missing = [item for item in state["entities"] if item["status"] != "confirmed"]
        if not state["item_names"] or missing:
            prompts = []
            for item in missing:
                choices = "、".join(item["options"])
                prompts.append(item["mention"] + (f"（{choices}）" if choices else ""))
            subject = "、".join(prompts) or "商品"
            state.update(answer=f"请确认{subject}的具体型号。", outcome="clarification")
        return state

    @staticmethod
    def _related_question(history):
        if len(history) < 2:
            return
        question, reply = history[-2:]
        ref = reply.get("clarifies_message")
        if (not ref or reply.get("role") != "assistant" or question.get("role") != "user"
                or ref != question.get("_id")):
            return None
        return question

    def _backfill_history_item_names(self, question, item_names, session_id):
        from knowledge.tools.mongo_history_utils import update_message_item_names
        ref = question["_id"]
        try:
            update_message_item_names([ref], item_names, session_id=session_id)
            question["item_names"] = item_names
        except Exception:
            self.logger.warning("历史回填失败")

    def _write_history(
            self, state: QueryGraphState, session_id: str,
            rewritten_query: str,
    ):
        """将本轮对话写入历史（用户问题 + 助手回复）。"""
        query = (state.get("original_query") or "").strip()
        answer = (state.get("answer") or "").strip()
        item_names = state.get("item_names") or []

        if query:
            state["message_id"] = self._save_message(
                session_id,
                "user",
                query,
                rewritten_query=rewritten_query,
                item_names=item_names, accessories=state.get("accessories"),
            )

        if answer:
            self._save_message(
                session_id,
                "assistant",
                answer, clarifies_message=state.get("message_id", ""),
                item_names=item_names,
            )

    # ================================================================== #
    #                        调试工具                                       #
    # ================================================================== #

# ================================================================== #
#                        兼容入口                                      #
# ================================================================== #

_node_instance = ItemNameConfirmNode()


def node_item_name_confirm(state: QueryGraphState) -> QueryGraphState:
    """兼容原有调用方式的入口函数。"""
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
    print("商品名称确认节点测试")
    print("=" * 60)

    test_state = {
        "session_id": f"test_{uuid.uuid4().hex[:8]}",
        "task_id": f"task_{uuid.uuid4().hex[:8]}",
        #"original_query": "你们店里那款苏伯尔RS-12数字万用表怎么测电压？",
        "original_query": "你们的华为电脑MateBook B5-440怎么打开护眼模式？",
        "item_names": [],
        "rewritten_query": "",
        "answer": "",
        "history": [],
        "is_stream": False,
    }

    print(f"\n输入状态:")
    print(f"  session_id: {test_state['session_id']}")
    print(f"  original_query: {test_state['original_query']}")
    print("-" * 60)

    try:
        result = node_item_name_confirm(test_state)

        print("\n输出状态:")
        print(f"  item_names: {result.get('item_names')}")
        print(f"  rewritten_query: {result.get('rewritten_query')}")

        if result.get("answer"):
            print(f"\n拦截回复（流程中断）:")
            print(f"  {result.get('answer')}")
        else:
            print(f"\n确认成功，继续检索流程")

        print(f"\n历史记录条数: {len(result.get('history', []))}")

    except Exception as e:
        print(f"\n执行失败: {e}")
        import traceback
        traceback.print_exc()

    # 测试多轮对话
    print("\n" + "=" * 60)
    print("测试多轮对话（代词指代）")
    print("=" * 60)

    test_state_round2 = {
        "session_id": test_state["session_id"],
        "task_id": f"task_{uuid.uuid4().hex[:8]}",
        "original_query": "那它怎么一键恢复出厂？",
        "item_names": [],
        "rewritten_query": "",
        "answer": "",
        "history": [],
        "is_stream": False,
    }

    print(f"\n第二轮输入:")
    print(f"  original_query: {test_state_round2['original_query']}")
    print("-" * 60)

    try:
        result2 = node_item_name_confirm(test_state_round2)

        print("\n第二轮输出:")
        print(f"  item_names: {result2.get('item_names')}")
        print(f"  rewritten_query: {result2.get('rewritten_query')}")

        if result2.get("answer"):
            print(f"\n拦截回复: {result2.get('answer')}")
        else:
            print(f"\n代词已解析，确认成功")

    except Exception as e:
        print(f"\n执行失败: {e}")
