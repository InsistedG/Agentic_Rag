"""候选图单次运行的受信任装配。运行对象不进入 LangGraph 状态。"""
from threading import Lock

from ..base import BaseNode, _BRANCHES
from ..nodes.answer_output import AnswerOutputNode
from ..state import QueryGraphState
from . import adapters
from .contracts import CHANNELS, Attempt, RetrievalRequest
from .evidence import build_pool, retained_candidates
from .merge import usage


class GuardedAnswerOutput(AnswerOutputNode):
    """沿用原有生成，写入前再确认授权。不会持有会话锁等待模型。"""

    def _write_history(self, state):
        self.retrieval.executor.check_scope(state)
        super()._write_history(state)

    def _update_long_term_memory(self, state):
        self.retrieval.executor.check_scope(state)
        super()._update_long_term_memory(state)


class Projection:
    def __init__(self, executor):
        self.executor = executor
        self._results = {}
        self._lock = Lock()
        self._begun = False
        self._omitted_relations = 0

    def wire(self, nodes):
        nodes["answer_output"] = GuardedAnswerOutput(self.executor.registry.config)
        for node in nodes.values():
            if isinstance(node, BaseNode):
                node.retrieval = self
                node.config = self.executor.registry.config
        nodes["multi_search"] = self.prepare
        nodes["join"] = self.join

    def enter(self, state):
        self.executor.check_scope(state)
        allowed = {"original_query", "evaluation", "is_stream", "task_id", "session_id",
                   "eval_overrides", "retrieval_events"}
        if state.keys() - allowed or state.get("retrieval_events"):
            raise ValueError("invalid_input")
        if "eval_overrides" in state:
            reg = self.executor.registry
            if (not self.executor.isolated
                    or reg.for_evaluation(state["eval_overrides"]).config != reg.config):
                raise ValueError("invalid_override")
        with self._lock:
            if self._begun:
                raise ValueError("already_started")
            self._begun = True

    def prepare(self, state):
        return {"retrieval_request": self.executor.prepare(state).model_dump()}

    def branch(self, node, state):
        channel = _BRANCHES[node.name][0]
        request = RetrievalRequest.model_validate(state["retrieval_request"])
        result = adapters.adapt(self.executor, node, request, state)
        Attempt.receive(result.attempt.model_dump(), request, channel)
        with self._lock:
            self._results[channel] = result.model_copy(deep=True)
        return self.patch(result)

    def patch(self, result):
        attempt = result.attempt
        channel = attempt.channel
        receipt = self.executor.receipt(result)
        detail = {"status": attempt.status, "elapsed_ms": attempt.elapsed_ms}
        if attempt.reason:
            detail["reason"] = attempt.reason
        return {**adapters.project(result), channel + "_status": detail,
                "retrieval_events": receipt}

    def join(self, state):
        self.executor.check_scope(state)
        request = RetrievalRequest.model_validate(state["retrieval_request"])
        events = state["retrieval_events"]
        accounting = usage(events)
        if set(self._results) != set(CHANNELS) or len(events) != len(CHANNELS):
            raise ValueError("incomplete_run")
        for name, result in self._results.items():
            Attempt.receive(result.attempt.model_dump(), request, name)
            expected = self.patch(result)
            if not expected.pop("retrieval_events").items() <= events.items():
                raise ValueError("invalid_receipt")
            if any(state.get(key) != rows for key, rows in expected.items()):
                raise ValueError("invalid_patch")
        pool = build_pool(request, self._results.values())
        update = {"evidence_pool": pool.model_dump(mode="json"), "retrieval_usage": accounting}
        if pool.conflicts:
            for result in self._results.values():
                valid = retained_candidates(request, result, pool)
                update.update(adapters.project(result, candidates=valid))

        # 旧图谱只关联节点和片段，无法证明某一条边与某一原文逐条对应。
        # 即使同号也不能让未核实的关系经旧字段进入生成提示。
        self._omitted_relations = self._results["kg"].counts.get("unbound_relations", 0)
        update["kg_triples"] = []
        return update

    def process(self, node, state):
        if node.name in _BRANCHES:
            patch = self.branch(node, state)
            channel = _BRANCHES[node.name][0]
            with self._lock:
                result = self._results.get(channel)
            if result is None or patch != self.patch(result):
                raise ValueError("invalid_patch")
            return patch
        if node.name == "item_name_confirm":
            self.enter(state)
        else:
            self.executor.check_scope(state)
        if node.name in ("item_name_confirm", "answer_output"):
            # 只传旧字段，防止旧节点整份回传 Reducer 与候选内部状态。
            state = {k: v for k, v in state.items() if k in QueryGraphState.__annotations__}
        result = node.process(state)
        if node.name == "answer_output":
            self.executor.check_scope(state)
        if node.name == "answer_output" and self._omitted_relations:
            omitted = result.setdefault("omitted", {"documents": 0})
            omitted["relations"] = omitted.get("relations", 0) + self._omitted_relations
            omitted.setdefault("reason", "unbacked_relation")
        return result
