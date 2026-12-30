"""真实手册任务的身份、执行租约与完成后偏好补偿。"""
import hmac

from knowledge.processor.query_process.memory.device_memory import StaleVersion
from knowledge.processor.query_process.memory.profile_facts import LABELS
from knowledge.processor.query_process.recovery.live_graph import advance
from knowledge.processor.query_process.recovery.live_store import scope
from knowledge.processor.query_process.recovery.store import Conflict, Missing
from .live_manual_service import check_selection
from .live_steps import LiveSteps
from .live_health import fault
from knowledge.processor.query_process.agent.telemetry import trace


class LiveManager:
    def __init__(self, service, jobs, key, profile=None, owner=None):
        self.service, self.jobs, self.profile, self.owner = service, jobs, profile, owner
        scope(key)
        if profile is not None:
            key = hmac.digest(bytes.fromhex(key), owner.encode("ascii"), "sha256").hex()
        self.key = key

    def reserve(self, body):
        check_selection(self.service.catalog, body["items"], body["question"], agent=True)
        if self.profile:
            self._validate(body["version"])
        return self.jobs.reserve(self.key, body)

    def snapshot(self, rid):
        view = self.jobs.view(self.key, rid)
        if self.profile and view["status"] == "completed":
            body, effect = self.jobs.completed(self.key, rid)
            receipt = self.profile.receipt(self.owner, rid)
            self._validate(receipt or body["version"])
            info = view["data"]["memory"]
            if receipt:
                info.update(status="updated", version=receipt, updated=[LABELS[k] for k in body["learn"]])
            view["effect"] = effect
        return view

    def cancel(self, rid):
        self.jobs.stop(self.key, rid)
        return self.snapshot(rid)

    def _validate(self, version):
        current = self.profile.overview(self.owner)
        if current.get("unavailable"):
            raise RuntimeError("profile_unavailable")
        if not current["enabled"]:
            raise PermissionError
        if current["version"] != version:
            raise StaleVersion

    def compensate(self, rid):
        body, effect = self.jobs.completed(self.key, rid)
        if effect == "pending" and self.profile:
            if self.profile.receipt(self.owner, rid) is None:
                self._validate(body["version"])
                guard = _DeliveryGuard(self.jobs, scope(self.key), rid)
                self.profile.change(self.owner, body["version"], "learn", body["learn"],
                                    run=rid, cancelled=guard)
            self.jobs.acknowledge(scope(self.key), rid, applied=True)
        return self.snapshot(rid)

    def _execute(self, name, body, token):
        if self.profile:
            self._validate(body["version"])
            if name == "plan":
                recalled = self.profile.recall(self.owner, body["version"], body["question"])
                body["preferences"] = {LABELS[k]: v for k, v in recalled.items()}
        body = LiveSteps(self.service, token)(name, body)
        if name != "verify":
            return body
        result = body["result"]
        final = dict(result=result, items=body["items"])
        if self.profile:
            final["version"] = body["version"]
            info = dict(used=body["preferences"], version=body["version"], status="no_evidence", updated=[])
            result["memory"] = info
            if result.get("eligible") is True and result["sources"] and not result["missing"]:
                try:
                    chosen, usage = self.service.extract_profile(body["question"], cancelled=token)
                    info.update(status="unchanged", extraction_usage=usage)
                    if chosen:
                        final["learn"] = chosen
                except Exception:
                    info["status"] = "unavailable"
        return final

    def work(self, rid, pause_after=None, *, lease=None):
        lease = lease or self.jobs.claim(self.key, rid)
        token = _Revoked(self.jobs, lease)
        def execute(name, data):
            try:
                with trace(getattr(getattr(self.service, "health", None), "observer", None)):
                    return self._execute(name, data, token)
            except Exception:
                if not token.is_set():
                    fault(self.service, name)
                raise

        try:
            advance(self.jobs, self.key, lease, execute, pause_after=pause_after)
        except Exception:
            if not token.is_set():
                fault(self.service, "failed")
            try:
                self.jobs.finish(lease, failed=True)
            except Conflict:
                pass  # 取消、到期或已提交后确认丢失，重读唯一可见状态。
        if self.profile and self.jobs.snapshot(scope(self.key), rid).status == "completed":
            try:
                return self.compensate(rid)
            except Exception:
                pass  # 待办随终态提交，只允许显式补偿，不重跑检索。
        return self.snapshot(rid)


class _DeliveryGuard:
    """在向量写入前后和偏好事务提交前重查任务有效期。"""
    def __init__(self, jobs, owner, rid):
        self.jobs, self.owner, self.rid = jobs, owner, rid

    def is_set(self):
        try:
            return self.jobs.snapshot(self.owner, self.rid).status != "completed"
        except Exception:
            return True


class _Revoked:
    def __init__(self, jobs, lease):
        self.jobs, self.lease = jobs, lease

    def is_set(self):
        try:
            self.jobs.check(self.lease)
        except Exception:
            return True
        return False
