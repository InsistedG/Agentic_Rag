"""独立本机 BGE 预览。只有显式启动时加载权重。"""
import argparse
import os
from pathlib import Path
import secrets
import sys
from tempfile import TemporaryDirectory
from threading import Lock


PORT = 18770
ORIGIN = f"http://127.0.0.1:{PORT}"
QWEN_PORT = 18771
QWEN_ORIGIN = f"http://127.0.0.1:{QWEN_PORT}"
SCOPED_PORT = 18772
SCOPED_ORIGIN = f"http://127.0.0.1:{SCOPED_PORT}"
MANUAL_PORT = 18773
MANUAL_ORIGIN = f"http://127.0.0.1:{MANUAL_PORT}"
GUIDE_PORT = 18774
GUIDE_ORIGIN = f"http://127.0.0.1:{GUIDE_PORT}"
_DEFAULT_PLANNER = object()


class LiveRunner:
    def __init__(self, service, *, questions=None, targets=None):
        self.service = service
        self._questions = questions
        self._targets = targets
        self._active = None
        self._busy = Lock()

    def bound_goals(self, run):
        """依据入口原问独立核对排序目标。迟到的图线程不能读到其他任务的目标。"""
        active = self._active
        if active is None or active[0] != run.authority.task_id:
            raise ValueError("unbound_mode_task")
        return active[1]

    def check_embedding(self, texts):
        """同一型号在两种条件下都能召回相同五片。取向量前必须核对真实检索文本。"""
        from knowledge.processor.query_process.agent.planning import search_text
        from knowledge.test.query.bge_bindings import _QUERY, hyde_text

        active = self._active
        if active is None or type(texts) is not list or len(texts) != 1 or type(texts[0]) is not str:
            raise ValueError("unbound_mode_query")
        allowed = {search_text(g) for g in active[1]}
        if _QUERY in allowed:
            allowed.add(hyde_text())
        if texts[0] not in allowed:
            raise ValueError("unexpected_mode_query")

    def stream(self, state, *, collect_origins=False):
        # 在路由之前检查原问，避免单品快查等无需规划的路径绕过目录。
        if self._questions is not None and state["original_query"] not in self._questions:
            raise ValueError("question_out_of_scope")
        if not self._busy.acquire(blocking=False):
            raise RuntimeError("busy")
        try:
            if self._targets is not None:
                self._active = state["task_id"], self._targets[state["original_query"]]
            yield from self.service.stream(state, collect_origins=collect_origins)
        finally:
            self._active = None
            self._busy.release()


def create_preview(patch, origin, index, model, *, planner=_DEFAULT_PLANNER):
    if type(origin) is not str or origin != ORIGIN:
        raise ValueError("invalid_live_origin")
    if planner is _DEFAULT_PLANNER:
        from knowledge.test.query.agent_samples import SamplePlanner
        planner = SamplePlanner()
    return _create_workbench(patch, origin, index, model, planner)


def create_qwen_preview(patch, origin, index, model, *, planner):
    """只供独立进程注入已通过准入验证的规划器。"""
    if type(origin) is not str or origin != QWEN_ORIGIN:
        raise ValueError("invalid_live_origin")
    return _create_workbench(patch, origin, index, model, planner)


def create_mode_preview(patch, origin, index, model, *, scoped_delivery=False):
    """仅用于进程内双频实验，固定规划器和九道原问，不新增页面或监听入口。"""
    if type(origin) is not str or origin != ORIGIN:
        raise ValueError("invalid_live_origin")
    return _create_modes(patch, origin, index, model, scoped_delivery)


def create_scoped_preview(patch, origin, index, model):
    """只向独立回环工作台开放双频合成实验。"""
    if type(origin) is not str or origin != SCOPED_ORIGIN:
        raise ValueError("invalid_live_origin")
    if getattr(index, "_scoped_delivery", None) is not True:
        raise ValueError("wrong_delivery_index")
    return _create_modes(patch, origin, index, model, True)


def _create_modes(patch, origin, index, model, scoped_delivery):
    from knowledge.test.query.agent_samples import SamplePlanner
    from knowledge.test.query.bge_modes import mode_cases

    targets = {intent.question: intent.goals for intent in mode_cases().values()}
    return _create_workbench(patch, origin, index, model, SamplePlanner(), targets=targets,
                             scoped_delivery=scoped_delivery)


def create_markdown_preview(patch, origin, index, model):
    """只在进程内核对手册交付，使用独立目录，禁止旧索引与工作台混用。"""
    return _markdown_host(patch, origin, index, model, ORIGIN)


def create_manual_reader(patch, origin, index, model):
    """独立回环页，沿用实际切片交付的授权和目标绑定。"""
    return _markdown_host(patch, origin, index, model, MANUAL_ORIGIN)


def _markdown_host(patch, origin, index, model, expected):
    from knowledge.test.query.agent_samples import SamplePlanner
    from knowledge.test.query.bge_markdown import questions

    if type(origin) is not str or origin != expected or getattr(index, "_markdown_delivery", None) is not True:
        raise ValueError("invalid_markdown_host")
    targets = {intent.question: intent.goals for intent in questions().values()}
    return _create_workbench(patch, origin, index, model, SamplePlanner(), targets=targets,
                             markdown_delivery=True)


def _create_workbench(patch, origin, index, model, planner, *, targets=None, scoped_delivery=False,
                      markdown_delivery=False):
    if not planner:
        raise ValueError("invalid_live_planner")
    from fastapi import FastAPI
    from fastapi.responses import HTMLResponse
    from starlette.middleware.trustedhost import TrustedHostMiddleware

    from knowledge.api.query_access import QueryOrigin, WorkbenchSessions, install_safe_errors
    from knowledge.api.query_router import _register_routes
    from knowledge.processor.query_process.agent.catalog import B1Catalog, CATALOG_FALLBACK
    from knowledge.processor.query_process.agent.routing import Intent, display_parts
    from knowledge.processor.query_process.agent.origins import delivery_origins
    from knowledge.processor.query_process.retrieval.registry import Registry
    from knowledge.services.agent_query_service import AgentQueryService
    from knowledge.test.query.bge_replay import replay_config
    from knowledge.test.query.bge_live_runtime import install_ranking
    from knowledge.test.query.workbench_catalog import LIVE_INTERFACES, LIVE_LAYOUTS, expected_page
    from knowledge.tools import embedding_utils, llm_utils, milvus_utils

    catalog = B1Catalog(interfaces=LIVE_INTERFACES, layouts=LIVE_LAYOUTS)
    items = set(catalog.interfaces).union(*catalog.layouts)
    actions = frozenset((1, item, "embedding") for item in items) | {(2, "D3", "hyde")}
    service = AgentQueryService(catalog=catalog, registry=Registry(replay_config()),
                                snapshot="bge-live", planner=planner, allowed_actions=actions,
                                filter_display_modes=scoped_delivery, read_mode_paragraphs=markdown_delivery)
    patch.setenv("QUERY_ORIGIN", origin)
    patch.setenv("QUERY_SIGNING_KEY", secrets.token_urlsafe(48))
    patch.setattr(milvus_utils, "get_milvus_client", lambda: index)
    patch.setattr(llm_utils, "get_llm_client", lambda **kw: index)

    # 仅收窄本次预览持有的目录。保留原问和显式缺项，不能把其他模式改成 75Hz。
    resolve = B1Catalog.resolve
    rates = (None, "75") if targets is None else ("60", "75")

    def allowed(instance, question):
        intent = resolve(instance, question)
        if instance is catalog and (parts := display_parts(question)):
            _, resolution, rate = parts
            if resolution not in (None, "1080") or rate not in rates:
                return Intent(question=question, missing=(CATALOG_FALLBACK,))
        return intent

    patch.setattr(B1Catalog, "resolve", allowed)

    root = Path(__file__).resolve().parents[3]
    if targets is not None:
        questions = frozenset(targets)
        if origin == GUIDE_ORIGIN and markdown_delivery:
            from knowledge.test.query.manual_guide import guide_page
            page = guide_page(root, simulated=True)
            cookie = "manual_guide_18774"
        elif origin == MANUAL_ORIGIN and markdown_delivery:
            from knowledge.test.query.markdown_page import expected_manual_page
            page = expected_manual_page(root)
            cookie = "manual_live_18773"
        elif origin == SCOPED_ORIGIN:
            from knowledge.test.query.scoped_page import expected_scoped_page
            page = expected_scoped_page(root)
            cookie = "scoped_live_18772"
        else:
            page = None
            cookie = "bge_mode_experiment"
    elif origin == QWEN_ORIGIN:
        from knowledge.test.query.bge_cases import cases
        from knowledge.test.query.qwen_page import expected_qwen_page
        questions = frozenset(intent.question for intent in cases().values())
        page = expected_qwen_page(root)
        cookie = "qwen_lite_18771"
    else:
        questions = None
        page = expected_page(root, live=True)
        cookie = "bge_live_18770"

    app = FastAPI(title="本机重排工作台", openapi_url=None)
    app.state.query_cookie = cookie
    app.state.workbench_sessions = WorkbenchSessions()
    app.state.citation_projector = delivery_origins
    app.add_middleware(QueryOrigin)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1"])
    install_safe_errors(app)
    runner = LiveRunner(service, questions=questions, targets=targets)

    def embed(texts):
        runner.check_embedding(texts)
        return index.embed(texts)

    patch.setattr(embedding_utils, "generate_hybrid_embeddings", embed if targets is not None else index.embed)
    install_ranking(patch, model, bound_goals=runner.bound_goals if targets is not None else None,
                    scoped_delivery=scoped_delivery, markdown_delivery=markdown_delivery)
    _register_routes(app, query_runner=runner, include_history=False)
    if page is None:
        return app

    def html(content):
        return HTMLResponse(content, headers={
            "Cache-Control": "no-store",
            "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; "
                                       "script-src 'unsafe-inline'; connect-src 'self'; "
                                       "base-uri 'none'; frame-ancestors 'none'; form-action 'none'",
        })

    @app.get("/front/chat.html")
    async def chat():
        return html(page)

    if origin in (MANUAL_ORIGIN, GUIDE_ORIGIN) and markdown_delivery:
        from knowledge.test.query.bge_markdown import questions as manual_questions
        from knowledge.test.query.manual_guide import guide_page
        from knowledge.test.query.qwen_questions import register_conditions

        # 未补齐的刷新率仅允许预检，不能放宽绑定实际检索目标的目录。
        register_conditions(app, B1Catalog(layouts=catalog.layouts), tuple(manual_questions().values()))
        guide = page if origin == GUIDE_ORIGIN else guide_page(root)

        @app.get("/front/guide.html")
        async def guided():
            return html(guide)

    if origin == QWEN_ORIGIN:
        from knowledge.test.query.qwen_page import expected_ask_page
        from knowledge.test.query.qwen_questions import register_confirmation

        register_confirmation(app, catalog)
        ask_page = expected_ask_page(root)

        @app.get("/front/ask.html")
        async def ask():
            return html(ask_page)

    return app


def offline_environment(root, temp, environ):
    """启动子进程前只保留系统路径，模型缓存和临时文件放入独立目录。"""
    keep = {"SYSTEMROOT", "PATH", "WINDIR", "COMSPEC", "SYSTEMDRIVE", "PATHEXT"}
    env = {k: v for k, v in environ.items() if k.upper() in keep}
    env.update(
        TEMP=str(temp), TMP=str(temp), HOME=str(temp), USERPROFILE=str(temp), HF_HOME=str(temp),
        HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1",
        PYTHON_DOTENV_DISABLED="1", LANGSMITH_TRACING="false", LANGCHAIN_TRACING_V2="false",
        LANGCHAIN_TRACING="false", TOKENIZERS_PARALLELISM="false", DO_NOT_TRACK="1",
        OMP_NUM_THREADS="3", MKL_NUM_THREADS="3", BGE_RERANKER_DEVICE="cpu",
        BGE_RERANKER_FP16="0", BGE_RERANKER_LARGE=str(root / "bge-reranker-large"),
    )
    return env


def run(root, temp, lifetime):
    """仅从命令行的独立进程调用。编码进程退出后才加载交叉编码器。"""
    if type(lifetime) is not int or not 1 <= lifetime <= 86400:
        raise ValueError("invalid_lifetime")
    from knowledge.test.query import bge_probe

    bge_probe.check_models(root)
    data = bge_probe.worker("encode-delivery", root, temp)
    sys.addaudithook(bge_probe._offline)
    from knowledge.test.query import agent_preview
    from knowledge.test.query.bge_live_index import LiveIndex
    from knowledge.test.query.bge_live_runtime import warmup
    from knowledge.tools.reranker_utils import get_reranker_model

    index = LiveIndex(data)
    del data
    model = get_reranker_model()
    if model is None:
        raise RuntimeError("missing_reranker")
    warmup(model)
    agent_preview.serve(lambda patch, origin: create_preview(patch, origin, index, model), PORT, lifetime)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="已核实的本机 BAAI 权重目录")
    parser.add_argument("--lifetime", type=int, default=3600)
    args = parser.parse_args(argv)
    if not sys.flags.isolated:
        parser.error("请以 -I 启动独立解释器")
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
    try:
        from knowledge.test.query.preview_launcher import LOCAL, single_start

        # 外层启动器可能提前停止等待。宿主必须独立保护预热、监听与退出全过程。
        with single_start(LOCAL / "bge-service.lock") as acquired:
            if not acquired:
                print("本机模型工作台已在加载或运行。", file=sys.stderr)
                return 1
            with TemporaryDirectory(prefix="live-bge-") as temp:
                env = offline_environment(args.root, temp, os.environ)
                os.environ.clear()
                os.environ.update(env)
                run(args.root, temp, args.lifetime)
    except Exception as exc:
        print("本机预览未完成，请核对权重、环境和端口。", type(exc).__name__, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
