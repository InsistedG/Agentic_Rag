"""仅供独立进程和隔离测试使用的 Phase 1 页面验收入口。"""
import re
import secrets
import time
from pathlib import Path

from types import SimpleNamespace

from bson import ObjectId
from fastapi.responses import HTMLResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware


def _page():
    source = Path(__file__).resolve().parents[2] / "front" / "chat.html"
    html = source.read_text(encoding="utf-8")
    # 只在测试响应里提示隔离边界，外部 Markdown 脚本缺席时使用原页面的纯文本回退。
    html = re.sub(r'<script src="[^"]+"></script>', "", html)
    html = html.replace("<title>问器知识库</title>", "<title>Phase 1 离线验收 · 问器知识库</title>")
    html = html.replace("在线 · 可查询知识库与联网信息", "Phase 1 离线验收 · 模拟商品和回答")
    html = html.replace("提示：可以问“如何使用万用表测量电压？”",
                        "本页仅试用界面与对话流程。记录只保存在本次服务内存中，请勿输入真实资料。")
    samples = """
    <style>
      .samples{padding:12px 16px 4px;border-top:1px solid var(--border)}
      .samples div{display:flex;gap:7px;flex-wrap:wrap}
      .samples button{color:#bae6fd;border:1px solid #345570;background:#182f47;
        border-radius:8px;padding:6px 11px;cursor:pointer;font:inherit;font-size:13px}
      .samples button:hover,.samples button:focus-visible{background:#234b69}
      .samples p{margin:8px 0 4px;font-size:12px;color:#b6c7da;line-height:1.5}
    </style>
    <section class="samples" aria-label="验收样例">
      <div>
        <button data-query="A1 有哪些接口？" title="查看 A1 的接口说明和阶段进度。">单品查询</button>
        <button data-query="A1 和 B 系列有哪些接口？" title="只需确认 B 系列的型号，A1 已确认。">多型号追问</button>
        <button data-query="B2" title="接着上一条追问发送，查看 A1 和 B2 两份资料。">补充 B2</button>
        <button data-query="C1 有哪些接口？" title="型号已识别，资料不足时应明确提示。">资料不足</button>
        <button data-query="A1 模拟中断" title="应提示未完成。再发单品查询，可以继续使用。">模拟中断</button>
      </div>
      <p aria-live="polite">点样例填入问题，再点发送。可以试试先选「多型号追问」，再选「补充 B2」。</p>
    </section>
    <script>
      document.querySelectorAll('.samples button').forEach(button => {
        button.addEventListener('click', () => {
          const field = document.getElementById('input');
          field.value = button.dataset.query;
          document.querySelector('.samples p').textContent = button.title;
          field.focus();
        });
      });
    </script>
    """
    return html.replace('<div class="composer">', samples + '<div class="composer">')


class _Messages:
    """只替代本页用到的集合操作，消息窗口、角色和回填仍走原工具。"""

    def __init__(self):
        self.rows = {}

    def insert_one(self, doc):
        key = ObjectId()
        self.rows[key] = dict(doc, _id=key)
        return SimpleNamespace(inserted_id=key)

    def find(self, where):
        # 与 get_recent_messages 的降序读取一致。同会话写入已经过会话锁。
        items = [dict(row) for row in self.rows.copy().values() if row["session_id"] == where["session_id"]]
        items.sort(key=lambda row: (row["timestamp"], row["_id"]), reverse=True)
        return SimpleNamespace(sort=lambda keys: SimpleNamespace(limit=lambda n: items[:n]))

    def update_many(self, where, change):
        for key in where["_id"]["$in"]:
            row = self.rows.get(key)
            if row and row["session_id"] == where["session_id"]:
                row.update(change["$set"])

    def delete_many(self, where):
        keys = [key for key, row in self.rows.copy().items() if row["session_id"] == where["session_id"]]
        for key in keys:
            self.rows.pop(key)
        return SimpleNamespace(deleted_count=len(keys))


_SAMPLES = {
    "A1": "A1 有两个 USB-A 接口和一个 HDMI 接口。",
    "B1": "B1 有一个 USB-C 接口和一个 HDMI 接口。",
    "B2": "B2 有两个 USB-C 接口和一个 DP 接口。",
}


def _extract(self, query, history, **kwargs):
    text = re.sub(r"B\s+系列", "B系列", query.upper())
    names = re.findall(r"(?<![A-Z0-9])(?:[A-Z]\d+|B系列)(?![A-Z0-9])", text)
    return {"item_names": list(dict.fromkeys(names)), "rewritten_query": query,
            "resolves_previous": query.strip().upper() in ("B1", "B2")}


def _matches(self, names):
    def choices(name):
        if name == "B系列":
            return [{"item_name": item, "score": 0.65} for item in ("B1", "B2")]
        if name in _SAMPLES or name == "C1":
            return [{"item_name": name, "score": 0.98}]
        return []

    return [{"extracted_name": name, "matches": choices(name)} for name in names]


def _sample_branch(key):
    def process(self, state):
        return {key: [{"chunk_id": i, "item_name": model, "content": text}
                      for i, (model, text) in enumerate(_SAMPLES.items(), 1)
                      if model in state["item_names"]]}
    return process


class _SampleModel:
    """仅返回实际进入本轮提示的合成资料。模拟中断时，结束标记只放在尾块。"""

    def __init__(self, delay):
        self.delay = delay

    def invoke(self, prompt):
        context = prompt.partition("【参考内容】")[2].partition("【长期记忆】")[0]
        query = prompt.rpartition("【用户问题】")[2].partition("要求：")[0]
        lines = [line for line in context.splitlines() if line in _SAMPLES.values()]
        interrupted = "模拟中断" in query
        return SimpleNamespace(content="这是一段未完成的回答" if interrupted else "\n".join(lines),
                               response_metadata={"finish_reason": "length" if interrupted else "stop"})

    def stream(self, prompt):
        response = self.invoke(prompt)
        for start in range(0, len(response.content), 2):
            if self.delay:
                time.sleep(self.delay)
            yield SimpleNamespace(content=response.content[start:start + 2])
        yield SimpleNamespace(content="", response_metadata=response.response_metadata)


def _install_samples(patch, delay):
    from knowledge.api import query_access
    from knowledge.processor.query_process.config import get_config
    from knowledge.processor.query_process.nodes.item_name_confirm import ItemNameConfirmNode
    from knowledge.processor.query_process.nodes.search_embedding import SearchEmbeddingNode
    from knowledge.processor.query_process.nodes.search_embedding_hyde import SearchEmbeddingHydeNode
    from knowledge.processor.query_process.nodes.query_kg import QueryKgNode
    from knowledge.test.query.conftest import SessionStore
    from knowledge.tools import chat_memory_utils, llm_utils, mongo_history_utils, reranker_utils

    controls, messages = SessionStore(), _Messages()
    patch.setattr(query_access, "_controls", lambda: controls)
    patch.setattr(mongo_history_utils, "_get_collection", lambda: messages)
    patch.setattr(get_config(), "long_term_memory_enabled", False)
    patch.setattr(get_config(), "web_public_queries", ())
    patch.setattr(chat_memory_utils, "clear_summary", lambda scope: None)
    patch.setattr(chat_memory_utils, "clear_fragments", lambda scope: None)
    patch.setattr(ItemNameConfirmNode, "_extract_item_names", _extract)
    patch.setattr(ItemNameConfirmNode, "_vector_search", _matches)
    patch.setattr(SearchEmbeddingNode, "process", _sample_branch("embedding_chunks"))
    patch.setattr(SearchEmbeddingHydeNode, "process", _sample_branch("hyde_embedding_chunks"))
    patch.setattr(QueryKgNode, "process", lambda self, state: {"kg_chunks": []})
    patch.setattr(reranker_utils, "get_reranker_model", lambda: None)
    patch.setattr(llm_utils, "get_llm_client", lambda: _SampleModel(delay))


def create_preview(patch, origin, *, delay=0):
    from knowledge.api import query_access
    from knowledge.api.query_router import create_query_app

    patch.setenv("QUERY_ORIGIN", origin)
    patch.setenv("QUERY_SIGNING_KEY", secrets.token_urlsafe(48))
    patch.setattr(query_access, "COOKIE", "phase1_preview_" + origin.rsplit(":", 1)[-1])
    _install_samples(patch, delay)
    app = create_query_app()
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1"])

    @app.get("/front/chat.html")
    def page():
        return HTMLResponse(_page(), headers={
            "Cache-Control": "no-store",
            "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; "
                                       "script-src 'unsafe-inline'; connect-src 'self'; "
                                       "base-uri 'none'; frame-ancestors 'none'; form-action 'none'",
        })

    return app


def main():
    """单进程、仅回环、临时数据。不要把这个实例挂载到业务应用。"""
    import argparse
    import os
    import socket
    import sys
    import threading

    import pytest
    import uvicorn

    parser = argparse.ArgumentParser(description="启动 Phase 1 隔离功能验收页")
    parser.add_argument("--port", type=int, default=18761)
    port = parser.parse_args().port
    if not 1024 <= port <= 65535:
        parser.error("请使用 1024 至 65535 的本地端口")
    origin = f"http://127.0.0.1:{port}"
    os.environ.update(PYTHON_DOTENV_DISABLED="1", HF_HUB_OFFLINE="1", LANGSMITH_TRACING="false",
                      LANGCHAIN_TRACING="false", LANGCHAIN_TRACING_V2="false")

    # 禁用出站连接。Windows 的 asyncio 会为唤醒事件循环建立本机 socketpair。
    def offline(event, args):
        if event == "socket.connect" and sys._getframe(1).f_code is not getattr(socket.socketpair, "__code__", None):
            raise OSError("offline preview")

    sys.addaudithook(offline)
    with pytest.MonkeyPatch.context() as patch:
        app = create_preview(patch, origin, delay=0.09)
        server = uvicorn.Server(uvicorn.Config(
            app, host="127.0.0.1", port=port, proxy_headers=False, access_log=False, log_level="error",
        ))
        expiry = threading.Timer(24 * 3600, setattr, args=(server, "should_exit", True))
        expiry.daemon = True
        expiry.start()
        print(f"{origin}/front/chat.html", flush=True)
        try:
            server.run()
        finally:
            expiry.cancel()


if __name__ == "__main__":
    main()
