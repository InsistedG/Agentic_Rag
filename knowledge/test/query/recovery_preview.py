"""本机隔离的核验交付实验。只接受样例代号，进程退出即撤销身份。"""
import argparse
from contextlib import asynccontextmanager, contextmanager
from dataclasses import asdict
import json
from pathlib import Path
import re
import secrets
from tempfile import TemporaryDirectory
from threading import Lock
from typing import Literal

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import HTMLResponse
from pydantic import BaseModel
from starlette.middleware.trustedhost import TrustedHostMiddleware

from knowledge.api import query_access
from knowledge.processor.query_process.agent.service import DecisionService
from knowledge.processor.query_process.agent.tools import ToolRun
from knowledge.processor.query_process.config import get_config
from knowledge.processor.query_process.memory.contracts import Access, Target
from knowledge.processor.query_process.memory.manager import MemoryManager
from knowledge.processor.query_process.memory.provider import LocalProvider
from knowledge.processor.query_process.recovery.manager import RecoveryManager
from knowledge.processor.query_process.recovery.store import Conflict, Missing, TaskStore
from knowledge.processor.query_process.retrieval.registry import Registry
from .agent_preview import serve
from .agent_samples import SamplePlanner
from .decision_samples import DecisionLab, MODE, chain, resolve_decision
from .phase2_fixtures import install_stores


class Start(BaseModel, extra="forbid", strict=True):
    sample: Literal["d1", "d2", "a1", "fault"]
    pause: bool


class Action(BaseModel, extra="forbid"):
    """恢复与取消不允许客户端提交版本、身份、检查点或任务状态。"""


def _sample(name):
    if name in ("d1", "d2"):
        dock = name.upper()
        return (Target(kind="setup", host="H1", item=dock, left="S1", right="S2", mode=MODE),
                chain(dock))
    item = "A1" if name == "a1" else "T1"
    return Target(kind="single", item=item), resolve_decision(f"{item} 有哪些接口？")


def _evaluate(intent):
    run = ToolRun(Registry(get_config()), isolated=True, snapshot="demo-v1")
    return DecisionService(run, SamplePlanner()).respond(intent)


@contextmanager
def _guard():
    try:
        yield
    except HTTPException as exc:
        if exc.status_code == 404:
            raise HTTPException(404, "not_found") from None
        raise HTTPException(503, "run_unavailable") from None
    except Missing:
        raise HTTPException(404, "not_found") from None
    except Conflict:
        raise HTTPException(409, "run_conflict") from None
    except Exception:
        raise HTTPException(503, "run_unavailable") from None


def create_preview(patch, origin):
    match = re.fullmatch(r"http://127\.0\.0\.1:([1-9][0-9]{3,4})", origin)
    if not match or not 1024 <= int(match[1]) <= 65535:
        raise ValueError("invalid_preview_origin")
    patch.setenv("QUERY_ORIGIN", origin)
    patch.setenv("QUERY_SIGNING_KEY", secrets.token_urlsafe(48))
    patch.setattr(query_access, "COOKIE", "recovery_preview_" + match[1])
    lab = DecisionLab()
    lab.install(patch)
    install_stores(patch, lab)
    owners, lock = {}, Lock()

    @asynccontextmanager
    async def lifespan(app):
        with TemporaryDirectory(prefix="rag-recovery-") as root:
            store = TaskStore(Path(root) / "runs.db")
            memory = MemoryManager(LocalProvider())
            app.state.manager = RecoveryManager(store, memory)
            try:
                yield
            finally:
                owners.clear()
                memory.provider.close()

    app = FastAPI(lifespan=lifespan, openapi_url=None, redirect_slashes=False)
    app.state.lab = lab
    app.add_middleware(query_access.QueryOrigin)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1"])
    query_access.install_safe_errors(app)

    @app.get("/front/chat.html")
    def page():
        return HTMLResponse(Path(__file__).with_name("recovery_lab.html").read_text(encoding="utf-8"),
                            headers={"Cache-Control": "no-store",
                                     "Content-Security-Policy": "default-src 'none'; "
                                     "style-src 'unsafe-inline'; script-src 'unsafe-inline'; "
                                     "connect-src 'self'; base-uri 'none'; "
                                     "frame-ancestors 'none'; form-action 'none'"})

    @app.post("/query/runs")
    def start(body: Start, request: Request, response: Response):
        with _guard():
            actor = query_access.subject(request, response)
            session = query_access.session_for(actor, None)
            target, intent = _sample(body.sample)
            snapshot = app.state.manager.start(Access(session), target, lambda: _evaluate(intent),
                                               pause=body.pause)
            with session.guard(), lock:
                owners[snapshot.run_id] = session.sid
                return snapshot

    def existing(request, run_id, method):
        actor = query_access.subject(request)
        with lock:
            sid = owners.get(run_id)
        if not sid:
            raise HTTPException(404, "not_found")
        session = query_access.session_for(actor, sid)
        with _guard():
            result = method(Access(session), run_id)
            with session.guard():
                return result

    @app.get("/query/runs/{run_id}/events")
    def events(run_id: str, request: Request):
        snapshot = existing(request, run_id, app.state.manager.snapshot)
        data = json.dumps(asdict(snapshot), ensure_ascii=False)
        return Response(f"event: snapshot\ndata: {data}\n\n", media_type="text/event-stream")

    @app.post("/query/runs/{run_id}/resume")
    def resume(run_id: str, request: Request, body: Action):
        return existing(request, run_id, app.state.manager.resume)

    @app.post("/query/runs/{run_id}/cancel")
    def cancel(run_id: str, request: Request, body: Action):
        return existing(request, run_id, app.state.manager.cancel)

    return app


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="本机核验任务恢复演示")
    parser.add_argument("--port", type=int, default=18766)
    parser.add_argument("--lifetime", type=int, default=3600)
    args = parser.parse_args()
    serve(create_preview, args.port, args.lifetime)
