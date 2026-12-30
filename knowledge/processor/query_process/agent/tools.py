"""将计划里的只读动作交给既有的检索执行器。"""
from copy import copy
import re
from threading import Lock
from types import MappingProxyType

from ..nodes.search_embedding import SearchEmbeddingNode
from ..nodes.search_embedding_hyde import SearchEmbeddingHydeNode
from ..nodes.query_kg import QueryKgNode
from ..retrieval import adapters
from ..retrieval.contracts import RetrievalRequest
from ..retrieval.executor import Executor
from .planning import search_text
from .routing import CATALOG_MODEL
from .telemetry import measure

_NODES = {"embedding": SearchEmbeddingNode, "hyde": SearchEmbeddingHydeNode, "kg": QueryKgNode}
_EDITION = re.compile(r"[A-Za-z0-9_.:-]{1,128}")


ActionScope = frozenset[tuple[int, str, str]]


def validate_action_scope(actions: ActionScope | None, *, items=None):
    """仅服务端可限制工具。None 沿用通用目录，空集拒绝全部动作。"""
    if actions is None:
        return
    if type(actions) is not frozenset:
        raise ValueError("invalid_action_scope")
    for entry in actions:
        if type(entry) is not tuple or len(entry) != 3:
            raise ValueError("invalid_action_scope")
        turn, item, channel = entry
        if (type(turn) is not int or turn not in (1, 2, 3)
                or type(item) is not str or not re.fullmatch(CATALOG_MODEL, item)
                or (items is not None and item not in items)
                or type(channel) is not str or channel not in _NODES):
            raise ValueError("invalid_action_scope")


def copy_manual_versions(versions):
    """在服务装配和运行边界复制。版本是受信配置，不写入请求或模型输入。"""
    if versions is None:
        return {}
    if type(versions) is not dict:
        raise ValueError("invalid_manual_versions")
    copied = versions.copy()
    if any(type(name) is not str or not re.fullmatch(CATALOG_MODEL, name)
           or type(version) is not str or not _EDITION.fullmatch(version)
           for name, version in copied.items()):
        raise ValueError("invalid_manual_versions")
    return copied


class ToolRun:
    def __init__(self, registry, *, budget=12, manual_versions=None, allowed_actions: ActionScope | None = None,
                 **options):
        validate_action_scope(allowed_actions)
        self._allowed_actions = allowed_actions
        self._manual_versions = MappingProxyType(copy_manual_versions(manual_versions))
        self.authority = Executor(registry, **options)
        if self._manual_versions and (type(self.authority.snapshot) is not str
                                     or not _EDITION.fullmatch(self.authority.snapshot)):
            raise ValueError("invalid_manual_snapshot")
        if type(budget) is not int or not 1 <= budget <= 12:
            raise ValueError("invalid_budget")
        self._lock = Lock()
        self._used = set()
        self._model_budget = None
        self.budget = budget
        self.scope = {"evaluation": self.authority.isolated, "task_id": self.authority.task_id or "",
                      "session_id": self.authority.session.scope if self.authority.session else ""}
        self.request = RetrievalRequest(snapshot=self.authority.snapshot,
                                        deadline=self.authority.clock() + min(25., registry.config.retrieval_timeout_s))
        self.cancelled = self.authority.cancelled

    @property
    def manual_versions(self):
        return self._manual_versions

    def split_pair(self):
        """只在派发前划拨一次。两个图共用撤销、失效锁存、快照和原截止时间。"""
        self.check()
        with self._lock:
            if self.budget != 12 or self._used or self._model_budget is not None:
                raise ValueError("comparison_budget_locked")
            children = []
            for _ in range(2):
                child = copy(self)
                child.request = RetrievalRequest(snapshot=self.request.snapshot, deadline=self.request.deadline)
                child.scope = self.scope.copy()
                child._lock = Lock()
                child._used = set()
                child.budget = 6
                children.append(child)
            self.budget = 0
            return tuple(children)

    def bind_model_budget(self, budget):
        """本轮所有模型共享一份账本，开始执行后禁止替换。"""
        with self._lock:
            if self._model_budget is not None or self._used:
                raise ValueError("model_budget_locked")
            self._model_budget = budget

    @property
    def remaining(self):
        with self._lock:
            return self.budget - len(self._used)

    def check(self):
        self.authority.check_scope(self.scope)
        if self.authority.clock() >= self.request.deadline:
            raise TimeoutError("expired")

    def call(self, fn, *args):
        """同步模型调用共用检索的工作槽位和绝对截止时间。"""
        from ..base import bounded_call

        def execute():
            self.check()
            return fn(*args)

        self.check()
        result = bounded_call(execute, self.request.deadline, self.authority.clock, wait_for_slot=True)
        self.check()
        return result

    def permits(self, turn, item, channel):
        """仅查看本次运行的宿主配置。实际派发仍须独立检查完整计划和单步。"""
        allowed = self._allowed_actions
        return allowed is None or (type(turn) is int and (turn, item, channel) in allowed)

    def check_action(self, step, goal, turn):
        if not self.permits(turn, goal.item, step.tool):
            raise ValueError("unauthorized_action")

    def _node(self, channel, config):
        return _NODES[channel](config)

    def perform(self, step, goal, round_no=1):
        self.check()
        if step.tool not in _NODES or goal.key != step.goal:
            raise ValueError("invalid_goal")
        self.check_action(step, goal, round_no)
        text = search_text(goal)
        state = {**self.scope, "original_query": text, "rewritten_query": text,
                 "item_names": [goal.item], "retrieval_deadline": self.request.deadline}
        request = RetrievalRequest(run_ref=self.request.run_ref, task=step.key, round=round_no,
                                   deadline=self.request.deadline, snapshot=self.request.snapshot,
                                   grants={step.tool: f"{step.tool}-{round_no}"})
        child = self.authority.for_step(state, request)
        with self._lock:
            identity = (round_no, step.key)
            if identity in self._used or len(self._used) >= self.budget:
                raise ValueError("duplicate_or_over_budget")
            self._used.add(identity)
        with measure("tool", tool=step.tool, round=round_no) as fields:
            node = self._node(step.tool, child.registry.config)
            node.tool_budget = self._model_budget
            if step.tool == "kg":
                node.candidate_graph = True
            result = adapters.adapt(child, node, request, state, guarded=True)
            child.receipt(result)
            fields["result"] = result.attempt.status
            return result
