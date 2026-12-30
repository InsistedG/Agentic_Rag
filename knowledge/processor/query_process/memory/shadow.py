"""只读影子。候选只能与服务端快照比对，不能提供续问内容或向模型输出。"""
from dataclasses import dataclass
from datetime import date, datetime, timezone
from math import isfinite
import sqlite3
from threading import Lock
from time import time
from typing import Literal

from pydantic import Field

from ..retrieval.contracts import Contract, Ref
from .contracts import Access, Source, Target
from .manager import MemoryManager
from .provider import Snapshot


@dataclass(frozen=True)
class ShadowResult:
    status: Literal["match", "empty", "rejected", "denied", "unavailable"]


class _Fields(Contract):
    version: int = Field(ge=1)
    target: Target
    source: Source
    expires: int = Field(ge=1)


class _Summary(Contract):
    key: Ref = Field(alias="_id")
    scope_type: Literal["session"]
    scope_id: Ref
    user_id: Ref
    role: Literal["user"]
    source_message_ids: list[Ref]
    profile: _Fields
    summary: str
    updated_at: datetime
    message_count: int = Field(ge=2)
    version: int = Field(ge=1, le=1)


class _Memory(Contract):
    id: Ref
    user_id: Ref
    run_id: Ref
    role: Literal["user"]
    metadata: _Fields
    created_at: str
    updated_at: str
    expiration_date: str | None = None
    memory: str
    hash: str | None = None


class _Shadow:
    def __init__(self, reader, *, clock=time):
        self.reader = reader
        self.clock = clock
        self._watermark = 0
        self._lock = Lock()

    def _current_snapshot(self, manager, access):
        snap = manager.read(access)
        now = self._now()
        if (type(snap) is not Snapshot or type(snap.version) is not int or snap.version < 0
                or type(snap.expires) is not int):
            raise ValueError("invalid_shadow_snapshot")
        if snap.target is None and snap.source is None and snap.expires == 0:
            return snap
        if (not snap.version or snap.expires <= now or not isinstance(snap.target, Target)
                or not isinstance(snap.source, Source)):
            raise ValueError("invalid_shadow_snapshot")
        return Snapshot(snap.version, Target.model_validate(snap.target),
                        Source.model_validate(snap.source.model_dump()), snap.expires)

    def observe_current(self, access: Access, manager: MemoryManager) -> ShadowResult:
        """仅核对当前会话，外部 I/O 期间允许其他请求更正或撤销目标。"""
        if not isinstance(access, Access) or not isinstance(manager, MemoryManager):
            return ShadowResult("denied")
        try:
            with access.guard() as scope:
                pinned = access.pin(scope)
            before = self._current_snapshot(manager, pinned)
            result = self.observe(pinned, before)
            if result.status == "denied":
                return result
            # 即使外部数据已过期，也由受控存储推进本地失效水位。
            after = self._current_snapshot(manager, pinned)
            if before != after:
                return ShadowResult("rejected")
            return result
        except (sqlite3.Error, TimeoutError, ConnectionError):
            return ShadowResult("unavailable")
        except ValueError:
            return ShadowResult("rejected")
        except Exception:
            return ShadowResult("denied")

    def _now(self):
        now = self.clock()
        if type(now) not in (float, int) or not isfinite(now):
            raise ValueError("invalid_shadow_time")
        with self._lock:
            # 只保存时间水位，不缓存主体和候选内容。
            if now < self._watermark:
                raise ValueError("shadow_clock_rollback")
            self._watermark = now
        return now

    def observe(self, access: Access, expected: Snapshot) -> ShadowResult:
        if not isinstance(access, Access):
            return ShadowResult("denied")
        try:
            with access.guard() as scope:
                if scope.layer != "session":
                    return ShadowResult("denied")
        except Exception:
            return ShadowResult("denied")

        # 外部对照的 I/O 不持有会话锁，返回前重新校验。
        try:
            data = self._fetch(scope)
        except Exception:
            return ShadowResult("unavailable")
        try:
            with access.guard() as fresh:
                if fresh != scope:
                    return ShadowResult("denied")
                return self._compare(data, scope, expected)
        except Exception:
            return ShadowResult("denied")

    def _compare(self, data, scope, expected):
        try:
            now = self._now()
            row = self._project(data, scope, now)
            if row is None:
                return ShadowResult("empty")
            same = (now < row.expires and row.version == expected.version
                    and row.expires == expected.expires and row.source == expected.source
                    and row.target == expected.target)
            return ShadowResult("match" if same else "rejected")
        except Exception:
            # 不转发第三方数据、异常文本和来源标识。
            return ShadowResult("rejected")


class LegacyShadow(_Shadow):
    """注入 get_memory_summary。旧查询只用 scope_id 过滤，响应必须独立复核。"""

    def _fetch(self, scope):
        return self.reader(scope.key, user_id=scope.principal, strict=True)

    @staticmethod
    def _project(data, scope, now):
        if data == {}:
            return None
        doc = _Summary.model_validate(data)
        source = doc.profile.source
        # PyMongo 缺省解码为不带时区的 UTC。
        stamp = doc.updated_at
        if stamp.tzinfo is None:
            stamp = stamp.replace(tzinfo=timezone.utc)
        if (doc.user_id != scope.principal or doc.scope_id != scope.key
                or doc.source_message_ids != [source.user, source.assistant]
                or stamp.timestamp() > now):
            raise ValueError("summary_mismatch")
        return doc.profile


class Mem0Shadow(_Shadow):
    """注入已隔离的 Mem0 OSS 客户端。只调用 get_all，不嵌入用户问题。"""

    def _fetch(self, scope):
        return self.reader.get_all(filters={"user_id": scope.principal, "run_id": scope.key}, top_k=20)

    @staticmethod
    def _project(data, scope, now):
        if type(data) is not dict or data.keys() != {"results"} or type(data["results"]) is not list:
            raise ValueError("invalid_batch")
        if not data["results"]:
            return None
        # 一个会话只能有一项有效目标。重复、冲突和混入其他范围一律整批拒绝。
        raw, = data["results"]
        row = _Memory.model_validate(raw)
        created = datetime.fromisoformat(row.created_at)
        updated = datetime.fromisoformat(row.updated_at)
        if (row.user_id != scope.principal or row.run_id != scope.key
                or not created.tzinfo or not updated.tzinfo
                or not created.timestamp() <= updated.timestamp() <= now):
            raise ValueError("memory_mismatch")
        if (row.expiration_date is not None and
                date.fromisoformat(row.expiration_date) < datetime.fromtimestamp(now, timezone.utc).date()):
            raise ValueError("expired")
        return row.metadata
