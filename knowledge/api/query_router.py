"""知识库查询 API 路由

POST /query         — 提交查询（流式/非流式）
GET  /stream/{task_id}  — SSE 实时推送
GET  /history/{sid} — 查询会话历史
DELETE /history/{sid} — 清除会话历史
"""

import logging
from threading import Lock
from langsmith import tracing_context
from typing import Optional
from fastapi import HTTPException, FastAPI, BackgroundTasks, Depends, Request, Response, Query
from knowledge.api import query_access as access

from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, StrictBool, field_validator

from knowledge.utils.task_utils import (
    register_query, discard_pending_query, release_query, finish_query, update_task_status, TASK_STATUS_PROCESSING,
)
from knowledge.utils.sse_util import (
    create_sse_queue, claim_queue,
    push_sse_event,
    sse_generator,
    SSEEvent,
)
from knowledge.tools.mongo_history_utils import (
    get_recent_messages, dialog_rows,
    clear_history,
)
from knowledge.processor.query_process.main_graph import query_app

logger = logging.getLogger("query.api")


# ================================================================== #
#                    Pydantic 请求/响应模型                             #
# ================================================================== #

class QueryRequest(BaseModel):
    query: str = Field(..., description="查询内容")
    session_id: Optional[str] = Field(None, description="会话ID，留空自动生成")
    is_stream: bool = Field(False, description="是否流式返回")


class _WorkbenchRequest(QueryRequest):
    query: str = Field(min_length=1, max_length=2000)
    session_id: str | None = Field(default=None, pattern=r"^[0-9a-f]{48}$")
    is_stream: StrictBool = False

    @field_validator("query")
    @classmethod
    def non_blank(cls, value):
        if not value.strip():
            raise ValueError("empty_query")
        return value


class HistoryItem(BaseModel):
    role: str
    text: str
    rewritten_query: str = ""
    item_names: list = []


# ================================================================== #
#                    FastAPI 应用                                       #
# ================================================================== #

class _Dispatch:
    """提交与工作线程之间的一次交接。取消和线程启动只能有一方取得任务。"""

    def __init__(self):
        self.lock = Lock()
        self.closed = False
        self.task_id = self.queue = None

    def prepare(self, session, stream, task_scope):
        task_id = register_query(session, **task_scope)
        if task_id is None:
            raise HTTPException(409, "query_in_progress")
        queue = None
        try:
            update_task_status(task_id, TASK_STATUS_PROCESSING)
            if stream:
                queue = create_sse_queue(task_id, **task_scope)
            # 仅在内存交接时持锁。请求可能在登记期间就已取消，此时由登记线程清理。
            with self.lock:
                if not self.closed:
                    self.task_id, self.queue = task_id, queue
                    return task_id
        finally:
            if self.task_id is None:
                discard_pending_query(task_id, queue)

    def claim(self):
        with self.lock:
            if self.closed:
                return False
            self.closed = True
            return self.task_id is not None

    def run(self, *args, **kwargs):
        if self.claim():
            return _run_query_graph(self.task_id, *args, **kwargs)


async def _dispatch_lifetime():
    # 请求级依赖在响应与后台任务退出后清理，发送失败、取消也会经过此处。
    dispatch = _Dispatch()
    try:
        yield dispatch
    finally:
        if dispatch.claim():
            discard_pending_query(dispatch.task_id, dispatch.queue)


def create_query_app(*, query_runner=None) -> FastAPI:
    app = FastAPI(title="Query Service", description="知识库查询服务")

    app.add_middleware(
        access.QueryOrigin,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    access.install_safe_errors(app)
    _register_routes(app, query_runner=query_runner)
    return app


def _register_routes(app: FastAPI, *, query_runner=None, include_history=True, session_delivery=None):
    if session_delivery is not None and (query_runner is not None or include_history):
        raise ValueError("invalid_session_delivery")
    # 归属绑定应用实例，不能共享给同一运行器的另一个应用。旧入口继续使用单参数队列接口。
    default = query_runner is None and session_delivery is None
    app.state.query_owner = None if default else object()
    task_scope = {} if default else {"owner": app.state.query_owner}
    request_model = QueryRequest if include_history else _WorkbenchRequest
    workbench = None if include_history else app.state.workbench_sessions

    @app.post("/query")
    def query(request: request_model, http: Request, response: Response, background_tasks: BackgroundTasks,
              dispatch: _Dispatch = Depends(_dispatch_lifetime, scope="request")):
        """提交查询请求。流式模式走后台+SSE，非流式同步返回。"""
        user_query = request.query
        actor = access.subject(http, response if request.session_id is None else None)
        resolve = access.session_for if workbench is None else workbench.resolve
        session = resolve(actor, request.session_id)
        session_id = session.sid
        is_stream = request.is_stream

        with session.guard():
            # 多轮宿主要求绑定页面看到的代次，校验与登记共用同一个已授权会话。
            if request.session_id is not None and getattr(app.state, "require_query_generation", False):
                generation = str(session.generation)
                if http.headers.getlist("if-match") not in ([generation], [f'"{generation}"']):
                    raise HTTPException(409, "generation_conflict")
                validate_focus = getattr(app.state, "validate_focus", None)
                if validate_focus:
                    validate_focus(session, http)
            task_id = dispatch.prepare(session, is_stream, task_scope)
            if workbench is not None and task_id is not None:
                workbench.renew(session)
        if task_id is None:
            return  # 请求在登记期间取消。

        projector = getattr(app.state, "citation_projector", None)
        # 工作台只接受单条精确偏好。多轮宿主继续由原回调控制交付。
        if workbench is not None and http.headers.getlist("prefer") != ['include="citation-origins"']:
            projector = None
        collect_origins = workbench is not None and projector is not None
        runner = (query_runner if session_delivery is None
                  else session_delivery.bind(app.state.query_owner, dispatch.queue))
        if is_stream:
            background_tasks.add_task(
                dispatch.run, user_query, is_stream, session,
                citation_projector=projector, query_runner=runner, collect_origins=collect_origins,
            )
            return {"message": "Query submitted", "session_id": session_id, "task_id": task_id,
                    "generation": session.generation}
        result = dispatch.run(user_query, False, session,
                              citation_projector=projector, query_runner=runner, collect_origins=collect_origins)
        if result is None:
            return
        with session.guard():
            if session_delivery is not None:
                result = runner.checked(result)
            return {"message": "处理失败" if result["error"] else "处理完成",
                    "session_id": session_id, "generation": session.generation, **result}

    @app.get("/stream/{task_id}")
    def stream(task_id: str, request: Request):
        """仅订阅本轮任务，持有会话号无法订阅。"""
        session = access.authorize_task(request, task_id)
        with session.guard():
            instance = claim_queue(task_id, **task_scope)
        generator = sse_generator if session_delivery is None else session_delivery.stream
        return StreamingResponse(
            generator(task_id, request, instance),
            media_type="text/event-stream",
        )

    if not include_history:
        return

    @app.get("/history/{session_id}")
    def history(session_id: str, request: Request, limit: str = Query("50", pattern=r"^(?:[1-9][0-9]?|100)$")):
        """查询当前会话历史记录。"""
        session = access.session_for(access.subject(request), session_id)
        with session.guard():
            try:
                records = get_recent_messages(session.scope, limit=int(limit))
            except Exception:
                raise HTTPException(503, "history_unavailable") from None
        items = [
            {
                "role": r.get("role", ""),
                "text": r.get("text", ""),
                "ts": r.get("timestamp", ""),
            }
            for r in dialog_rows(records)
        ]
        return {"session_id": session_id, "items": items, "generation": session.generation}

    @app.delete("/history/{session_id}")
    def clear_chat_history(session_id: str, request: Request):
        """清除会话历史记录。"""
        session = access.session_for(access.subject(request), session_id)
        validate_focus = getattr(app.state, "validate_focus", None)
        if validate_focus and "X-Device-Version" in request.headers:
            with session.guard():
                matches = request.headers.getlist("If-Match")
                if len(matches) != 1:
                    raise HTTPException(409, "generation_conflict")
                # 仅首次撤销核对旧目标。跨代重试交由原幂等收据处理，不能读取或清理新目标。
                if matches[0].strip('"') == str(session.generation):
                    validate_focus(session, request)
                return access.clear_session(session, request, clear_history, get_recent_messages)
        return access.clear_session(session, request, clear_history, get_recent_messages)


# ================================================================== #
#                    节点日志提取                                       #
# ================================================================== #

def _build_node_log(node_name: str, result: dict) -> str:
    fields = {
        "item_name_confirm": ("已确认商品", "item_names"),
        "search_embedding": ("向量检索", "embedding_chunks"),
        "search_embedding_hyde": ("HyDE 检索", "hyde_embedding_chunks"),
        "query_kg": ("图谱检索", "kg_chunks"),
        "web_search_mcp": ("网页搜索", "web_search_docs"),
        "rrf": ("RRF 融合", "rrf_chunks"),
        "rerank": ("重排序", "reranked_docs"),
        "answer_output": ("答案字数", "answer"),
    }
    if node_name not in fields:
        return ""
    label, key = fields[node_name]
    return f"{label} {len(result.get(key) or [])}"


def _run_query_graph(task_id: str, user_query: str, is_stream: bool, session: access.Session,
                     *, citation_projector=None, query_runner=None, collect_origins=False):
    """以 answer_output 的增量判定结果，后继节点不能重置已取得的答案。"""
    state = {"original_query": user_query, "session_id": session.scope,
             "task_id": task_id, "is_stream": is_stream}
    answer, error, outcome = "", "query_failed", "failed"
    try:
        output = {}
        runner = query_app if query_runner is None else query_runner
        with tracing_context(enabled=False):
            events = runner.stream(state, collect_origins=True) if collect_origins else runner.stream(state)
            for event in events:
                for name, result in event.items():
                    if not isinstance(result, dict):
                        continue
                    if name == "answer_output" and result.get("answer"):
                        output = result
                    if is_stream:
                        msg = _build_node_log(name, result)
                        if msg:
                            push_sse_event(task_id, "node_log", {"msg": msg})
        with session.guard():
            if output.get("outcome") != "failed" and (output.get("answer") or "").strip():
                answer = output["answer"]
                error = ""
                outcome = output.get("outcome", "answer")
    except Exception:
        logger.warning("查询未完成")
    try:
        terminal = finish_query(task_id, answer, error, outcome)
        # 只有宿主能配置投影。额外信息仅附在交付副本，进度和任务存储不带来源。
        if not error and citation_projector is not None:
            try:
                from knowledge.processor.query_process.agent.origins import checked_delivery_origins
                labels = checked_delivery_origins(citation_projector, output.get("citation_origins"),
                                                  answer, tuple(terminal["done_list"]))
                if labels:
                    terminal = {**terminal, "citation_origins": labels}
            except Exception:
                logger.warning("来源标注不可用，保留已核验答案")
        if is_stream:
            push_sse_event(task_id, SSEEvent.FINAL, terminal)
        return terminal
    finally:
        release_query(task_id)


# ================================================================== #
#                    启动入口                                           #
# ================================================================== #

app = create_query_app()

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8001)
