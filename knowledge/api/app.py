"""FastAPI 入口 — 挂载导入 + 查询路由 + 前端页面"""

import json
import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from knowledge.api.query_access import WORKBENCH_COOKIE, QueryOrigin, WorkbenchSessions, install_safe_errors
from fastapi.staticfiles import StaticFiles

from knowledge.api.import_file_router import router as import_router
from knowledge.api.query_router import _register_routes, create_query_app


def _single_step_template(template: str) -> str:
    """仅为显式启用的目录实例扩展来源核对，保留其它工作台的冻结模板。"""
    original = """    if(done[i]==='重排剩余任务'){
      if(!take('重排剩余任务','定向补查 2','复核条件 2')) return;"""
    with_reuse = """    // 复用单步时没有模型重排，两次补查各自的复核仍须完整。
    if(done[i]==='重排剩余任务' || done[i]==='定向补查 2'){
      if(done[i]==='重排剩余任务') i++;
      if(!take('定向补查 2','复核条件 2')) return;"""
    if template.count(original) != 1:
        raise ValueError("invalid_workbench_template")
    return template.replace(original, with_reuse)


def create_agent_app(*, service, public_catalog, simulated=False, show_origins=False) -> FastAPI:
    """仅供受信部署方单独启动。须为此实例配置专属 QUERY_ORIGIN，不能与原站共用源。"""
    from knowledge.processor.query_process.agent.catalog import B1Catalog
    from knowledge.processor.query_process.agent.origins import delivery_origins
    from knowledge.services.agent_query_service import AgentQueryService

    if (type(service) is not AgentQueryService or type(public_catalog) is not B1Catalog
            or public_catalog is not service.catalog or type(simulated) is not bool or type(show_origins) is not bool):
        raise ValueError("invalid_workbench_resources")

    template = Path(__file__).with_name("agent_workbench.html").read_text(encoding="utf-8")
    if service.reuse_single_step:
        template = _single_step_template(template)
    marker = "__WORKBENCH_DATA__"
    if template.count(marker) != 1:
        raise ValueError("invalid_workbench_template")
    data = json.dumps({"interfaces": public_catalog.interfaces, "layouts": public_catalog.layouts,
                       "simulated": simulated}).replace("<", "\\u003c")
    page = template.replace(marker, data)
    workbench = FastAPI(title="设备核验工作台", openapi_url=None)
    workbench.state.query_cookie = WORKBENCH_COOKIE
    workbench.state.workbench_sessions = WorkbenchSessions()
    if show_origins:
        workbench.state.citation_projector = delivery_origins
    workbench.add_middleware(QueryOrigin)
    install_safe_errors(workbench)
    _register_routes(workbench, query_runner=service, include_history=False)

    @workbench.get("/front/chat.html")
    async def chat():
        return HTMLResponse(page, headers={
            "Cache-Control": "no-store",
            "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; "
                                       "script-src 'unsafe-inline'; connect-src 'self'; "
                                       "base-uri 'none'; frame-ancestors 'none'; form-action 'none'",
        })

    return workbench


# ---- 文件导入路由（原版，挂在 /import 前缀下）----
app = FastAPI(title="掌柜智库 - 知识库")

app.add_middleware(
    QueryOrigin,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(import_router)
install_safe_errors(app)

# ---- 查询路由（挂载到同一实例）----
query_app = create_query_app()
for route in query_app.routes:
    app.routes.append(route)

# ---- 前端聊天页面 ----
FRONT_DIR = os.path.join(os.path.dirname(__file__), "..", "front")
if os.path.isdir(FRONT_DIR):
    app.mount("/front", StaticFiles(directory=FRONT_DIR, html=True), name="front")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("knowledge.api.app:app", host="0.0.0.0", port=8089, reload=True)
