"""按次装配的 LangGraph。并行节点不共享可变领域状态。"""
import json
from threading import Lock
from typing import Annotated, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import Send
from langsmith import tracing_context

from ..base import BaseNode
from ..nodes.rerank import RerankNode
from ..retrieval.contracts import ToolResult
from ..retrieval.evidence import build_pool_with_owners, excluded_title, fuse, materialize
from .grading import applicable_manual, other_display_mode
from .model import StructuredModel
from .planning import Plan, Step, make_plan, merge_rows, search_text, validate_plan, wave
from .routing import Goal, Intent, route
from .telemetry import measure


class Entry(TypedDict):
    intent: dict


class Increment(Entry):
    plan: dict


class AgentState(Entry, total=False):
    decision: dict
    plan: dict
    ready: list[str]
    blocked: list[str]
    rows: Annotated[dict, merge_rows]
    pool: dict
    rankings: dict
    usage: dict
    stop: str


def _load(schema, raw):
    return schema.model_validate_json(json.dumps(raw, allow_nan=False))


class Stage(BaseNode):
    """基类负责安全日志，进度由宿主按波次投影，工作分支不持有 HTTP 身份。"""
    def __init__(self, graph, name, fn):
        super().__init__(graph.run.authority.registry.config)
        self.name, self.fn = name, fn
        self.run = graph.run

    def process(self, state):
        with measure("stage", stage=self.name):
            self.run.check()
            patch = self.fn(state)
            self.run.check()
            return patch


class ScopedModel:
    def __init__(self, run, model):
        self.run, self.model = run, model

    def ask(self, task, data, schema):
        if isinstance(self.model, StructuredModel):
            return self.run.call(self.model.ask, task, data, schema, self.run)
        return self.run.call(self.model.ask, task, data, schema)


class AgentGraph:
    def __init__(self, run, model=None, *, width=4, filter_display_modes=False):
        if type(filter_display_modes) is not bool:
            raise ValueError("invalid_display_filter")
        self._filter_display_modes = filter_display_modes
        if type(width) is not int or not 1 <= width <= 4:
            raise ValueError("invalid_width")
        self._started = False
        self._lock = Lock()
        self.run = run
        self.model = ScopedModel(run, model) if model is not None else None
        self.width = width
        graph = StateGraph(AgentState, input_schema=Entry)
        for name, fn in (("route", self._route), ("plan_tasks", self._plan),
                         ("schedule", self._schedule), ("retrieve", self._retrieve),
                         ("collect", self._collect)):
            graph.add_node(name, Stage(self, name, fn))
        graph.add_edge(START, "route")
        graph.add_edge("route", "plan_tasks")
        graph.add_conditional_edges("plan_tasks", lambda s: END if s.get("stop") else "schedule",
                                    ["schedule", END])
        graph.add_conditional_edges("schedule", self._dispatch, ["retrieve", "collect"])
        graph.add_edge("retrieve", "schedule")
        graph.add_edge("collect", END)
        self.app = graph.compile()

    def _route(self, state):
        decision = route(_load(Intent, state["intent"]), self.model)
        return {"decision": decision.model_dump(mode="json")}

    def _check_actions(self, plan, intent, turn):
        # 全图通过才能调度。仅检查就绪任务会在发现越权后继之前执行合法前置。
        goals = {g.key: g for g in intent.goals}
        for step in plan.steps:
            self.run.check_action(step, goals[step.goal], turn)

    def _plan(self, state):
        intent = _load(Intent, state["intent"])
        path = state["decision"]["path"]
        if path not in ("fast", "agentic"):
            return {"stop": path}
        try:
            plan = make_plan(intent, path, self.model, self.run.remaining)
            self._check_actions(plan, intent, 1)
        except ValueError:
            return {"stop": "plan_rejected"}
        return {"plan": plan.model_dump(mode="json")}

    def _schedule(self, state):
        statuses = {key: row["attempt"]["status"] for key, row in state["rows"].items()}
        ready, blocked = wave(_load(Plan, state["plan"]), statuses, self.width)
        return {"ready": list(ready), "blocked": list(blocked)}

    @staticmethod
    def _dispatch(state):
        if not state["ready"]:
            return "collect"
        steps = {s["key"]: s for s in state["plan"]["steps"]}
        goals = {g["key"]: g for g in state["intent"]["goals"]}
        return [Send("retrieve", {"step": steps[key], "goal": goals[steps[key]["goal"]]})
                for key in state["ready"]]

    def _retrieve(self, data, *, turn=1):
        step = _load(Step, data["step"])
        with measure("task", round=turn):
            result = self.run.perform(step, _load(Goal, data["goal"]), turn)
        # 适配器已经核对完整响应的回执。假设文档和未绑定的图关系不进后续状态。
        row = result.model_copy(update={"extras": {}}).model_dump(mode="json")
        return {"rows": {step.key: row}}

    def increment(self, intent, delta, turn):
        """重用已验证的调度和派发节点，图入口不允许注入过往完成状态。"""
        from functools import partial
        if type(turn) is not int or turn not in (2, 3):
            raise ValueError("invalid_turn")
        self.run.check()
        delta = validate_plan(delta, intent, self.run.remaining)
        self._check_actions(delta, intent, turn)
        flow = StateGraph(AgentState, input_schema=Increment)
        flow.add_node("schedule", Stage(self, "schedule", self._schedule))
        flow.add_node("retrieve", Stage(self, "retrieve", partial(self._retrieve, turn=turn)))
        flow.add_edge(START, "schedule")
        flow.add_conditional_edges("schedule", lambda s: self._dispatch(s) if s["ready"] else END,
                                   ["retrieve", END])
        flow.add_edge("retrieve", "schedule")
        with tracing_context(enabled=False):
            result = flow.compile().invoke(
                {"intent": intent.model_dump(mode="json"), "plan": delta.model_dump(mode="json")},
                config={"max_concurrency": self.width, "recursion_limit": 32})
        self.run.check()
        return result

    def _collect(self, state):
        intent = _load(Intent, state["intent"])
        steps = {s.key: s for s in _load(Plan, state["plan"]).steps}
        goals = {g.key: g for g in intent.goals}
        rows = [_load(ToolResult, row) for row in state["rows"].values()]
        return self.rank(rows, steps, goals)

    def rank(self, rows, steps, goals, previous=None):
        pool, owned = build_pool_with_owners(self.run.request, rows)
        config = self.run.authority.registry.config
        ranker = RerankNode(config)
        rankings = {}

        def eligible(hit):
            doc = pool.evidence.get(hit.key)
            if doc is None:  # 异文或归属冲突已隔离，原池仍用于评分。
                return False
            if not self.run.request.snapshot:  # 无快照的影子排序不能作为决策依据。
                return doc.source != "local" or not excluded_title(doc.title)
            goal = goals[steps[hit.task].goal]
            if not applicable_manual(doc, goal, self.run.request, self.run.manual_versions.get(goal.item, "")):
                return False
            return not self._filter_display_modes or not other_display_mode(goal, doc.content)

        # 同一原片可能被多个任务命中。逐次核对目标，保留原池和渠道原始位次。
        hits = owned if self.run.request.snapshot else pool.hits
        candidates = pool.model_copy(update={"hits": tuple(hit for hit in hits if eligible(hit))})
        for task, table in fuse(candidates, config).items():
            if previous and previous.get(task, {}).get("fused") == table:
                rankings[task] = previous[task]
                continue
            docs = materialize(pool, table)
            for doc, hit in zip(docs, table, strict=True):
                doc["_key"] = hit["key"]
            question = search_text(goals[steps[task].goal])
            self.run.check()
            retained, reason = self.run.call(ranker.rank_task, question, docs)
            rankings[task] = {"fused": table, "selected": [d["_key"] for d in retained],
                              "reason": reason}
        return {"pool": pool.model_dump(mode="json"), "rankings": rankings,
                "usage": {"attempts": sum(r.attempt.started for r in rows),
                          "tokens": None, "cost": None}}

    def invoke(self, intent):
        with self._lock:
            if self._started:
                raise ValueError("already_started")
            self._started = True
        self.run.check()
        with tracing_context(enabled=False):
            return self.app.invoke({"intent": intent.model_dump(mode="json")},
                                   config={"max_concurrency": self.width, "recursion_limit": 32})
