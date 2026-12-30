"""每次检索独立持有授权与派发记录，禁止在图状态中传递运行对象。"""
import json
from hashlib import sha256
from threading import Event, Lock
from time import monotonic

from .contracts import CHANNELS, Attempt, Channel, RetrievalRequest
from .merge import event_patch, merge_events, usage
from .registry import Registry


class Executor:
    def __init__(self, registry: Registry, *, session=None, task_id=None,
                 isolated=False, limit=4, snapshot="", clock=None, observer=None):
        if type(limit) is not int or not 0 <= limit <= len(CHANNELS):
            raise ValueError("invalid_budget")
        self.observer = observer
        self.observation_failures = 0
        self.clock = clock or monotonic
        self.registry = registry
        self.session = session
        self.task_id = task_id
        self.isolated = isolated
        self.limit = limit
        self.snapshot = snapshot
        self.cancelled = Event()
        self._invalid_scope = Event()
        self._lock = Lock()
        self.claimed = set()
        self._events = {}
        self._request = None
        self._wait_for_slot = False

    def _ensure_active(self):
        if self._invalid_scope.is_set():
            raise ValueError("invalid_scope")
        if self.cancelled.is_set():
            raise ValueError("cancelled")

    def check_scope(self, state: dict):
        self._ensure_active()
        try:
            self._validate_scope(state)
        except Exception:
            # 单次权限检查不确定即停止整轮，后续读成功不能恢复本轮的派发资格。
            self._invalid_scope.set()
            raise ValueError("invalid_scope") from None
        self._ensure_active()

    def _validate_scope(self, state: dict):
        from knowledge.utils.task_utils import (
            TASK_STATUS_COMPLETED, TASK_STATUS_FAILED, get_task_status, query_session,
        )
        if self.isolated and self.session is None and state.get("evaluation") is True:
            task_id = state.get("task_id", "")
            if not isinstance(task_id, str) or task_id.startswith("q_") or query_session(task_id):
                raise ValueError("invalid_scope")
            return
        if (self.isolated or state.get("evaluation") or self.session is None
                or not self.task_id or self.task_id != state.get("task_id")
                or self.session is not query_session(self.task_id)
                or get_task_status(self.task_id) in (TASK_STATUS_COMPLETED, TASK_STATUS_FAILED)
                or self.session.scope != state.get("session_id")):
            raise ValueError("invalid_scope")
        with self.session.guard():
            pass

    def prepare(self, state: dict) -> RetrievalRequest:
        self.check_scope(state)
        with self._lock:
            if self._request is not None:
                raise ValueError("already_prepared")
            self._calls = {c: self.registry.call(c, state) for c in CHANNELS}
            eligible = [c for c in CHANNELS if self.registry.allowed(self._calls[c])]
            self._reserved = frozenset(eligible[:self.limit])
            self._request = RetrievalRequest(
                deadline=state.get("retrieval_deadline", 0), snapshot=self.snapshot,
                grants={c: c + "-1" for c in CHANNELS},
            )
            return self._request.model_copy(deep=True)

    def for_step(self, state, request: RetrievalRequest):
        """由宿主缩小授权至一个本地动作，复用失败锁存和单次领取。"""
        self.check_scope(state)
        request = RetrievalRequest.model_validate(request.model_dump())
        if (len(request.grants) != 1 or "web" in request.grants or self.limit == 0
                or request.deadline != state.get("retrieval_deadline") or request.snapshot != self.snapshot):
            raise ValueError("invalid_grant")
        channel = next(iter(request.grants))
        call = self.registry.call(channel, state)
        if not self.registry.allowed(call):
            raise ValueError("invalid_grant")
        child = Executor(self.registry, session=self.session, task_id=self.task_id,
                         isolated=self.isolated, limit=1, snapshot=self.snapshot,
                         clock=self.clock, observer=self.observer)
        child._invalid_scope = self._invalid_scope
        child.cancelled = self.cancelled
        child._wait_for_slot = True
        child._request = request.model_copy(deep=True)
        child._reserved = frozenset({channel})
        child._calls = {channel: call}
        return child

    def claim(self, channel: Channel, request: RetrievalRequest, state: dict) -> str:
        self.check_scope(state)
        with self._lock:
            if (not self._request or request != self._request or channel not in self._calls
                    or self.registry.call(channel, state) != self._calls[channel]):
                raise ValueError("invalid_call")
            if not self.registry.allowed(self._calls[channel]):
                return "web_not_allowed"
            if channel not in self._reserved:
                return "budget"
            if channel in self.claimed:
                return "in_progress"
            self.claimed.add(channel)
            return ""

    def settle(self, event: Attempt, digest: str) -> dict:
        Attempt.receive(event.model_dump(), self._request, event.channel)
        patch = event_patch(event, digest)
        with self._lock:
            if event.started and event.channel not in self.claimed:
                raise ValueError("invalid_call")
            duplicate = patch.items() <= self._events.items()
            self._events = merge_events(self._events, patch)
            usage(self._events)  # 相同事件的不同载荷阻断本轮结算。
        if not duplicate and self.observer is not None:
            self._observe(event)
        return patch

    def _observe(self, event):
        from ..base import _BRANCHES
        name = event.channel
        record = {
            "run_ref": event.run_ref, "attempt": event.attempt, "tool": name,
            "node": next(node for node, (tool, _) in _BRANCHES.items() if tool == name),
            "started": event.started, "status": event.status, "reason": event.reason,
            "elapsed_ms": event.elapsed_ms, "k": self._calls[name].limit,
            "tokens": event.tokens, "cost": event.cost,
        }
        try:
            if self.observer(record) is not False:
                return
        except Exception:
            pass  # 不记录诊断接收者的异常正文。
        with self._lock:
            self.observation_failures += 1

    def execute(self, channel: Channel, request: RetrievalRequest, state: dict, operation, *, diagnostics=None, guarded=False):
        """原子领取一次。超时后禁止尚未启动的工作进入下游。"""
        from ..base import bounded_call, DispatchFailure

        start = self.clock()
        reason = self.claim(channel, request, state)
        if reason == "in_progress":
            raise ValueError(reason)
        deadline = min(request.deadline, start + getattr(self.registry.config, channel + "_timeout_s"))
        gate = Lock()
        closed = started = False

        def check_client():
            # 同步调用无法强杀。即使模拟时钟未前进，已结算的工作也不能派发下一个请求。
            self.check_scope(state)
            with gate:
                self._ensure_active()
                remaining = deadline - self.clock()
                if closed or remaining <= 0:
                    raise TimeoutError
                return remaining

        def invoke():
            nonlocal started
            self.check_scope(state)
            with gate:
                self._ensure_active()
                if closed or self.clock() >= deadline:
                    raise TimeoutError
                started = True
            if guarded:
                return operation(self._calls[channel], check_client)
            return operation(self._calls[channel])

        result = {}
        status = "skipped"
        if not reason:
            try:
                result = bounded_call(invoke, deadline, self.clock, wait_for_slot=self._wait_for_slot)
                status = "ok" if result.get("candidates", result) else "empty"
            except ValueError:
                reason, status = "invalid_response", "error"
            except DispatchFailure as exc:
                reason, status = str(exc), "error"
            except TimeoutError:
                reason, status = "expired", "timeout"
            except Exception:
                reason, status = "tool_error", "error"
            finally:
                with gate:
                    closed = True

        invalid = None
        try:
            self.check_scope(state)
        except ValueError as exc:
            invalid = exc
            reason, status, result = str(exc), "error", {}
        if status in ("ok", "empty") and self.clock() >= deadline:
            reason, status, result = "expired", "timeout", {}
        # 只冻结结算时已知的警告。超时的线程可能仍在清理，迟到更新不改写回执。
        warnings = {k: v for k, v in dict(diagnostics or {}).items() if k != "valid" and v}
        attempt = Attempt(run_ref=request.run_ref, task=request.task, round=request.round, warnings=warnings,
                          channel=channel, attempt=request.grants[channel], status=status,
                          started=started, reason=reason,
                          elapsed_ms=round((self.clock() - start) * 1000, 3))
        digest = sha256(json.dumps(result, sort_keys=True, allow_nan=False).encode()).hexdigest()
        self.settle(attempt, digest)
        if invalid:
            raise invalid
        return attempt, result

    def receipt(self, result):
        """核对派发账本中的原始状态与内容指纹，不能由分支自报结算。"""
        event = result.attempt
        payload = {}
        if event.status in ("ok", "empty"):
            payload = {"candidates": [c.model_dump() for c in result.candidates], "extras": result.extras}
        digest = sha256(json.dumps(payload, sort_keys=True, allow_nan=False).encode()).hexdigest()
        patch = event_patch(event, digest)
        with self._lock:
            if not patch.items() <= self._events.items():
                raise ValueError("invalid_receipt")
        return patch

    def accounting(self):
        with self._lock:
            return usage(self._events)
