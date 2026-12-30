"""本机合成目录的并排比较。没有普通查询、设备记忆和流式订阅入口。"""
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, ConfigDict, StrictInt, model_validator
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import agent_preview
from .catalog_session_preview import _manual_service


PORT = 18778
ORIGIN = f"http://127.0.0.1:{PORT}"
Dock = Literal["D1", "D2", "D3", "D5"]


class Choice(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    left: Dock
    right: Dock
    hz: StrictInt

    @model_validator(mode="after")
    def distinct(self):
        if self.left == self.right or self.hz not in (60, 75):
            raise ValueError("invalid_choice")
        return self

    @property
    def mode(self):
        return f"1080p {self.hz}Hz"

    def question(self):
        return "对比：" + "；".join(
            f"H1 通过 {dock} 同时连接 S1 和 S2，{self.mode} 可行吗？"
            for dock in (self.left, self.right))


def _public(choice, result):
    from knowledge.processor.query_process.agent.grading import Grade, verdict
    from knowledge.processor.query_process.agent.routing import DISPLAY_ATTRIBUTES, Goal

    if result.status != "compared" or len(result.rows) != 2:
        raise ValueError("comparison_incomplete")
    rows = []
    for dock, side in zip((choice.left, choice.right), result.rows, strict=True):
        if side.mode != choice.mode or side.items != ("H1", dock, "S1", "S2"):
            raise ValueError("comparison_mismatch")
        outcome = side.outcome
        by_goal = {f"g{i}": item for i, item in enumerate(side.items, 1)}
        groups = {item: [] for item in (dock, "H1", "S1", "S2")}
        for clip in outcome.citations:
            item = by_goal[clip.goal]
            if f"{clip.text}〔{item} · 原片 {clip.chunk_id}〕" not in outcome.text:
                raise ValueError("unbound_quote")
            groups[item].append(dict(text=clip.text, chunk_id=clip.chunk_id, polarity=clip.polarity))
        # 只核对投影完整性。复用领域分级，避免在页面另定兼容性规则。
        grades = tuple(Grade(goal=Goal(key=key, item=item, attribute=attribute, condition=choice.mode),
                             citations=tuple(c for c in outcome.citations if c.goal == key))
                       for (key, item), attribute in zip(by_goal.items(), DISPLAY_ATTRIBUTES, strict=True))
        if (outcome.text.count(" · 原片 ") != len(outcome.citations)
                or len({c.ref for c in outcome.citations}) != len(outcome.citations)
                or verdict(grades) != outcome.code
                or type(outcome.attempts) is not int or not 4 <= outcome.attempts <= 6
                or type(outcome.rounds) is not int or outcome.rounds not in (0, 1)):
            raise ValueError("invalid_comparison")
        rows.append(dict(dock=dock, outcome=outcome.code, attempts=outcome.attempts,
                         rounds=outcome.rounds, evidence=groups))
    return dict(mode=choice.mode, rows=rows)


def create_preview(patch, origin):
    if type(origin) is not str or origin != ORIGIN:
        raise ValueError("invalid_paired_origin")

    from knowledge.api import query_access as access
    from knowledge.services.display_comparison_service import DisplayComparisonService
    from knowledge.utils import task_utils as tasks

    service = DisplayComparisonService(_manual_service(patch, origin))
    sessions = access.WorkbenchSessions()
    app = FastAPI(openapi_url=None)
    app.state.query_cookie = f"paired_preview_{PORT}"
    app.add_middleware(access.QueryOrigin)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1"])
    access.install_safe_errors(app)
    page = Path(__file__).with_name("paired_display_lab.html").read_text("utf8")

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

    @app.post("/query")
    def compare(choice: Choice, request: Request, response: Response):
        actor = access.subject(request, response)
        with sessions.one_shot(actor) as session:
            return run(choice, session)

    def run(choice, session):
        with session.guard():
            try:
                task = tasks.register_query(session, owner=service)
            except Exception:
                raise HTTPException(503, "comparison_unavailable") from None
        if task is None:
            raise HTTPException(409, "query_in_progress")
        try:
            tasks.update_task_status(task, tasks.TASK_STATUS_PROCESSING)
            state = dict(task_id=task, session_id=session.scope, is_stream=False, original_query=choice.question())
            result = service.compare(state)
            with session.guard():
                data = _public(choice, result)
                tasks.check_comparison(task, service)
                tasks.finish_query(task, "", "", "compared")
                return data
        except Exception:
            tasks.finish_query(task, "", "comparison_unavailable", "failed")
            raise HTTPException(503, "comparison_unavailable") from None
        finally:
            tasks.release_query(task)

    return app


if __name__ == "__main__":
    agent_preview.serve(create_preview, PORT, 28800)
