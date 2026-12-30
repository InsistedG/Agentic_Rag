"""仅用合成来源探测旧工具和 Mem0，禁止接触真实存储。"""
from dataclasses import asdict
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from knowledge.api.query_access import Session, session_for
from knowledge.processor.query_process.memory.contracts import Access, Source, Target
from knowledge.processor.query_process.memory.provider import Snapshot
from knowledge.processor.query_process.memory.shadow import LegacyShadow, Mem0Shadow

NOW = 1767110400
MARK = "SYNTH_UNTRUSTED"


def shadow_fields(snapshot):
    return {"version": snapshot.version, "expires": snapshot.expires,
            "source": snapshot.source.model_dump(), "target": snapshot.target.model_dump()}


def legacy_row(scope, snapshot, now):
    """显式补全逐项来源的合成投影。旧摘要的常规输出通常没有这些字段。"""
    return {"_id": "sample", "user_id": scope.principal, "scope_id": scope.key,
            "scope_type": "session", "version": 1, "role": "user", "message_count": 2,
            "summary": MARK, "updated_at": datetime.fromtimestamp(now, timezone.utc),
            "profile": shadow_fields(snapshot),
            "source_message_ids": [snapshot.source.user, snapshot.source.assistant]}


def mem0_row(scope, snapshot, now):
    """Mem0 OSS get_all 的单行结构。"""
    stamp = datetime.fromtimestamp(now, timezone.utc).isoformat()
    return {"id": "sample", "user_id": scope.principal, "run_id": scope.key, "role": "user",
            "created_at": stamp, "updated_at": stamp, "memory": MARK,
            "metadata": shadow_fields(snapshot)}


@pytest.fixture
def context(controls):
    access = Access(session_for("synthetic-a", None))
    expected = Snapshot(2, Target(kind="single", item="A1"),
                        Source(user="msg-a", assistant="msg-b"), NOW + 60)
    with access.guard() as scope:
        return access, scope, expected


def test_memory_shadow_legacy(context, monkeypatch, caplog):
    """TEST-107 / SC-107 复用真正的旧工具查询，显式严格读取，仅比对结构化字段。"""
    from knowledge.tools import chat_memory_utils as old

    access, scope, expected = context
    calls = []
    row = legacy_row(scope, expected, NOW)
    table = SimpleNamespace(find_one=lambda where: calls.append(where) or row.copy())
    monkeypatch.setattr(old, "_get_summary_collection", lambda: table)

    def reader(sid, *, user_id, strict):
        calls.append((sid, user_id, strict))
        return old.get_memory_summary(sid, user_id=user_id, strict=strict)

    sample = LegacyShadow(reader, clock=lambda: NOW).observe(access, expected)
    assert asdict(sample) == {"status": "match"}
    assert calls == [(scope.key, scope.principal, True),
                     {"scope_type": "session", "scope_id": scope.key}]
    assert MARK not in caplog.text


def test_memory_shadow_mem0(context, caplog):
    """TEST-107 / SC-107 不传问题或旧消息，不调用 search、add 或删除。"""
    access, scope, expected = context
    calls = []

    def get_all(**options):
        calls.append(options)
        return {"results": [mem0_row(scope, expected, NOW)]}

    client = SimpleNamespace(get_all=get_all)
    sample = Mem0Shadow(client, clock=lambda: NOW).observe(access, expected)
    assert asdict(sample) == {"status": "match"}
    assert calls == [{"filters": {"user_id": scope.principal, "run_id": scope.key}, "top_k": 20}]
    assert MARK not in caplog.text


@pytest.mark.parametrize("legacy", [True, False])
def test_memory_shadow_gate(context, controls, legacy, caplog):
    """TEST-107 / SC-107 伪造身份、清空中的查询和迟到请求均无可用结果。"""
    access, scope, expected = context
    session = access.session
    forged = Access(Session("synthetic-b", session.sid, session.generation))
    calls = []

    def revoke(*args, **kwargs):
        calls.append(1)
        controls.docs[session.sid]["generation"] += 1
        if legacy:
            return legacy_row(scope, expected, NOW)
        return {"results": [mem0_row(scope, expected, NOW)]}

    provider = (LegacyShadow(revoke, clock=lambda: NOW) if legacy else
                Mem0Shadow(SimpleNamespace(get_all=revoke), clock=lambda: NOW))
    assert provider.observe(forged, expected).status == "denied"
    assert not calls
    assert provider.observe(access, expected).status == "denied"
    assert provider.observe(access, expected).status == "denied"
    assert calls == [1]
    assert MARK not in caplog.text


@pytest.mark.parametrize("legacy", [True, False])
def test_memory_shadow_fault(context, legacy, caplog):
    """TEST-107 / SC-107 错误、无记录、恢复分别计数，原始异常不能外泄。"""
    access, scope, expected = context
    rows = iter([TimeoutError(MARK), RuntimeError(MARK), {} if legacy else {"results": []},
                 legacy_row(scope, expected, NOW) if legacy else {"results": [mem0_row(scope, expected, NOW)]}])

    def read(*args, **kwargs):
        value = next(rows)
        if isinstance(value, Exception):
            raise value
        return value

    provider = (LegacyShadow(read, clock=lambda: NOW) if legacy else
                Mem0Shadow(SimpleNamespace(get_all=read), clock=lambda: NOW))
    for code in ("unavailable", "unavailable", "empty", "match"):
        assert asdict(provider.observe(access, expected)) == {"status": code}
    assert MARK not in caplog.text


def observe(legacy, access, expected, data, *, now=NOW):
    def read(*args, **kwargs):
        return data

    shadow = (LegacyShadow(read, clock=lambda: now) if legacy else
              Mem0Shadow(SimpleNamespace(get_all=read), clock=lambda: now))
    return shadow.observe(access, expected).status


@pytest.mark.parametrize("legacy", [True, False])
@pytest.mark.parametrize("bad", [
    "no_owner", "wrong_owner", "wrong_generation", "wrong_session", "wrong_role", "no_role",
    "no_metadata", "source_missing", "source_mismatch", "source_swapped", "source_extra", "target_extra",
    "target_changed", "target_invalid", "made_up", "wrong_version", "boolean_version", "late_expiry",
    "expired", "wrong_time", "missing_time", "extra_key", "empty_identity", "forged_time", "revoked",
])
def test_memory_shadow_guarded_fields(context, legacy, bad):
    """TEST-107 / SC-107 旧画像或不可信行不能充当本轮可继承的值。"""
    access, scope, expected = context
    row = (legacy_row if legacy else mem0_row)(scope, expected, NOW)
    name = "profile" if legacy else "metadata"
    scope_field = "scope_id" if legacy else "run_id"
    fields = row[name]
    now = NOW
    if bad == "no_owner":
        del row["user_id"]
    elif bad == "wrong_owner":
        row["user_id"] = "other"
    elif bad == "wrong_generation":
        row[scope_field] = Session(access.session.actor, access.session.sid, 2).scope
    elif bad == "wrong_session":
        row[scope_field] = Session(access.session.actor, "other", 1).scope
    elif bad == "wrong_role":
        row["role"] = "assistant"
    elif bad == "no_role":
        del row["role"]
    elif bad == "no_metadata":
        del row[name]
    elif bad == "source_missing":
        del fields["source"]
    elif bad == "source_mismatch":
        fields["source"]["assistant"] = "other"
    elif bad == "source_swapped":
        fields["source"] = {"assistant": "msg-a", "user": "msg-b"}
    elif bad == "source_extra":
        fields["source"]["article"] = "other"
    elif bad == "target_extra":
        fields["target"]["answer"] = MARK
    elif bad == "target_changed":
        fields["target"]["item"] = "B1"
    elif bad == "target_invalid":
        fields["target"] = MARK
    elif bad == "made_up":
        fields["revision"] = expected.version + 1
    elif bad == "wrong_version":
        fields["version"] -= 1
    elif bad == "boolean_version":
        expected = Snapshot(1, expected.target, expected.source, expected.expires)
        fields["version"] = True
    elif bad == "late_expiry":
        fields["expires"] += 1
    elif bad == "expired":
        now = expected.expires
    elif bad == "wrong_time":
        now -= 1
    elif bad == "missing_time":
        del row["updated_at"]
    elif bad == "extra_key":
        row["agent_id"] = "other"
    elif bad == "empty_identity":
        row["_id" if legacy else "id"] = ""
    elif bad == "forged_time":
        row["updated_at"] = "not-a-timestamp"
    elif bad == "revoked":
        expected = Snapshot(expected.version + 1)
    data = row if legacy else {"results": [row]}
    assert observe(legacy, access, expected, data, now=now) == "rejected"


@pytest.mark.parametrize("changes", [
    {"scope_type": "user"}, {"version": 2}, {"source_message_ids": []},
    {"source_message_ids": ["msg-b", "msg-a"]}, {"profile": {"confirmed_items": ["A1"]}},
    {"profile": {}, "summary": "已确认 A1"}, {"user_id": ""}, {"message_count": 1},
])
def test_memory_shadow_old_summary(context, changes):
    """TEST-107 / SC-107 即使猜对型号，旧摘要也没有来源、主体和逐项版本保证。"""
    access, scope, expected = context
    data = dict(legacy_row(scope, expected, NOW), **changes)
    assert observe(True, access, expected, data) == "rejected"


@pytest.mark.parametrize("bad", ["second", "opposite", "old", "mixed", "duplicate", "expired",
                                 "missing_id", "date", "time", "future", "reversed", "agent"])
def test_memory_shadow_mem0_batch(context, bad):
    """TEST-107 / SC-107 一条合法记录不能掩盖冲突、混入、重复或过期记录。"""
    access, scope, expected = context
    row = mem0_row(scope, expected, NOW)
    other = dict(mem0_row(scope, expected, NOW), id="other")
    data = {"results": [row]}
    if bad in ("second", "opposite", "old", "mixed", "duplicate"):
        if bad == "opposite":
            other["metadata"]["target"]["item"] = "B1"
        elif bad == "old":
            other["metadata"]["version"] -= 1
        elif bad == "mixed":
            other["run_id"] = "foreign"
        elif bad == "duplicate":
            other = row
        data["results"].append(other)
    elif bad == "expired":
        row["expiration_date"] = "2001-01-01"
    elif bad == "missing_id":
        del row["id"]
    elif bad == "date":
        row["expiration_date"] = "invalid"
    elif bad == "time":
        row["created_at"] = "2020-01-01"
    elif bad == "future":
        row["created_at"] = datetime.fromtimestamp(NOW + 10, timezone.utc).isoformat()
    elif bad == "reversed":
        row["updated_at"] = datetime.fromtimestamp(NOW - 10, timezone.utc).isoformat()
    elif bad == "agent":
        row["actor_id"] = "other"
    for _ in range(2):
        assert observe(False, access, expected, data) == "rejected"
        data["results"].reverse()


@pytest.mark.parametrize("legacy,data", [(True, None), (True, []), (True, "bad"), (False, None),
                                         (False, {}), (False, {"results": None}),
                                         (False, {"results": [None]}),
                                         (False, {"results": [], "next": "more"})])
def test_memory_shadow_shape(context, legacy, data):
    """TEST-107 / SC-107 格式错误要与正常空集分开。"""
    access, _, expected = context
    assert observe(legacy, access, expected, data) == "rejected"


@pytest.mark.parametrize("legacy", [True, False])
def test_memory_shadow_forged_guard(context, legacy):
    """TEST-107 / SC-107 仅模仿 guard 的对象不能取得提供者内容。"""
    from contextlib import nullcontext

    _, scope, expected = context
    forged = SimpleNamespace(guard=lambda: nullcontext(scope))
    calls = []

    def read(*args, **kwargs):
        calls.append(1)
        return {} if legacy else {"results": []}

    provider = LegacyShadow(read) if legacy else Mem0Shadow(SimpleNamespace(get_all=read))
    assert provider.observe(forged, expected).status == "denied"
    assert not calls


@pytest.mark.parametrize("legacy", [True, False])
def test_memory_shadow_rollback(context, legacy):
    """TEST-107 / SC-107 读取期间到期后单进程时钟回拨也不能重现命中。"""
    access, scope, expected = context
    now = [NOW]
    data = (legacy_row(scope, expected, NOW) if legacy else
            {"results": [mem0_row(scope, expected, NOW)]})

    def read(*args, **kwargs):
        if now[0] == expected.expires - 1:
            now[0] += 1
        return data

    provider = (LegacyShadow(read, clock=lambda: now[0]) if legacy else
                Mem0Shadow(SimpleNamespace(get_all=read), clock=lambda: now[0]))
    assert provider.observe(access, expected).status == "match"
    now[0] = expected.expires - 1
    assert provider.observe(access, expected).status == "rejected"
    now[0] = NOW
    assert provider.observe(access, expected).status == "rejected"
