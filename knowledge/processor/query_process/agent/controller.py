"""仅允许确定性控制器决定继续、补查、增量规划或停止。"""
from dataclasses import dataclass

from ..retrieval.contracts import EvidencePool, ToolResult
from .context import Budget
from .graph import ScopedModel, _load
from .model import StructuredModel, structured_messages
from .grading import grade, verdict
from .planning import Plan, Step, validate_plan


@dataclass(frozen=True)
class Choice:
    reason: str
    steps: tuple[Step, ...] = ()


def choose(grades, plan, attempts, *, used_rounds=0, rounds=2, remaining=12, progress=True, permits=None):
    for value, cap in ((used_rounds, 2), (rounds, 2), (remaining, 12)):
        if type(value) is not int or not 0 <= value <= cap:
            raise ValueError("invalid_limits")
    outcome = verdict(grades, [a.status for a in attempts])
    if outcome != "unknown":
        return Choice(outcome)
    if not progress:
        return Choice("no_progress")
    if used_rounds >= rounds:
        return Choice("round_limit")
    if not remaining:
        return Choice("budget")

    # 计划中被阻塞的任务可能未产生回执。其渠道也不能换一个 key 绕过依赖。
    available, seen = {}, {(s.goal, s.tool) for s in plan.steps}
    by_task = {s.key: s.goal for s in plan.steps}
    for event in attempts:
        goal = by_task[event.task]
        seen.add((goal, event.channel))
        if event.status in ("empty", "ok"):
            available.setdefault(goal, event.task)
    missing = [g.goal for g in grades if g.status == "missing" and g.goal.key in available]
    if not missing:
        return Choice("blocked")
    steps = []
    for goal in missing:
        unused = [tool for tool in ("embedding", "hyde", "kg") if (goal.key, tool) not in seen]
        if not unused:
            continue
        # 只在原目标内选择，不拿另一型号的动作填补无权执行的缺口。
        channel = next((tool for tool in unused if permits is None or permits(used_rounds + 2, goal.item, tool)), None)
        if channel is None:
            raise ValueError("unauthorized_action")
        steps.append(Step(key=available[goal.key], goal=goal.key, tool=channel))
        if len(steps) == remaining:
            break
    if not steps:
        return Choice("exhausted")
    return Choice("replan" if used_rounds else "retrieve", tuple(steps))


@dataclass(frozen=True)
class LoopResult:
    state: dict
    grades: tuple
    attempts: tuple
    stop: str
    rounds: int


class Controller:
    def __init__(self, graph, *, rounds=2, judge=None, progress=None, read_mode_paragraphs=False,
                 reuse_single_step=False, grader=None):
        self.grader = grader
        if type(reuse_single_step) is not bool:
            raise ValueError("invalid_single_step")
        self.reuse_single_step = reuse_single_step
        if type(read_mode_paragraphs) is not bool:
            raise ValueError("invalid_mode_paragraphs")
        self.read_mode_paragraphs = read_mode_paragraphs
        if type(rounds) is not int or not 0 <= rounds <= 2:
            raise ValueError("invalid_limits")
        self.graph, self.rounds, self.judge = graph, rounds, judge
        self.progress = progress or (lambda label: None)

    def invoke(self, intent):
        graph = self.graph
        self.progress("路径与取证")
        return self._from_initial(intent, graph.invoke(intent))

    def _from_initial(self, intent, state):
        """仅由同一运行或经服务端认证的首轮快照进入。"""
        graph = self.graph
        if state.get("stop"):
            return LoopResult(state, (), (), state["stop"], 0)
        # 真实手册规划节点已把按商品提炼的检索词写入目标。后续补查沿用同一份目标。
        if self.grader is not None:
            intent = _load(type(intent), state["intent"])
        plan = _load(Plan, state["plan"])
        rows = [_load(ToolResult, row) for row in state["rows"].values()]
        by_task = {s.key: s for s in plan.steps}
        goals = {g.key: g for g in intent.goals}
        state["increments"] = []
        prior = None
        decisions = {}  # 本次运行独占，同一片的判定跨补查轮次保持稳定。
        for count in range(self.rounds + 1):
            graph.run.check()
            self.progress("核对必要条件" if not count else f"复核条件 {count}")
            pool = _load(EvidencePool, state["pool"])
            attempts = tuple(row.attempt for row in rows)
            grades = (self.grader or grade)(intent, plan, pool, state["rankings"], graph.run.request,
                           judge=self.judge, attempts=attempts, decisions=decisions,
                           versions=graph.run.manual_versions, read_mode_paragraphs=self.read_mode_paragraphs)
            coverage = {(g.goal.key, g.status) for g in grades if g.status != "missing"}
            action = choose(grades, plan, attempts, used_rounds=count, rounds=self.rounds,
                            remaining=graph.run.remaining, progress=prior is None or bool(coverage - prior),
                            permits=graph.run.permits)
            if not action.steps:
                return LoopResult(state, grades, attempts, action.reason, count)
            prior = coverage
            needed = {s.goal for s in action.steps}
            items = {goals[k].item for k in needed}
            subset = intent.model_copy(update={
                "goals": tuple(g for g in intent.goals if g.key in needed),
                "entities": tuple(e for e in intent.entities if e.name in items),
            })
            delta = Plan(version=1, steps=action.steps)
            if action.reason == "replan":
                task = "只为剩余目标安排依赖，不改动 allowed 中的任务标识、工具和目标。返回版本 1。"
                data = {"goals": [g.model_dump() for g in subset.goals],
                        "allowed": [s.model_dump(mode="json") for s in action.steps]}
                if not self._can_reuse(state, grades, attempts, action.steps, task, data):
                    self.progress("重排剩余任务")
                    try:
                        delta = self._replan(subset, action.steps, task, data)
                    except (ValueError, TimeoutError, RuntimeError):
                        graph.run.check()
                        return LoopResult(state, grades, attempts, "replan_rejected", count)
            self.progress(f"定向补查 {count + 1}")
            patch = graph.increment(subset, delta, count + 2)
            state["increments"].append({k: patch[k] for k in ("plan", "blocked", "rows")})
            rows.extend(_load(ToolResult, raw) for raw in patch["rows"].values())
            state.update(graph.rank(rows, by_task, goals, state["rankings"]))
        raise RuntimeError("round_overflow")

    def _can_reuse(self, state, grades, attempts, steps, task, data):
        if not self.reuse_single_step or len(steps) != 1 or steps[0].after:
            return False
        # 剩余工具次数可能截断动作列表，必须回看所有目标。
        if [g.goal.key for g in grades if g.status == "missing"] != [steps[0].goal]:
            return False
        if state.get("blocked") or any(p["blocked"] for p in state["increments"]):
            return False
        if any(g.unavailable for g in grades) or any(a.status not in ("ok", "empty") for a in attempts):
            return False
        scoped = self.graph.model
        model = scoped.model if isinstance(scoped, ScopedModel) else None
        if not isinstance(model, StructuredModel) or not isinstance(model.budget, Budget):
            return False
        if type(model.reply) is not int or model.reply <= 0:
            return False
        return model.budget.fits_with_spare_window(structured_messages(task, data, Plan), model.reply)

    def _replan(self, subset, allowed, task, data):
        if self.graph.model is None:
            raise ValueError("no_planner")
        proposal = self.graph.model.ask(task, data, Plan)
        delta = validate_plan(proposal, subset, self.graph.run.remaining)
        if {(s.key, s.goal, s.tool) for s in delta.steps} != {(s.key, s.goal, s.tool) for s in allowed}:
            raise ValueError("unauthorized_change")
        return delta
