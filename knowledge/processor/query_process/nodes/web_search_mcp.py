"""MCP 网络搜索节点

通过 MCP 协议调用网络搜索服务获取外部信息。
使用 OpenAI Agents SDK 的 MCPServerSse 连接百炼 DashScope 搜索服务。
"""

import json
import asyncio
from typing import Any

from knowledge.processor.query_process.base import BaseNode, DispatchFailure, setup_logging
from knowledge.processor.query_process.state import QueryGraphState


class WebSearchMcpNode(BaseNode):
    """MCP 网络搜索节点。

    通过 MCP 协议（SSE 模式）连接到 DashScope 网络搜索服务，
    根据用户查询获取相关的网络搜索结果。
    """

    name = "web_search_mcp"

    def process(self, state: QueryGraphState) -> QueryGraphState:
        query = state.get("original_query", "").strip()
        if (not query or query != state.get("rewritten_query", "").strip()
                or query not in self.config.web_public_queries):
            return {"web_search_docs": [], "_status": "skipped", "_reason": "web_not_allowed"}

        async def search():
            from knowledge.tools.milvus_utils import query_deadline
            import time
            deadline = query_deadline.get()
            remaining = deadline - time.monotonic() if deadline is not None else self.config.web_timeout_s
            if remaining <= 0:
                raise TimeoutError
            async with asyncio.timeout(remaining):
                if hasattr(self, "diagnostics"):
                    self._remaining = remaining
                return await self._mcp_call(query)

        result = asyncio.run(search())
        docs = []
        governed = hasattr(self, "diagnostics")
        if governed and (not isinstance(result, dict) or not isinstance(result.get("pages"), list)):
            raise ValueError("invalid_response")
        invalid = blank = 0
        for rank, item in enumerate((result or {}).get("pages") or [], 1):
            if governed and (not isinstance(item, dict) or "snippet" not in item
                             or any(item.get(k) is not None and not isinstance(item[k], str)
                                    for k in ("snippet", "title", "url"))):
                invalid += 1
                continue
            snippet = (item.get("snippet") or "").strip()
            if snippet:
                docs.append({"snippet": snippet, "url": (item.get("url") or "").strip(),
                             "title": (item.get("title") or "").strip()})
                if governed:
                    docs[-1]["_rank"] = rank
            else:
                blank += 1
        if governed:
            self.diagnostics.update(invalid=invalid, blank=blank, valid=len(docs))
        return {"web_search_docs": docs}

    async def _mcp_call(self, query: str) -> Any:
        """调用 MCP 搜索服务。

        使用 OpenAI Agents SDK 的 MCPServerSse 客户端，
        以 SSE 模式连接 DashScope 百炼平台的 Web 搜索 MCP 服务。
        """
        from agents.mcp import MCPServerStreamableHttp

        timeout = getattr(self, "_remaining", self.config.web_timeout_s)
        mcp_client = MCPServerStreamableHttp(
            name="通用搜索",
            params={
                "url": self.config.mcp_dashscope_base_url,
                "headers": {"Authorization": f"Bearer {self.config.openai_api_key}"},
                "timeout": timeout,
                "sse_read_timeout": timeout,
            },
            cache_tools_list=True,
            client_session_timeout_seconds=timeout,
        )
        failed = True
        try:
            await mcp_client.connect()
            execute_result = await mcp_client.call_tool(
                tool_name="bailian_web_search",
                arguments={"query": query, "count": 5},
            )
            if hasattr(self, "diagnostics") and getattr(execute_result, "isError", False):
                raise ValueError("invalid_response")
            response = (json.loads(execute_result.content[0].text)
                        if execute_result and execute_result.content else None)
            failed = False
            return response
        finally:
            try:
                await mcp_client.cleanup()
            except Exception:
                if not hasattr(self, "diagnostics"):
                    raise
                self.diagnostics["cleanup_failed"] = 1
                if not failed:
                    raise DispatchFailure("cleanup_failed") from None


# ================================================================== #
#                        兼容入口                                      #
# ================================================================== #

_node_instance = WebSearchMcpNode()


def node_web_search_mcp(state: QueryGraphState) -> QueryGraphState:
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
    print("MCP 网络搜索节点测试")
    print("=" * 60)

    test_state = {
        "session_id": f"test_{uuid.uuid4().hex[:8]}",
        "task_id": f"task_{uuid.uuid4().hex[:8]}",
        "rewritten_query": "华为MateBook B5-440电脑如何打开护眼模式？",
        "item_names": ["华为MateBook B5-440笔记本电脑"],
    }

    print(f"\n【输入状态】")
    print(f"  rewritten_query: {test_state['rewritten_query']}")
    print("-" * 60)

    try:
        result = node_web_search_mcp(test_state)
        docs = result.get("web_search_docs", [])

        if not docs:
            print("\n搜索执行完成，但未返回任何结果。")
        else:
            print(f"\n搜索到 {len(docs)} 条结果:")
            for i, doc in enumerate(docs, 1):
                print(f"  [{i}] 标题: {doc.get('title', '无标题')}")
                print(f"      链接: {doc.get('url', '无链接')}")
                snippet = doc.get("snippet", "")
                print(f"      摘要: {snippet}")
                print()

    except Exception as e:
        print(f"\n执行失败: {e}")
        import traceback
        traceback.print_exc()
