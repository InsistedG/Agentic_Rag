"""仅供受信服务器显式装配的进程内设备会话工作台。"""
import asyncio
from contextlib import aclosing, asynccontextmanager
from math import isfinite
from time import time

from fastapi import FastAPI, HTTPException, Request, Response

from knowledge.api import query_access as access, query_router
from knowledge.processor.query_process.agent.origins import delivery_origins
from knowledge.processor.query_process.memory.contracts import Access
from knowledge.services.session_query_service import SessionQueryService
from knowledge.utils import sse_util, task_utils as tasks


def _failed():
    return dict(status="failed", error="query_failed", answer="", outcome="failed",
                done_list=[], running_list=[])


class _Round:
    """每次提交独立持有本轮交付条件。原文只交给现有终态处理。"""
    def __init__(self, delivery, owner, queue):
        self.queue = queue
        self.delivery = delivery
        self.owner = owner
        self.receipt = None

    def stream(self, state, *, collect_origins=False):
        task = state["task_id"]
        reply = self.delivery.service._respond(state, owner=self.owner, collect_origins=collect_origins)
        self.receipt = (task, reply.version, reply.clarify_until)
        if self.queue is not None and self.queue.owner is self.owner:
            self.queue.session_receipt = self.receipt
        result = reply.outcome
        output = {"answer": result.text, "outcome": result.code}
        if collect_origins is True and result.citation_origins:
            output["citation_origins"] = result.citation_origins
        yield {"answer_output": output}

    def checked(self, result):
        return result if self.delivery.current(self.owner, self.receipt) else _failed()


class _Delivery:
    def __init__(self, service):
        self.service = service
        self.memory = service._memory

    def bind(self, owner, queue):
        return _Round(self, owner, queue)

    async def stream(self, task, request, instance):
        async with aclosing(sse_util.sse_generator(task, request, instance)) as frames:
            async for frame in frames:
                if frame.startswith("event: final\n"):
                    receipt = getattr(instance, "session_receipt", None)
                    owner = request.app.state.query_owner
                    if not await asyncio.to_thread(self.current, owner, receipt, task):
                        frame = sse_util._sse_pack("final", _failed())
                    if sse_util.get_sse_queue(task) is not instance:
                        return
                yield frame

    def read(self, session):
        try:
            snapshot = self.memory.read(Access(session))
            now = self.memory.clock()
            if type(now) not in (int, float) or not isfinite(now):
                raise ValueError
            if snapshot.target and now >= snapshot.expires:
                fresh = self.memory.read(Access(session))
                if fresh.target or fresh.version <= snapshot.version:
                    raise ValueError
                snapshot = fresh
            return snapshot, now
        except HTTPException:
            raise
        except Exception:
            # 存储及其时钟异常不穿透 HTTP 或正在交付的事件流。
            raise HTTPException(503, "memory_unavailable") from None

    def current(self, owner, receipt, expected_task=None):
        if self.service._closed or type(receipt) is not tuple or len(receipt) != 3:
            return False
        task, version, until = receipt
        if (type(task) is not str or expected_task is not None and task != expected_task
                or until is not None and type(until) is not int):
            return False
        session = tasks.owned_query_session(task, owner)
        if session is None or type(version) is not int:
            return False
        try:
            with session.guard():
                snapshot, now = self.read(session)
                return snapshot.version == version and (until is None or now < until)
        except (HTTPException, PermissionError):
            return False

    def validate(self, session, request):
        snapshot, _ = self.read(session)
        if request.headers.getlist("X-Device-Version") != [str(snapshot.version)]:
            raise HTTPException(409, "device_conflict")


def create_session_workbench(*, query, show_origins=False, clock=time):
    if type(show_origins) is not bool:
        raise ValueError("invalid_session_workbench")
    service = SessionQueryService(query, clock=clock)
    delivery = _Delivery(service)

    @asynccontextmanager
    async def lifespan(instance):
        try:
            yield
        finally:
            service.close()

    app = FastAPI(title="设备会话核验", openapi_url=None, lifespan=lifespan)
    app.state.query_cookie = "kb_catalog_session"
    app.state.session_service = service
    # 仅目录会话启用。保留整个有效期内的防重放回执，在额满后的下次提交时退役。
    app.state.workbench_sessions = access.WorkbenchSessions(
        on_expire=lambda scope: delivery.memory.provider.purge(scope), max_turns=128)
    app.state.require_query_generation = True
    app.state.validate_focus = delivery.validate
    if show_origins:
        app.state.citation_projector = delivery_origins
    app.add_middleware(access.QueryOrigin)
    access.install_safe_errors(app)
    query_router._register_routes(app, include_history=False, session_delivery=delivery)

    @app.get("/history/{sid}/focus")
    def focus(sid: str, request: Request, response: Response):
        session = app.state.workbench_sessions.resolve(access.subject(request), sid)
        with session.guard():
            snapshot, now = delivery.read(session)
            response.headers["X-Device-Version"] = str(snapshot.version)
            target = snapshot.target
            if target:
                cap = delivery.memory.pending_ttl if target.is_pending else delivery.memory.ttl
                remaining = app.state.workbench_sessions.remaining(session)
                response.headers["X-Device-TTL-Ms"] = str(int(min(snapshot.expires - now, cap, remaining) * 1000))
            return {"generation": session.generation, "target": target.model_dump() if target else None}

    return app
