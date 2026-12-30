"""与 HTTP 解耦的候选服务。进度事件不含正文，调用方获得终态后才可发布。"""
from dataclasses import dataclass
from weakref import ref

from .answer import review, writer_capacity
from .routing import consistent_request
from .context import Budget, ContextManager
from .controller import Controller
from .grading import verdict
from .graph import AgentGraph, ScopedModel
from .model import StructuredModel
from .origins import CitationOrigin, project_origins
from .telemetry import measure, trace


@dataclass(frozen=True)
class Outcome:
    code: str
    text: str
    reason: str
    eligible: bool = False
    attempts: int = 0
    rounds: int = 0
    citations: tuple = ()
    corrections: int = 0
    citation_origins: tuple[CitationOrigin, ...] = ()


class DecisionService:
    def __init__(self, run, planner, *, judge=None, writer=None, verifier=None,
                 progress=None, rounds=2, budget=None, allowance=8192, telemetry=None,
                 collect_origins=False, filter_display_modes=False, read_mode_paragraphs=False,
                 reuse_single_step=False):
        if type(reuse_single_step) is not bool:
            raise ValueError("invalid_single_step")
        self.run = run
        self._verified = None
        self.collect_origins = collect_origins is True
        self.telemetry = telemetry
        self.budget = budget or Budget()
        run.bind_model_budget(self.budget)
        self.allowance = allowance
        self.progress = progress or (lambda label: None)

        def model(client):
            return StructuredModel(client, check=run.check, budget=self.budget) if client else None

        def scoped(client):
            return ScopedModel(run, model(client)) if client else None

        graph = AgentGraph(run, model(planner), filter_display_modes=filter_display_modes)
        self.controller = Controller(graph, rounds=rounds, judge=scoped(judge), progress=self.progress,
                                     read_mode_paragraphs=read_mode_paragraphs, reuse_single_step=reuse_single_step)
        self.writer, self.verifier = scoped(writer), scoped(verifier)

    def verified_for(self, intent, outcome):
        """核对本实例本次核验的原始对象，不让凭据延长正文的生命周期。"""
        return (self._verified is not None and intent is not None and outcome is not None
                and self._verified[0]() is intent and self._verified[1]() is outcome)

    def respond(self, intent):
        with trace(self.telemetry) as summary:
            result = self._respond(intent)
            summary.update(outcome=result.code, attempts=result.attempts, rounds=result.rounds)
            return result

    def _respond(self, intent):
        self.run.check()
        if not consistent_request(intent):
            return Outcome("failed", "查询条件未能核对，请确认设备和目标后重试。", "invalid_intent")
        out = self.controller.invoke(intent)
        self.run.check()
        if out.stop == "direct":
            return Outcome("direct", "你好，可以问我设备接口和双屏接法。", out.stop)
        if out.stop == "clarify":
            missing = "、".join(out.state["decision"]["missing"])
            return Outcome("clarify", f"请补充或确认{missing}。", out.stop)
        meta = dict(attempts=len(out.attempts), rounds=out.rounds, reason=out.stop)
        statuses = tuple(a.status for a in out.attempts)
        if not out.grades or verdict(out.grades, statuses) == "failed":
            return Outcome("failed", "本次查询未完成，请稍后重试。", **meta)

        self.progress("整理可见证据")
        window = ContextManager(self.run.request.run_ref, deadline=self.run.request.deadline,
                                clock=self.run.authority.clock)
        # 程序渲染不调用写作模型。语义核验仍须单独预留调用额度。
        capacity = (self.budget.window if self.writer is None
                    else writer_capacity(out.grades, self.budget, self.writer.model.reply))
        allowance = min(self.allowance, capacity)
        with measure("stage", stage="context"):
            manifest = window.prepare(out.grades, allowance=allowance)
        self.run.check()
        self.progress("核验陈述和来源")
        with measure("stage", stage="review"):
            answer = review(out.grades, manifest, statuses, writer=self.writer, verifier=self.verifier)
        self.run.check()
        code, citations = "unknown", ()
        if answer.draft:
            code = answer.draft.conclusion
            refs = {ref for claim in answer.draft.claims for ref in claim.refs}
            citations = tuple(c for c in manifest.clips if c.ref in refs)
            self.progress("答案已核验")
        else:
            self.progress("保守退出")
        origins = ()
        if self.collect_origins and citations:
            origins = project_origins(self.run.request, intent, out, citations, versions=self.run.manual_versions,
                                      read_mode_paragraphs=self.controller.read_mode_paragraphs)
        self.run.check()
        # 当轮有独立证据时仍可展示。设备写入和比较还要求全部工具正常返回。
        complete = bool(answer.draft and statuses) and all(s in ("ok", "empty") for s in statuses)
        eligible = complete and code in ("facts", "yes", "no") and not any(g.unavailable for g in out.grades)
        result = Outcome(code, answer.answer, eligible=eligible, citations=citations,
                         corrections=answer.corrections, citation_origins=origins, **meta)
        if complete:
            self._verified = ref(intent), ref(result)
        return result
