"""仅服务端持有会话授权。记忆不得携带商品结论或原始问答。"""
from collections import Counter
from contextlib import contextmanager
from dataclasses import dataclass
from hashlib import sha256
import json
import re
from typing import Literal

from pydantic import ConfigDict, Field, TypeAdapter, model_validator

from ..retrieval.contracts import Contract, Evidence, Ref, decimal_id
from ..retrieval.evidence import source_key

_RUN = TypeAdapter(Ref)


class Consent(Contract):
    actor: Ref
    user: Ref
    revision: int = Field(ge=1)


@dataclass(frozen=True)
class Scope:
    layer: str
    key: str
    principal: str


class Access:
    def __init__(self, session, *, consent=None, bound=None):
        self.session = session
        self._consent = consent
        self._bound = bound

    def pin(self, scope):
        return Access(self.session, consent=self._consent, bound=scope)

    def _scope(self, layer):
        actor = self.session.actor
        if layer == "session":
            principal = sha256(f"session-actor:{actor}".encode()).hexdigest()
            return Scope(layer, self.session.scope, principal)
        if layer != "user" or self._consent is None:
            raise PermissionError("memory_forbidden")
        grant = self._consent(actor)
        if not isinstance(grant, Consent) or grant.actor != actor:
            raise PermissionError("memory_forbidden")
        grant = Consent.model_validate(grant.model_dump())
        principal = sha256(f"verified-user:{grant.user}".encode()).hexdigest()
        key = sha256(f"user:{principal}:{grant.revision}".encode()).hexdigest()
        return Scope(layer, key, principal)

    @contextmanager
    def guard(self, layer="session"):
        # 仅覆盖短时本地操作。模型和检索不得持有会话锁。
        with self.session.guard():
            scope = self._scope(layer)
            if self._bound and self._bound.layer == layer and self._bound != scope:
                raise PermissionError("memory_revoked")
            yield scope
            with self.session.guard():
                if scope != self._scope(layer):
                    raise PermissionError("memory_revoked")


class Working:
    def __init__(self, access):
        self.access = access
        self.value = None
        self._used = False

    def __enter__(self):
        with self.access.guard():
            if self._used:
                raise RuntimeError("working_closed")
            self._used = True
        return self

    def __exit__(self, *args):
        self.value = None


class Target(Contract):
    # model_copy(update=...) 不校验字段，写入前须按原始字段重验，不能先序列化丢掉异常值。
    model_config = ConfigDict(revalidate_instances="always")

    kind: Literal["single", "pending", "setup", "pending_compare", "pending_mode"]
    item: str = ""
    host: str = ""
    left: str = ""
    right: str = ""
    mode: str = ""
    options: tuple[str, ...] = Field(default=(), exclude_if=lambda value: not value)

    @property
    def is_pending(self) -> bool:
        return self.kind in ("pending", "pending_compare", "pending_mode")

    @model_validator(mode="after")
    def valid(self):
        def model(value):
            return re.fullmatch(r"[A-Z0-9][A-Z0-9_-]{0,63}", value)
        devices = (self.host, self.left, self.right)
        if self.kind != "pending_compare" and self.options:
            raise ValueError("unexpected_options")
        if self.kind in ("single", "pending_compare"):
            if not model(self.item) or self.mode or any(devices):
                raise ValueError("invalid_focus")
            if self.kind == "pending_compare" and (
                    len(self.options) != 2 or not all(map(model, self.options))
                    or len({self.item, *self.options}) != 3):
                raise ValueError("invalid_options")
        else:
            resolution, rate = r"[1-9][0-9]{2,3}p", r"[1-9][0-9]{1,2}Hz"
            pattern = f"{resolution}|{rate}" if self.kind == "pending_mode" else f"{resolution} {rate}"
            if (not all(map(model, devices)) or len(set(devices)) != 3
                    or not re.fullmatch(pattern, self.mode)):
                raise ValueError("invalid_setup")
            if self.kind == "pending":
                if self.item:
                    raise ValueError("unconfirmed_item")
            elif not model(self.item) or self.item in devices:
                raise ValueError("invalid_dock")
        return self


class Source(Contract):
    user: Ref
    assistant: Ref

    @model_validator(mode="after")
    def distinct(self):
        if self.user == self.assistant:
            raise ValueError("message_collision")
        return self


def _bound_sources(clips):
    """回执没有整篇原文，检查可复核的来源、摘要一致性和原句坐标。"""
    scopes, positions, digests = set(), set(), {}
    for clip in clips:
        run, source, snapshot, version, chunk_id = json.loads(clip.key)
        _RUN.validate_python(run, strict=True)
        doc = Evidence(source=source, snapshot=snapshot, version=version,
                       chunk_id=chunk_id, content=clip.text)
        if (source != "local" or not snapshot.strip() or source_key(run, doc) != clip.key
                or chunk_id != clip.chunk_id or decimal_id(chunk_id) != chunk_id
                or clip.start < 0 or clip.end - clip.start != len(clip.text)
                or not re.fullmatch("[0-9a-f]{64}", clip.digest)
                or digests.setdefault(clip.key, clip.digest) != clip.digest):
            return False
        scopes.add((run, snapshot, version))
        positions.add((clip.key, clip.start))
    return len(scopes) == 1 and len(positions) == len(clips)


def _receipt_grades(target, clips):
    """按设备角色还原必要目标。引用的可见顺序不一定等于原始计划顺序。"""
    from ..agent.grading import Grade, _paraphrase, _rule
    from ..agent.routing import DISPLAY_ATTRIBUTES, Goal

    if target.kind == "single":
        attributes = {target.item: "接口"}
    else:
        devices = target.host, target.item, target.left, target.right
        attributes = dict(zip(devices, DISPLAY_ATTRIBUTES, strict=True))
    grouped = {item: [] for item in attributes}
    for clip in clips:
        item = clip.text.partition(" ")[0]
        if item not in grouped:
            return ()
        grouped[item].append(clip)
    grades = []
    for item, rows in grouped.items():
        if not rows:
            return ()
        goal = Goal(key=rows[0].goal, item=item, attribute=attributes[item], condition=target.mode)
        for clip in rows:
            rule = _paraphrase if clip.semantic else _rule
            if clip.goal != goal.key or rule(goal, clip.text) != clip.polarity:
                return ()
        grades.append(Grade(goal=goal, citations=tuple(rows)))
    if len({g.goal.key for g in grades}) != len(grades):
        return ()
    return tuple(grades)


def qualifies(target, result, *, explicit, layer="session"):
    """只接收服务内部产生的终态。进入此函数前已经核验草稿。"""
    from ..agent.answer import _render, compose
    from ..agent.context import Manifest
    from ..agent.grading import Citation, verdict
    from ..agent.service import Outcome

    if (explicit is not True or layer not in ("session", "user") or
            not isinstance(target, Target) or not isinstance(result, Outcome)
            or not isinstance(result.text, str) or not result.text.strip()):
        return False
    try:
        target = Target.model_validate(target)
        if target.is_pending:
            return (layer == "session" and result.code == result.reason == "clarify"
                    and result.eligible is False and result.citations == ()
                    and all(type(n) is int and n == 0
                            for n in (result.attempts, result.rounds, result.corrections)))
        if (result.eligible is not True or not isinstance(result.citations, tuple)
                or not result.citations or result.code not in ("facts", "yes", "no")):
            return False
        clips = tuple(Citation.model_validate(c.model_dump()) for c in result.citations)
        if not _bound_sources(clips):
            return False
        grades = _receipt_grades(target, clips)
    except (ValueError, TypeError, AttributeError, RecursionError):
        return False
    if not grades or verdict(grades) != result.code:
        return False
    # 不重复调用裁判。按同一渲染规则绑定标题、原句、设备和原片编号，保留等价目标换序。
    manifest = Manifest(clips=clips)
    rendered = _render(compose(grades, manifest), manifest, grades)
    title, *lines = rendered.split("\n\n")
    actual_title, *actual_lines = result.text.split("\n\n")
    return actual_title == title and Counter(actual_lines) == Counter(lines)
