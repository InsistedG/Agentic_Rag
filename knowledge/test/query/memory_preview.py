"""独立合成多轮服务，沿用查询授权和清空补偿，不连接默认存储。"""
import argparse
import asyncio
from contextlib import aclosing, asynccontextmanager
from math import isfinite
from pathlib import Path
import sqlite3

from fastapi import HTTPException, Request, Response

from knowledge.processor.query_process.agent.origins import delivery_origins as _project_origins
from knowledge.processor.query_process.memory.contracts import Access, Source
from knowledge.processor.query_process.memory.manager import MemoryManager
from knowledge.processor.query_process.memory.provider import LocalProvider
from .agent_preview import _configure, serve, tool_run
from .decision_preview import Progress
from .decision_samples import DOCK_OPTIONS, DecisionLab
from .memory_samples import preview_chapters, respond


def page():
    return Path(__file__).with_name("memory_lab.html").read_text(encoding="utf-8")


class MemoryHost:
    def __init__(self, manager, *, read_mode_paragraphs=False):
        self.manager = manager
        self.read_mode_paragraphs = read_mode_paragraphs

    def stream(self, state):
        run, progress = tool_run(state), Progress(state)
        progress("确认会话范围")
        # 仅用于合成会话的消息键，不创建或冒充 Mongo 历史记录。
        task = state["task_id"]
        source = Source(user=f"{task}.user", assistant=f"{task}.assistant")
        reply = respond(self.manager, Access(run.authority.session), source, state["original_query"],
                        run, progress=progress, dock_options=DOCK_OPTIONS, followups=True, collect_origins=True,
                        read_mode_paragraphs=self.read_mode_paragraphs)
        run.check()
        if state["is_stream"]:
            from knowledge.utils.sse_util import get_sse_queue
            queue = get_sse_queue(task)
            if queue is not None:
                queue.memory_version = reply.version
                queue.clarify_until = reply.clarify_until
        if reply.inherited:
            progress("沿用已确认条件")
        progress({"written": "更新会话目标", "forgotten": "已撤回旧目标",
                  "unavailable": "记忆暂不可用", "pending": "旧记录待清理"}.get(reply.memory))
        progress(None)
        run.check()
        yield {"answer_output": {"answer": reply.outcome.text, "outcome": reply.outcome.code,
                                 "citation_origins": reply.outcome.citation_origins}}


def create_preview(patch, origin):
    return _create_preview(patch, origin, lambda: DecisionLab(preview_chapters), page)


def _create_preview(patch, origin, lab_factory, render_page, *, read_mode_paragraphs=False):
    from knowledge.api import query_access, query_router
    from knowledge.utils import sse_util, task_utils
    from knowledge.tools import chat_memory_utils

    manager = MemoryManager(LocalProvider())
    host = MemoryHost(manager, read_mode_paragraphs=read_mode_paragraphs)
    app = _configure(patch, origin, host, render_page, lab_factory=lab_factory)
    app.state.memory = manager
    app.state.citation_projector = _project_origins
    app.state.require_query_generation = True
    # 只在本宿主复核尚未发出的最终答案。执行期早于订阅期，期间可能已更换设备。
    def still_current(task, version, clarify_until):
        session = task_utils.query_session(task)
        if session is None:
            return False
        try:
            current = manager.read(Access(session))
            return current.version == version and (clarify_until is None or manager.clock() < clarify_until)
        except (HTTPException, PermissionError, sqlite3.Error, OSError, ValueError):
            return False

    async def guarded_stream(task, request, instance):
        async with aclosing(sse_util.sse_generator(task, request, instance)) as stream:
            async for frame in stream:
                if frame.startswith("event: final\n"):
                    version = getattr(instance, "memory_version", None)
                    until = getattr(instance, "clarify_until", None)
                    if version is not None and not await asyncio.to_thread(still_current, task, version, until):
                        frame = sse_util._sse_pack("final", {
                            "status": "failed", "error": "query_failed", "answer": "",
                            "outcome": "failed", "running_list": [], "done_list": [],
                        })
                    if sse_util.get_sse_queue(task) is not instance:
                        return
                yield frame

    patch.setattr(query_router, "sse_generator", guarded_stream)
    clear_fragments = chat_memory_utils.clear_fragments

    def clear_scope(key):
        clear_fragments(key)
        manager.provider.purge(key)

    patch.setattr(chat_memory_utils, "clear_fragments", clear_scope)

    def current_focus(session, response=None):
        try:
            access = Access(session)
            view = manager.read(access)
            if response is None or view.target is None:
                return view
            now = manager.clock()
            if type(now) not in (int, float) or not isfinite(now):
                raise ValueError("invalid_clock")
            if now >= view.expires:
                # 读取后恰好到期，仍在会话锁内只复读一次，由存储推进版本。
                fresh = manager.read(access)
                if fresh.target is not None or fresh.version <= view.version:
                    raise ValueError("stale_focus")
                return fresh
            cap = min(manager.ttl, manager.pending_ttl) if view.target.is_pending else manager.ttl
            response.headers["X-Device-TTL-Ms"] = str(int(min(view.expires - now, cap) * 1000))
            return view
        except (sqlite3.Error, OSError, ValueError, TypeError, OverflowError):
            raise HTTPException(503, "memory_unavailable") from None

    def validate_focus(session, request):
        # 旧调用者仍只核对代次。页面同时绑定本次展示的设备版本。
        values = request.headers.getlist("X-Device-Version")
        if values and values != [str(current_focus(session).version)]:
            raise HTTPException(409, "device_conflict")

    app.state.validate_focus = validate_focus

    @app.get("/history/{sid}/focus")
    def focus(sid: str, request: Request, response: Response):
        session = query_access.session_for(query_access.subject(request), sid)
        with session.guard():
            view = current_focus(session, response)
            response.headers["X-Device-Version"] = str(view.version)
            return {"generation": session.generation,
                    "target": view.target.model_dump() if view.target else None}

    original = app.router.lifespan_context

    @asynccontextmanager
    async def lifespan(instance):
        try:
            async with original(instance) as value:
                yield value
        finally:
            manager.provider.close()

    app.router.lifespan_context = lifespan
    return app


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="本地多轮记忆体验")
    parser.add_argument("--port", type=int, default=18765)
    parser.add_argument("--lifetime", type=int, default=3600)
    args = parser.parse_args()
    serve(create_preview, args.port, args.lifetime)
