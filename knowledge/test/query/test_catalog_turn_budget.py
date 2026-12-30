"""SPEC-132 · 目录会话的登记次数、失效和原页面重提。"""
from concurrent.futures import ThreadPoolExecutor
from threading import Event

from fastapi import HTTPException
import pytest

from knowledge.api import query_access as access, query_router
from knowledge.test.query.test_catalog_session_expiry import begin, env, lab, rows
from knowledge.test.query.test_catalog_session_http import chain, consume, focus, send
from knowledge.test.query.test_catalog_session_page import START, exchange, simulate
from knowledge.utils import sse_util, task_utils as tasks


def submit(env, sid, query="再查一下", *, stream=False):
    version = focus(env.client, sid).headers["X-Device-Version"]
    return send(env.client, query, sid, version=version, stream=stream)


@pytest.mark.parametrize("bad", [0, -1, False, True, 1.5, "5"])
def test_invalid_limit(bad):
    """TEST-426 / SC-426 · 限制必须是显式正整数，不接受布尔型。"""
    with pytest.raises(ValueError):
        access.WorkbenchSessions(on_expire=lambda scope: None, max_turns=bad)


def test_unlimited_by_default():
    directory = access.WorkbenchSessions()
    current = directory.resolve("actor", None)
    for _ in range(150):
        directory.renew(current)
    assert current.is_current()


@pytest.mark.parametrize("limit", [1, 2, 128])
def test_exact_limit(limit):
    purged = []
    directory = access.WorkbenchSessions(on_expire=purged.append, max_turns=limit)
    current = directory.resolve("actor", None)
    for _ in range(limit):
        directory.renew(current)
        assert current.is_current() and directory.remaining(current) > 0
        assert directory.resolve("actor", current.sid) is current
    with pytest.raises(HTTPException) as exc:
        directory.renew(current)
    assert exc.value.status_code == 404 and not current.is_current() and not purged
    fresh = directory.resolve("actor", None)
    assert purged == [current.scope] and fresh.is_current()


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("last", ["answer", "fail", "forget", "clarify", "hello"])
def test_admission(env, monkeypatch, last, stream):
    """TEST-426 / SC-426 · 版本、查询冲突、读取不占次数，已受理故障计入。"""
    monkeypatch.setattr(env.sessions, "_max_turns", 2, raising=False)
    sid = begin(env)["session_id"]
    current = env.sessions._rows[sid][0]
    for _ in range(3):
        assert focus(env.client, sid).json()["target"]["item"] == "D2"
        assert send(env.client, "再查一下", sid, version=99).status_code == 409
        with pytest.raises(HTTPException) as denied:
            env.sessions.resolve("other", sid)
        assert denied.value.status_code == 404
    with monkeypatch.context() as busy:
        busy.setattr(query_router, "register_query", lambda *a, **k: None)
        assert submit(env, sid).status_code == 409

    question = {"forget": "忘记设备", "hello": "你好", "clarify": chain("D2").question.replace(" 75Hz", "")}
    with monkeypatch.context() as patch:
        if last == "fail":
            def fail(*a, **kw):
                raise RuntimeError("synthetic failure")
            patch.setattr(env.client.app.state.session_service, "_respond", fail)
        r = submit(env, sid, question.get(last, "再查一下"), stream=stream)
        assert r.status_code == 200
        result = consume(env.client, r.json()["task_id"])[-1][1] if stream else r.json()
        if last == "fail":
            assert result["outcome"] == "failed" and not result["answer"]
        elif last == "answer":
            assert result["outcome"] == "yes" and len(result["citation_origins"]) == 4
        else:
            assert result["status"] == "completed"
    assert current.is_current()
    before = rows(env), dict(env.lab.books.calls)
    rejected = submit(env, sid, chain("D1").question, stream=not stream)
    assert rejected.status_code == 404 and rejected.json() == {"detail": "not_found"}
    assert before == (rows(env), dict(env.lab.books.calls)) and not current.is_current()
    assert focus(env.client, sid).status_code == 404 and rows(env) == (0, 0, 0)


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("last_stream", [False, True])
def test_last_in_flight(env, monkeypatch, stream, last_stream):
    """SC-427 / TEST-427 · 额满时，仍在执行的最后一轮不能被竞争者撤销。"""
    env.sessions._max_turns = 2
    sid = begin(env)["session_id"]
    service = env.client.app.state.session_service
    original = service._respond
    entered, resume = Event(), Event()

    def hold(*a, **kw):
        entered.set()
        assert resume.wait(8)
        return original(*a, **kw)

    monkeypatch.setattr(service, "_respond", hold)
    with ThreadPoolExecutor(1) as pool:
        pending = pool.submit(submit, env, sid, stream=last_stream)
        try:
            assert entered.wait(6)
            other = submit(env, sid, stream=stream)
            assert other.status_code == 409 and other.json() == {"detail": "query_in_progress"}
            assert focus(env.client, sid).status_code == 200
        finally:
            resume.set()
        r = pending.result(timeout=8)
    assert r.status_code == 200
    data = r.json()
    result = consume(env.client, data["task_id"])[-1][1] if last_stream else data
    assert result["outcome"] == "yes" and result["answer"]
    assert submit(env, sid, stream=stream).status_code == 404


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("question", ["再查一下", "忘记设备", "你好"])
def test_unclaimed_and_delayed_stream(env, monkeypatch, stream, question):
    """SC-427 / TEST-427 · 丢弃新队列、已撤销的旧流不得补送。"""
    env.sessions._max_turns = 1
    waiting = begin(env, stream=True)
    sid, old = waiting["session_id"], waiting["task_id"]
    queue = sse_util.get_sse_queue(old)
    assert queue is not None
    seen = []
    original = query_router.register_query

    def register(*args, **kwargs):
        task = original(*args, **kwargs)
        seen.append(task)
        return task

    monkeypatch.setattr(query_router, "register_query", register)
    try:
        r = submit(env, sid, question, stream=stream)
        assert r.status_code == 404 and r.json() == {"detail": "not_found"}
        new, = seen
        assert new and not tasks.get_task_status(new) and tasks.query_session(new) is None
        assert new not in tasks._expires and sid not in tasks._in_flight
        assert sse_util.get_sse_queue(new) is None
        assert env.client.get("/stream/" + old).status_code == 404
        assert not tasks.get_task_result(old, "answer")
    finally:
        sse_util.remove_sse_queue(old, queue)


def test_reclaim_fault_and_same_id(env, monkeypatch):
    """SC-427 / TEST-427 · 失败期间保留旧席位。重用同号时拒绝旧对象。"""
    env.sessions.CAPACITY = 2
    env.sessions._max_turns = 1
    first = begin(env)["session_id"]
    old = env.sessions._rows[first][0]
    other = begin(env, chain("D1").question)["session_id"]
    assert submit(env, first).status_code == 404
    purge = env.db.purge
    attempts = []

    def fail(scope):
        attempts.append(scope)
        raise RuntimeError("private")

    with monkeypatch.context() as blocked:
        blocked.setattr(env.db, "purge", fail)
        assert focus(env.client, other).json()["target"]["item"] == "D1"
        assert focus(env.client, first).status_code == 404
        assert send(env.client, "你好").status_code == 503
        assert rows(env) == (2, 6, 2)
    assert attempts and set(attempts) == {old.scope}
    assert env.db.purge == purge
    monkeypatch.setattr(access.secrets, "token_hex", lambda n: first)
    new = env.sessions.resolve(old.actor, None)
    assert new.sid == old.sid and new.is_current() and not old.is_current()
    assert rows(env, old.scope) == (0, 0, 0)
    assert focus(env.client, other).json()["target"]["item"] == "D1"
    assert submit(env, first, chain("D2").question).json()["outcome"] == "yes"
    with pytest.raises(HTTPException):
        env.sessions.renew(old)
    assert new.is_current() and focus(env.client, first).json()["target"]["item"] == "D2"


def test_catalog_full_budget_and_page(env):
    """SC-428 / TEST-428 · 不缩小实际配置。使用第 128、129 次和新会话的真实交付。"""
    client = env.client
    sid = begin(env, chain("D1").question)["session_id"]
    old = env.sessions._rows[sid][0]
    assert rows(env, old.scope) == (1, 3, 1)
    initial = set(env.db._db.execute(
        "SELECT event FROM memory_receipts WHERE scope=?", (old.scope,)).fetchall())
    for i in range(2, 128):
        dock = "D1" if i % 2 else "D2"
        result = submit(env, sid, chain(dock).question)
        assert result.status_code == 200
        assert result.json()["outcome"] == ("no" if dock == "D1" else "yes")
        assert rows(env, old.scope) == (1, 3*i, 1)
    question = chain("D2").question
    last, view, answer = exchange(client, question, sid)
    assert answer["outcome"] == "yes" and view["body"]["target"]["item"] == "D2"
    assert rows(env, old.scope) == (1, 384, 1)
    assert initial <= set(env.db._db.execute(
        "SELECT event FROM memory_receipts WHERE scope=?", (old.scope,)).fetchall())

    again = chain("D1").question
    before = dict(env.lab.books.calls)
    rejected = submit(env, sid, again, stream=True)
    assert rejected.status_code == 404 and not old.is_current()
    assert rows(env, old.scope) == (1, 384, 1) and dict(env.lab.books.calls) == before
    fresh, start, new_answer = exchange(client, again)
    assert fresh["body"]["session_id"] != sid and new_answer["outcome"] == "no"
    assert rows(env, old.scope) == (0, 0, 0) and rows(env) == (1, 3, 1)
    assert not env.lab.controls.docs

    previous, failed, final, calls, count = simulate(START+"""
type(data.question);await send(0);
const previous=dump();
type(data.again);submit();await flush();
const failed=dump(),count=[posts.length,streams.length,gets.length];
await send(1);
return [previous,failed,dump(),posts.map(p=>JSON.parse(p.options.body)),count];
""", question=question, again=again,
        post=[last, dict(code=rejected.status_code, body=rejected.json()), fresh],
        get=[view, start], final=[answer, new_answer])
    assert "D2" in previous["focus"] and "原片" in previous["result"]
    assert count == [2, 1, 1] and "会话已失效" in failed["msg"]
    assert failed["draft"] == again and "D2" not in failed["focus"]
    assert "原片" not in failed["result"] and "可行" not in failed["result"]
    assert [x["session_id"] for x in calls] == [None, sid, None]
    assert calls[2]["query"] == again
    assert "D1" in final["focus"] and "不可行" in final["result"] and "原片" in final["result"]
