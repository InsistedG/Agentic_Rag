"""模型只选择目标编号、检索方式和依赖，参数由服务端构建。"""
from copy import deepcopy
from graphlib import TopologicalSorter
from typing import Literal

from pydantic import Field

from ..retrieval.contracts import Contract, Ref, ToolCall
from .routing import Intent

_MAX_STEPS = 8


class Step(Contract):
    key: Ref
    goal: Ref
    tool: Literal["embedding", "hyde", "kg"] = "embedding"
    after: tuple[Ref, ...] = ()


class Plan(Contract):
    version: int = Field(ge=1, le=1)
    steps: tuple[Step, ...] = Field(min_length=1, max_length=_MAX_STEPS)


def validate_plan(plan: Plan, intent: Intent, limit: int) -> Plan:
    plan = Plan.model_validate(plan.model_dump())
    if (type(limit) is not int or not 1 <= len(plan.steps) <= min(_MAX_STEPS, limit)
            or plan.version != 1 or len({s.key for s in plan.steps}) != len(plan.steps)):
        raise ValueError("invalid_plan")
    if (intent.failed or intent.missing or not intent.question.strip() or
            any(e.status != "confirmed" or not e.name for e in intent.entities)):
        raise ValueError("unresolved")
    if len({(s.goal, s.tool) for s in plan.steps}) != len(plan.steps):
        raise ValueError("duplicate_action")
    goals = {g.key: g for g in intent.goals}
    if (len(goals) != len(intent.goals) or {s.goal for s in plan.steps} != goals.keys()
            or {g.item for g in goals.values()} != set(intent.items)):
        raise ValueError("incomplete_goals")
    for step in plan.steps:
        goal = goals[step.goal]
        ToolCall(channel=step.tool, item_names=(goal.item,), original_query=intent.question,
                 rewritten_query=search_text(goal))
    _topology(plan)
    return plan


def search_text(goal):
    return " ".join(filter(None, (goal.item, goal.attribute, goal.condition)))


def make_plan(intent, path, model, limit):
    if path == "agentic" and model is not None:
        if type(limit) is not int or not 1 <= len(intent.goals) <= min(_MAX_STEPS, limit):
            raise ValueError("invalid_budget")
        plan = model.ask(
            "版本 1。任务≤max_tasks，key与(goal,tool)唯一。"
            "goal覆盖各目标key，after仅列须先成功的key。",
            {"question": intent.question, "goals": [g.model_dump() for g in intent.goals],
             "conditions": intent.conditions, "max_tasks": min(_MAX_STEPS, limit)}, Plan)
        return validate_plan(plan, intent, limit)
    if path != "fast" or len(intent.goals) != 1 or intent.conditions:
        raise ValueError("invalid_route")
    plan = Plan(version=1, steps=(Step(key="fast", goal=intent.goals[0].key),))
    return validate_plan(plan, intent, limit)


def _topology(plan):
    edges = {s.key: s.after for s in plan.steps}
    if any(len(set(deps)) != len(deps) or not set(deps) <= edges.keys() for deps in edges.values()):
        raise ValueError("invalid_dependencies")
    return edges, tuple(TopologicalSorter(edges).static_order())


def wave(plan: Plan, statuses: dict, width: int):
    """一波结束后重算就绪集，不向失败前置的后代派发。"""
    edges, order = _topology(plan)
    if (type(width) is not int or not 1 <= width <= 4 or statuses.keys() - edges.keys()
            or set(statuses.values()) - {"ok", "error", "timeout", "skipped", "empty"}):
        raise ValueError("invalid_schedule")
    blocked, ready = set(), []
    for key in order:
        deps = edges[key]
        if key in statuses:
            if any(statuses.get(d) != "ok" for d in deps):
                raise ValueError("unmet_prerequisite")
        elif any(d in blocked or d in statuses and statuses[d] != "ok" for d in deps):
            blocked.add(key)
        elif all(d in statuses for d in deps):
            ready.append(key)
    return tuple(sorted(ready)[:width]), tuple(sorted(blocked))


def merge_rows(left, right):
    for key in left.keys() & right.keys():
        if left[key] != right[key]:
            raise ValueError("result_conflict")
    return {key: deepcopy(left[key] if key in left else right[key])
            for key in sorted(left.keys() | right.keys())}
