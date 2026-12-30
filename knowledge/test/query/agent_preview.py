"""独立进程中的候选预览。默认服务不导入此模块。"""
import argparse
import os
import re
import secrets
import socket
import sys
from threading import Timer

from fastapi.responses import HTMLResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware


def _shadow_page():
    from knowledge.test.query.phase2_preview import _page
    from .agent_samples import DUAL
    html = _page().replace("Phase 2 · 受控检索", "Phase 3 · 影子路由")
    html = html.replace("想查设备接口？可以先问「A1 和 B 系列有哪些接口？」再补充「B2」。",
                        "先试试单品查参，再试双屏并用。观察两种问题各用多少项检索。")
    html = html.replace("商品、模型和检索结果均为模拟。记录仅存于本次服务内存，请勿输入真实资料。",
                        "仅预览决策和取证过程，不发布商品结论，不保存问答。请勿输入真实资料。")
    buttons = (("单品查参", "A1 有哪些接口？"), ("双屏并用", DUAL),
               ("缺少型号", "H1 通过扩展坞接 S1 和 S2"), ("计划拒绝", "A1、B2 模拟非法计划"),
               ("打个招呼", "你好"))
    content = "".join(f'<button data-query="{q}" title="{q}">{name}</button>' for name, q in buttons)
    html = re.sub(r'<button data-query=.*?</div>', content + "</div>", html, count=1, flags=re.S)
    return html.replace("故障后可以直接试一次单品查询。", "所有样例均为单轮。")


def _configure(patch, origin, host, page, *, lab_factory=None):
    from knowledge.api import query_access, query_router
    from knowledge.test.query.phase2_fixtures import install_stores
    from .agent_samples import SampleLab

    match = re.fullmatch(r"http://127\.0\.0\.1:([1-9][0-9]{3,4})", origin)
    if not match or not 1024 <= int(match[1]) <= 65535 or int(match[1]) in (18761, 18762):
        raise ValueError("invalid_preview_origin")
    patch.setenv("QUERY_ORIGIN", origin)
    patch.setenv("QUERY_SIGNING_KEY", secrets.token_urlsafe(48))
    patch.setattr(query_access, "COOKIE", "agent_preview_" + match[1])
    lab = (lab_factory or SampleLab)()
    lab.install(patch)
    install_stores(patch, lab)
    patch.setattr(query_router, "query_app", host)
    app = query_router.create_query_app()
    app.state.lab = lab
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1"])

    @app.get("/front/chat.html")
    def chat():
        return HTMLResponse(page(), headers={
            "Cache-Control": "no-store",
            "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; "
                                       "script-src 'unsafe-inline'; connect-src 'self'; "
                                       "base-uri 'none'; frame-ancestors 'none'; form-action 'none'",
        })
    return app


def tool_run(state):
    from knowledge.processor.query_process.agent.tools import ToolRun
    from knowledge.processor.query_process.retrieval.registry import Registry
    from knowledge.processor.query_process.config import get_config
    from knowledge.utils.task_utils import query_session
    task = state["task_id"]
    run = ToolRun(Registry(get_config()), session=query_session(task), task_id=task, snapshot="demo-v1")
    run.authority.check_scope(state)
    return run


class ShadowHost:
    def stream(self, state):
        from knowledge.processor.query_process.agent.graph import AgentGraph
        from knowledge.processor.query_process.agent.model import StructuredModel
        from .agent_samples import resolve, SamplePlanner

        run = tool_run(state)
        model = StructuredModel(SamplePlanner(), check=run.check)
        result = AgentGraph(run, model).invoke(resolve(state["original_query"]))
        from knowledge.utils.task_utils import add_done_task
        run.check()
        add_done_task(state["task_id"], "路径判断")
        for index in range(result.get("usage", {}).get("attempts", 0)):
            add_done_task(state["task_id"], f"检索任务 {index + 1}")
        choice = result["decision"]
        text = {"direct": "直接回复 · 无需检索。",
                "clarify": "请确认" + "、".join(choice["missing"]) + "的型号。",
                "failed": "识别未完成。", "plan_rejected": "计划已拒绝 · 未发出检索。"}.get(result.get("stop"))
        if not text:
            mode = "快速检索" if choice["path"] == "fast" else "动态计划"
            text = (f'{mode} · 已执行 {result["usage"]["attempts"]} 项检索，'
                    f'获得 {len(result["pool"]["evidence"])} 份不同来源。')
        run.check()
        yield {"answer_output": {"answer": text, "outcome": "clarification" if choice["missing"] else "answer"}}


def create_shadow(patch, origin):
    return _configure(patch, origin, ShadowHost(), _shadow_page)


def serve(factory, port, lifetime):
    import pytest
    import uvicorn
    if not 1 <= lifetime <= 86400:
        raise ValueError("invalid_duration")
    os.environ.update(PYTHON_DOTENV_DISABLED="1", HF_HUB_OFFLINE="1", LANGSMITH_TRACING="false",
                      LANGCHAIN_TRACING="false", LANGCHAIN_TRACING_V2="false")

    def offline(event, args):
        if event == "socket.connect" and sys._getframe(1).f_code is not getattr(socket.socketpair, "__code__", None):
            raise OSError("offline preview")
        if event == "socket.getaddrinfo" and args[0] not in ("127.0.0.1", "::1", None):
            raise OSError("offline preview")

    sys.addaudithook(offline)
    with pytest.MonkeyPatch.context() as patch:
        app = factory(patch, f"http://127.0.0.1:{port}")
        server = uvicorn.Server(uvicorn.Config(
            app, host="127.0.0.1", port=port, proxy_headers=False, access_log=False, log_level="error"))
        expiry = Timer(lifetime, setattr, args=(server, "should_exit", True))
        expiry.daemon = True
        expiry.start()
        try:
            server.run()
        finally:
            expiry.cancel()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="本地影子路由")
    parser.add_argument("--port", type=int, default=18783)
    parser.add_argument("--lifetime", type=int, default=3600)
    args = parser.parse_args()
    serve(create_shadow, args.port, args.lifetime)
