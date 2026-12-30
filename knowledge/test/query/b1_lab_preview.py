"""本机 B1 会话演示。模拟客户端只提供工具回执，交付与当前设备由真实服务控制。"""
import json
import secrets
from pathlib import Path

from fastapi.responses import HTMLResponse

from starlette.middleware.trustedhost import TrustedHostMiddleware


PORT = 18780
ORIGIN = f"http://127.0.0.1:{PORT}"

DOCKS = ("D1", "D2", "D6", "D7", "D8")


def chapters(name, channel):
    # 两个频率的原文同时检索，不按用户提问挑答案。
    if (name in ("D1", "D2") and channel != "kg") or (name == "S1" and channel != "hyde"):
        return []
    if channel == "hyde" and name in ("D7", "D8"):
        if name == "D7":
            raise TimeoutError("SYNTHETIC_TIMEOUT")
        return []
    if name in DOCKS:
        attribute = "HDMI 与 VGA 同时输出"
    else:
        attribute = {"H1": "双路输出", "S1": "VGA 输入", "S2": "HDMI 输入"}.get(name)
    if not attribute:
        return []
    rows = []
    for hz in (60, 75):
        verb = "不支持" if name == "D1" and hz == 75 else "支持"
        rows.append(f"{name} 在 1080p {hz}Hz 下{verb} {attribute}。")
    if name == "D6":
        rows.append("D6 在所有显示模式下 HDMI 和 VGA 不能同时工作。")
    return rows


def create_preview(patch, origin):
    if type(origin) is not str or origin != ORIGIN:
        raise ValueError("invalid_b1_lab_origin")
    from knowledge.api.session_workbench import create_session_workbench
    from knowledge.processor.query_process.agent.catalog import B1Catalog
    from knowledge.processor.query_process.config import get_config
    from knowledge.processor.query_process.retrieval.registry import Registry
    from knowledge.services.agent_query_service import AgentQueryService
    from .agent_samples import SamplePlanner
    from .b1_lab_page import render
    from .decision_samples import DecisionLab
    from .phase2_fixtures import install_stores

    class LabPlanner(SamplePlanner):
        def invoke(self, messages):
            result = super().invoke(messages)
            body = json.loads(messages[-1].content)
            if "allowed" not in body:
                # D7 和 D8 的取证计划完全相同，唯一的差异在辅助渠道的回执。
                for goal in body.get("goals", ()):
                    if goal["item"] in ("D7", "D8"):
                        plan = json.loads(result.content)
                        plan["steps"].append(dict(key="aux", goal=goal["key"], tool="hyde"))
                        result.content = json.dumps(plan)
            return result

    patch.setenv("QUERY_ORIGIN", origin)
    patch.setenv("QUERY_SIGNING_KEY", secrets.token_urlsafe(48))
    lab = DecisionLab(chapters)
    lab.install(patch)
    install_stores(patch, lab)
    layouts = tuple(("H1", dock, "S1", "S2") for dock in DOCKS)
    query = AgentQueryService(catalog=B1Catalog(layouts=layouts), registry=Registry(get_config()),
                              planner=LabPlanner(), snapshot="b1-lab-v1", reuse_single_step=True)
    app = create_session_workbench(query=query, show_origins=True)
    app.state.lab = lab
    app.state.query_cookie = f"b1_lab_{PORT}"
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1"])

    page = render(Path(__file__).with_name("catalog_session_lab.html").read_text("utf8"))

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
    from .agent_preview import serve

    serve(create_preview, PORT, 28800)
