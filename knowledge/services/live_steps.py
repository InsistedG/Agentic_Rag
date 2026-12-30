"""真实 Agent 的可接续阶段。只从认证任务数据重建，不接受客户端计划或原片。"""
from time import monotonic

from knowledge.processor.query_process.agent.context import Budget
from knowledge.processor.query_process.agent.controller import Controller, LoopResult
from knowledge.processor.query_process.agent.graph import _load
from knowledge.processor.query_process.agent.grading import Grade
from knowledge.processor.query_process.agent.model import StructuredModel
from knowledge.processor.query_process.agent.planning import Plan, validate_plan
from knowledge.processor.query_process.agent.routing import Intent
from knowledge.processor.query_process.retrieval.contracts import Attempt, EvidencePool

from .live_agent import LiveGraph, LiveRun, prepare, publish
from .live_evidence import LiveEvidence
from .live_manual_service import check_selection


class _Planned(LiveGraph):
    def _route(self, state):
        return {"decision": self.saved["decision"]}

    def _plan(self, state):
        intent = _load(Intent, state["intent"])
        plan = validate_plan(_load(Plan, self.saved["plan"]), intent, self.run.remaining)
        self._check_actions(plan, intent, 1)
        return {"plan": plan.model_dump(mode="json")}


# 分阶段重建相同预算和检索身份，不拷贝客户端、锁、凭据或单调时钟的绝对值。
_COUNTERS = ("calls", "used", "tool_calls", "tool_used", "_reported", "_prompt_tokens", "_completion_tokens")


def _restore(service, cancelled, body):
    budget = Budget(limit=12)
    run = LiveRun(service, cancelled)
    run.bind_model_budget(budget)
    if "ledger" in body:
        ledger = body["ledger"]
        for field in _COUNTERS:
            value = ledger[field]
            if type(value) is not int or value < 0:
                raise ValueError("invalid_counter")
            setattr(budget, field, value)
        run._used = {tuple(x) for x in ledger["actions"]}
        if (budget.total_calls > budget.limit or budget.total_used > budget.total or run.remaining < 0
                or not 0 < ledger["seconds"] <= 25):
            raise ValueError("invalid_budget")
        run.authority.snapshot = ledger["snapshot"]
        run.request = run.request.model_copy(update=dict(snapshot=ledger["snapshot"], run_ref=ledger["ref"],
                                                         deadline=monotonic() + ledger["seconds"]))
    run.check()
    return run, budget


def _save(run, budget):
    run.check()
    return dict(snapshot=run.request.snapshot, ref=run.request.run_ref, actions=sorted(run._used),
                seconds=run.request.deadline - monotonic(), **{k: getattr(budget, k) for k in _COUNTERS})


class LiveSteps:
    def __init__(self, service, cancelled=None, progress=lambda _: None):
        self.service, self.cancelled, self.progress = service, cancelled, progress

    def __call__(self, name, body):
        service = self.service
        items, question = body["items"], body["question"]
        check_selection(service.catalog, items, question, agent=True)
        if "result" in body:
            return body
        run, budget = _restore(service, self.cancelled, body)
        model = StructuredModel(service.client, budget=budget, reply=1024, check=run.check)
        cls = _Planned if name == "retrieve" else LiveGraph
        graph = cls(run, model, question, body.get("preferences"), self.progress)
        if name == "plan":
            intent = prepare(service, items, question, self.progress)
            if isinstance(intent, dict):
                return dict(body, result=intent)
            state = dict(intent=intent.model_dump(mode="json"))
            state.update(graph._route(state))
            state.update(graph._plan(state))
            if state.get("stop"):
                raise ValueError("plan_rejected")
            body["state"] = state
        else:
            state = body["state"]
            intent = _load(Intent, state["intent"])
            if list(intent.items) != items:
                raise ValueError("selection_changed")
            if name == "retrieve":
                graph.saved = state
                body["state"] = graph.invoke(intent)
            elif name == "grade":
                grader = LiveEvidence(graph, service.confirm)
                controller = Controller(graph, progress=self.progress, grader=grader)
                out = controller._from_initial(intent, state)
                body["loop"] = dict(grades=[g.model_dump(mode="json") for g in out.grades],
                                    attempts=[a.model_dump(mode="json") for a in out.attempts],
                                    stop=out.stop, rounds=out.rounds, checked=grader.checked)
            elif name == "verify":
                loop = body["loop"]
                grades = tuple(_load(Grade, g) for g in loop["grades"])
                attempts = tuple(_load(Attempt, a) for a in loop["attempts"])
                out = LoopResult(state, grades, attempts, loop["stop"], loop["rounds"])
                pool = _load(EvidencePool, state["pool"])
                grader = LiveEvidence(graph, service.confirm)
                grader.checked = loop["checked"]
                for grade in grades:
                    for clip in grade.citations:
                        doc = pool.evidence[clip.key]
                        if doc.item_name != grade.goal.item or doc.chunk_id != clip.chunk_id:
                            raise ValueError("owner_mismatch")
                        grader.docs[doc.item_name, doc.chunk_id] = doc
                if grader.docs and run.call(service.confirm, list(grader.docs)) != set(grader.docs):
                    raise ValueError("owner_changed")
                body["result"] = publish(out, grader, run, budget)
            else:
                raise ValueError("unknown_stage")
        body["ledger"] = _save(run, budget)
        return body
