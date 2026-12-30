"""只为回环预览装配目录会话。入口先禁外联，再加载候选模型和内存替身。"""
from pathlib import Path
import secrets

from fastapi.responses import HTMLResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import agent_preview


PORT = 18777
ORIGIN = f"http://127.0.0.1:{PORT}"


def _manual_service(patch, origin):
    from knowledge.processor.query_process.agent.catalog import B1Catalog
    from knowledge.processor.query_process.config import get_config
    from knowledge.processor.query_process.retrieval.registry import Registry
    from knowledge.services.agent_query_service import AgentQueryService
    from .agent_samples import SamplePlanner
    from .manual_memory_preview import ManualLab
    from .phase2_fixtures import install_stores

    patch.setenv("QUERY_ORIGIN", origin)
    patch.setenv("QUERY_SIGNING_KEY", secrets.token_urlsafe(48))
    lab = ManualLab()
    lab.install(patch)
    install_stores(patch, lab)
    layouts = tuple(("H1", dock, "S1", "S2") for dock in ("D1", "D2", "D3", "D5"))
    return AgentQueryService(catalog=B1Catalog(layouts=layouts), registry=Registry(get_config()),
                             planner=SamplePlanner(), snapshot="manual-session-v1",
                             read_mode_paragraphs=True)


def create_preview(patch, origin):
    if type(origin) is not str or origin != ORIGIN:
        raise ValueError("invalid_catalog_session_origin")

    from knowledge.api.session_workbench import create_session_workbench
    service = _manual_service(patch, origin)
    app = create_session_workbench(query=service, show_origins=True)
    app.state.query_cookie = f"catalog_preview_{PORT}"
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1"])
    page = Path(__file__).with_name("catalog_session_lab.html").read_text("utf8")

    @app.get("/front/chat.html")
    def chat():
        return HTMLResponse(page, headers={
            "Cache-Control": "no-store",
            "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; "
                                       "script-src 'unsafe-inline'; connect-src 'self'; "
                                       "base-uri 'none'; frame-ancestors 'none'; form-action 'none'",
            "Referrer-Policy": "no-referrer",
            "X-Content-Type-Options": "nosniff",
        })
    return app


if __name__ == "__main__":
    agent_preview.serve(create_preview, PORT, 28800)
