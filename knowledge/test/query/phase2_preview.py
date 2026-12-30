"""Phase 2 一次性回环预览。只在独立进程安装客户端和内存集合替身。"""
import argparse
from collections import deque
import os
import re
import secrets
import socket
import sys
import threading
import time

from fastapi.responses import HTMLResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

from knowledge.test.query.phase1_preview import _page as original_page
from knowledge.test.query.phase2_fixtures import Host, Lab, install_stores


class PreviewLab(Lab):
    """保留真实节点和客户端边界，只持有计数，不收集模型提示及重排文本。"""

    def __init__(self, delay):
        super().__init__(delay=delay)
        self.prompts = deque(maxlen=0)
        self.pairs = deque(maxlen=0)
        self.limits = deque(maxlen=0)
        self.worker = threading.local()
        self.late = threading.Event()

    def observe(self, event):
        self.count("status:" + event["status"])

    def invoke(self, prompt):
        if (isinstance(prompt, list) and prompt[-1].content.startswith("用户问题：")
                and "模拟全部失败" in prompt[-1].content):
            raise RuntimeError("simulated_kg_failure")
        return super().invoke(prompt)

    def encode(self, texts):
        self.worker.slow = any("模拟单路超时" in t and t.endswith("SYNTH-HYPOTHESIS") for t in texts)
        self.worker.fail = any("模拟全部失败" in t for t in texts)
        return super().encode(texts)

    def hybrid_search(self, **kwargs):
        from knowledge.tools.milvus_utils import query_deadline

        if kwargs["collection_name"] == "chunks" and self.worker.fail:
            raise RuntimeError("simulated_lookup_failure")
        rows = super().hybrid_search(**kwargs)
        if kwargs["collection_name"] == "chunks" and self.worker.slow:
            # 客户端已取到原片，故意让同步返回越过本分支的绝对截止。
            time.sleep(max(0., query_deadline.get() - time.monotonic()) + .08)
            self.late.set()
        return rows


def _page():
    html = original_page().replace("Phase 1 离线验收", "Phase 2 · 受控检索")
    html = html.replace("模拟商品和回答", "离线模拟")
    html = html.replace("你好，我是问器知识库客服。你可以直接提问，我会在“阶段进度”里展示处理过程。",
                        "想查设备接口？可以先问「A1 和 B 系列有哪些接口？」再补充「B2」。")
    html = html.replace("本页仅试用界面与对话流程。记录只保存在本次服务内存中，请勿输入真实资料。",
                        "商品、模型和检索结果均为模拟。记录仅存于本次服务内存，请勿输入真实资料。")
    html = html.replace("点样例填入问题，再点发送。可以试试先选「多型号追问」，再选「补充 B2」。",
                        "选择样例填入问题，再点发送。故障后可以直接试一次单品查询。")
    html = html.replace('<button data-query="A1 模拟中断"', """
        <button data-query="A1 模拟单路超时" title="HyDE 超时，其他来源仍能提供 A1 的接口资料。">单路超时</button>
        <button data-query="A1 模拟全部失败" title="检索服务均不可用，这次回答应显示未完成。">全部失败</button>
        <button data-query="A1 模拟中断" """.rstrip())
    # 中文失败提示和同步、流式终态均使用正式页实现。
    html = html.replace("</head>", """
      <style>
        .logo{display:grid;place-items:center;color:white}
        .title strong{font-size:16px}
        .title span{color:#94c7dc;margin-top:5px}
        .samples p{min-height:18px}
        .samples button{transition:background .12s}
        .samples button[data-query*="模拟"]{color:#f0ca96;background:#302a2c;border-color:#604c41}
        .samples button[data-query*="模拟"]:hover{background:#49382f}
        .samples button:focus-visible,.send:focus-visible,.btn:focus-visible{outline:2px solid white}
        .msg.bot .bubble:has(.progress){white-space:normal}
        .msg.bot .answer{white-space:pre-wrap}
        .bubble{overflow-wrap:anywhere}
        @media(max-width:620px){
          body{padding:0}.app{height:100dvh;border:0;border-radius:0}
          .topbar{flex-wrap:wrap;padding:10px 12px;gap:8px}
          .brand{min-width:0}.top-actions{gap:6px;white-space:nowrap}
          .samples{padding:8px 12px 2px}.samples div{gap:5px}
          .samples button{padding:6px 8px;font-size:12px}
          .bubble{max-width:96%}.hint{display:none}
        }
      </style>
    </head>""")
    return html.replace('<div class="logo"></div>', """
        <div class="logo" aria-hidden="true">
          <svg viewBox="0 0 24 24" width="25" height="25" stroke="currentColor"
               fill="none" stroke-linejoin="round" stroke-linecap="round" stroke-width="1.7">
            <path d="M3 6l9-4 9 4-9 4z M3 11l9 4 9-4 M3 16l9 4 9-4"/>
          </svg>
        </div>""")


def create_preview(patch, origin, *, delay=0):
    from knowledge.api import query_access
    from knowledge.api.query_router import create_query_app
    from knowledge.processor.query_process.config import get_config

    match = re.fullmatch(r"http://127\.0\.0\.1:([1-9][0-9]{3,4})", origin)
    if not match or not 1024 <= int(match[1]) <= 65535 or match[1] == "18761":
        raise ValueError("invalid_preview_origin")
    patch.setenv("QUERY_ORIGIN", origin)
    patch.setenv("QUERY_SIGNING_KEY", secrets.token_urlsafe(48))
    patch.setattr(query_access, "COOKIE", "phase2_preview_" + match[1])
    lab = PreviewLab(delay)
    lab.install(patch)
    install_stores(patch, lab)
    patch.setattr(get_config(), "hyde_timeout_s", .6)
    host = Host(observer=lab.observe)
    host.bind(patch)
    app = create_query_app()
    app.state.lab = lab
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
    import pytest
    import uvicorn
    parser = argparse.ArgumentParser(description="Phase 2 回环模拟聊天")
    parser.add_argument("--port", type=int, default=18762)
    parser.add_argument("--lifetime", type=int, default=86400)
    args = parser.parse_args()
    if not 1 <= args.lifetime <= 86400:
        parser.error("体验时长需在 1 至 86400 秒内")
    origin = f"http://127.0.0.1:{args.port}"
    os.environ.update(PYTHON_DOTENV_DISABLED="1", HF_HUB_OFFLINE="1", LANGSMITH_TRACING="false",
                      LANGCHAIN_TRACING="false", LANGCHAIN_TRACING_V2="false")

    def offline(event, args):
        # Windows asyncio 需要回环 socketpair 唤醒。禁止其他连接及外部名称解析。
        if event == "socket.connect" and sys._getframe(1).f_code is not getattr(socket.socketpair, "__code__", None):
            raise OSError("offline preview")
        if event == "socket.getaddrinfo" and args[0] not in ("127.0.0.1", "::1", None):
            raise OSError("offline preview")

    sys.addaudithook(offline)
    with pytest.MonkeyPatch.context() as patch:
        app = create_preview(patch, origin, delay=.055)
        server = uvicorn.Server(uvicorn.Config(
            app, host="127.0.0.1", port=args.port, proxy_headers=False, access_log=False, log_level="error",
        ))
        expiry = threading.Timer(args.lifetime, setattr, args=(server, "should_exit", True))
        expiry.daemon = True
        expiry.start()
        try:
            server.run()
        finally:
            expiry.cancel()


if __name__ == "__main__":
    main()
