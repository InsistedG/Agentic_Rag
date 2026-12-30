"""同一任务下的两条双屏接法，独立取证，不继承或写入用户设备。"""
from dataclasses import dataclass
from typing import Literal

from knowledge.processor.query_process.agent.context import Budget
from knowledge.processor.query_process.agent.service import Outcome
from knowledge.processor.query_process.exceptions import QueryProcessError
from knowledge.utils import task_utils as tasks

from .agent_query_service import AgentQueryService


@dataclass(frozen=True, slots=True)
class DisplaySide:
    items: tuple[str, ...]
    mode: str
    outcome: Outcome


@dataclass(frozen=True, slots=True)
class DisplayComparison:
    status: Literal["compared", "clarify", "failed"]
    rows: tuple[DisplaySide, ...] = ()


class DisplayComparisonService:
    def __init__(self, query: AgentQueryService):
        if type(query) is not AgentQueryService:
            raise ValueError("invalid_comparison_resources")
        self._query = query

    def _prepare(self, state):
        if type(state) is not dict or state.get("is_stream") is not False:
            raise ValueError("invalid_comparison_state")
        state = state.copy()
        task = state.get("task_id")
        if type(task) is not str or tasks.owned_query_session(task, self) is None:
            raise ValueError("invalid_comparison_task")
        run = self._query._begin(state)
        tasks.check_comparison(task, self, claim=True)
        text = state["original_query"]
        if not text.startswith("对比：") or text.count("；") != 1:
            return run, ()
        questions = text[3:].split("；")
        if not all(q.strip() for q in questions):
            return run, ()
        left, right = (self._query._resolve(run, q) for q in questions)
        if (not left.conditions or left.conditions != right.conditions
                or left.items[0] != right.items[0] or left.items[2:] != right.items[2:]
                or left.items[1] == right.items[1]):
            return run, ()
        return run, (left, right)

    def compare(self, state, *, collect_origins=False) -> DisplayComparison:
        parent, layouts = self._prepare(state)

        def check():
            parent.check()
            tasks.check_comparison(parent.authority.task_id, self)

        check()
        if not layouts:
            return DisplayComparison("clarify")
        budget = Budget()
        rows = []
        # 分支内部仍按 DAG 并发，分支之间顺序执行，任一失败立即结束。
        for run, intent in zip(parent.split_pair(), layouts, strict=True):
            check()
            service = self._query._decision(run, budget=budget, rounds=1, collect_origins=collect_origins)
            try:
                outcome = service.respond(intent)
            except QueryProcessError:
                # 节点错误可能源于整个任务的授权失效，先复核再按普通执行故障处理。
                check()
                return DisplayComparison("failed")
            check()
            if (not service.verified_for(intent, outcome)
                    or outcome.code not in ("yes", "no", "unknown", "conflict")
                    or outcome.code in ("yes", "no") and not outcome.eligible
                    or outcome.code != "unknown" and not outcome.citations):
                return DisplayComparison("failed")
            rows.append(DisplaySide(intent.items, intent.conditions[1], outcome))
        check()
        return DisplayComparison("compared", tuple(rows))
