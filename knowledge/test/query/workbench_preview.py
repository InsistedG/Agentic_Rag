"""独立回环工作台。真实单轮宿主，只接合成客户端、手册和内存存储。"""
import argparse
import secrets

from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import agent_preview
from .workbench_catalog import INTERFACES, LAYOUTS


PORT = 18767


def create_preview(patch, origin):
    if type(origin) is not str or origin != f"http://127.0.0.1:{PORT}":
        raise ValueError("invalid_preview_origin")

    # 在 serve 关闭外联和环境文件加载后才导入查询模块。
    from knowledge.api.app import create_agent_app
    from knowledge.processor.query_process.agent.catalog import B1Catalog
    from knowledge.processor.query_process.config import get_config
    from knowledge.processor.query_process.retrieval.registry import Registry
    from knowledge.services.agent_query_service import AgentQueryService
    from .agent_samples import SamplePlanner
    from .decision_samples import DecisionLab
    from .memory_samples import preview_chapters
    from .phase2_fixtures import install_stores

    patch.setenv("QUERY_ORIGIN", origin)
    patch.setenv("QUERY_SIGNING_KEY", secrets.token_urlsafe(48))
    lab = DecisionLab(preview_chapters)
    lab.install(patch)
    install_stores(patch, lab)
    catalog = B1Catalog(interfaces=INTERFACES, layouts=LAYOUTS)
    service = AgentQueryService(catalog=catalog, registry=Registry(get_config()),
                                snapshot="workbench-v1", planner=SamplePlanner())
    app = create_agent_app(service=service, public_catalog=service.catalog, simulated=True, show_origins=True)
    app.state.query_cookie = f"workbench_preview_{PORT}"
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1"])
    app.state.lab = lab
    return app


def main(argv=None):
    parser = argparse.ArgumentParser(description="本机单轮设备核验工作台")
    parser.add_argument("--port", type=int, choices=[PORT], default=PORT)
    parser.add_argument("--lifetime", type=int, default=86400)
    args = parser.parse_args(argv)
    agent_preview.serve(create_preview, args.port, args.lifetime)


if __name__ == "__main__":
    main()
