"""候选交付管理器。只接受服务端可信回调与受限目标。"""
import logging
import sqlite3
from typing import Literal

from pydantic import Field

from . import checkpoint
from .store import Conflict, Missing
from ..agent.grading import Citation
from ..agent.service import Outcome
from ..memory.contracts import Access, Source, Target, qualifies
from ..retrieval.contracts import Contract


class Delivery(Contract):
    run_id: str
    expected: int = Field(ge=0)
    target: Target
    code: Literal["facts", "yes", "no"]
    answer: str = Field(min_length=1, max_length=16384)
    citations: tuple[Citation, ...] = Field(min_length=1, max_length=32)

    def outcome(self):
        return Outcome(self.code, self.answer, "verified", eligible=True, citations=self.citations)


class RecoveryManager:
    def __init__(self, store, memory):
        self.store, self.memory = store, memory

    def snapshot(self, access: Access, run_id):
        with access.guard() as scope:
            return self.store.snapshot(scope.key, run_id)

    def cancel(self, access: Access, run_id):
        with access.guard() as scope:
            return self.store.cancel(scope.key, run_id)

    def start(self, access, target, evaluate, *, pause=False):
        with access.guard() as scope:
            job = self.store.create(scope.key)
            lease = self.store.acquire(scope.key, job.run_id)
        try:
            version = self.memory.read(access).version
            # 检索运行独立于持久图。不得把正文或工具上下文传给 Checkpointer。
            outcome = evaluate()
            if not qualifies(target, outcome, explicit=True):
                return self._commit(lease, "failed")
            delivery = Delivery(run_id=job.run_id, expected=version, target=target,
                                code=outcome.code, answer=outcome.text, citations=outcome.citations)
            with access.guard():
                self.store.stage(lease, delivery.model_dump_json())
        except Exception:
            return self._commit(lease, "failed")
        return self._advance(access, lease, resume=False, pause=pause)

    def resume(self, access, run_id):
        with access.guard() as scope:
            current = self.store.snapshot(scope.key, run_id)
            if current.status in ("completed", "failed", "cancelled"):
                return current
            lease = self.store.acquire(scope.key, run_id, resume=True)
        return self._advance(access, lease, resume=True, pause=False)

    def _commit(self, lease, status):
        try:
            if status == "paused":
                return self.store.pause(lease)
            return self.store.finish(lease, failed=status == "failed", remember=status == "completed")
        except (OSError, sqlite3.Error):
            # 提交后未收到确认时读取同一租约的收据，不能再做一次转换。
            return self.store.receipt(lease, status)

    def _advance(self, access, lease, *, resume, pause):
        try:
            item = Delivery.model_validate_json(self.store.load(lease))
            if item.run_id != lease.run_id or not qualifies(item.target, item.outcome(), explicit=True):
                return self._commit(lease, "failed")
            completed = checkpoint.advance(self.store.path, lease, clock=self.store.clock,
                                           resume=resume, pause=pause)
            with access.guard() as scope:
                if scope.key != lease.scope or self.memory.read(access).version != item.expected:
                    return self._commit(lease, "failed")
                if completed is False and pause:
                    return self._commit(lease, "paused")
                if completed is not True or pause:
                    return self._commit(lease, "failed")
                result = self._commit(lease, "completed")
        except (Conflict, Missing):
            raise
        except Exception:
            return self._commit(lease, "failed")

        # 此时已持久完成。补偿本身失败不得覆盖终态，也不再触发检索。
        try:
            self.compensate(access, lease.run_id)
        except Exception:
            # 写入或确认可能已提交，本次不盲重试。以下复核也涵盖返回 pending 的超时。
            logging.getLogger(__name__).warning("记忆补偿未确认，重新核对任务终态")
        with access.guard() as scope:
            if scope.key != lease.scope:
                raise Missing
            if self.store.receipt(lease, "completed") != result:
                raise Conflict
            return result

    def compensate(self, access, run_id):
        with access.guard() as scope:
            state, payload = self.store.effect(scope.key, run_id)
            if state != "pending":
                return state
            item = Delivery.model_validate_json(payload)
            if item.run_id != run_id:
                raise Conflict
            # 待办读取、反序列化后再核对有效期和归属。实际写入仍受原版本 CAS 约束。
            self.store.snapshot(scope.key, run_id)
            source = Source(user=run_id + ".user", assistant=run_id + ".assistant")
            try:
                receipt = self.memory.write(access, item.expected, source, item.target,
                                            item.outcome(), explicit=True)
            except (OSError, sqlite3.Error):
                return "pending"
            return self.store.acknowledge(scope.key, run_id,
                                          applied=receipt.status in ("written", "duplicate"))
