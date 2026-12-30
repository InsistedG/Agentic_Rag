"""仅用 TestClient 和内存身份记录复现同进程、多图实例的派发与订阅边界。"""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event

import pytest
from fastapi import HTTPException

from knowledge.api import query_router as router
from knowledge.test.query.test_query_delivery import browser, events, submit
from knowledge.utils import sse_util as sse, task_utils as tasks


class Runner:
    def __init__(self, answer, *, barrier=None):
        self.answer, self.barrier = answer, barrier
        self.calls = []

    def __bool__(self):
        return False  # 只能以 None 判断是否使用默认图。

    def stream(self, state):
        self.calls.append(state.copy())
        if self.barrier:
            self.barrier.wait(timeout=5)
        text = state["original_query"]
        if text == "error":
            raise RuntimeError("SYNTHETIC_PRIVATE")
        if text == "empty":
            return
        yield {"answer_output": {"answer": self.answer, "outcome": "failed" if text == "failed" else "facts"}}
        if text == "partial":
            raise TimeoutError("SYNTHETIC_PRIVATE")
        yield {"join": {}}


@pytest.fixture
def legacy(controls, monkeypatch):
    old = Runner("默认")
    monkeypatch.setattr(router, "query_app", old)
    return old


def _terminal(client, data, stream):
    if not stream:
        return data
    task = data["task_id"]
    response = client.get("/stream/" + task)
    assert response.status_code == 200
    frames = events(response)
    assert frames[0] == ("ready", {}) and [k for k, _ in frames].count("final") == 1
    assert frames[-1][0] == "final" and sse.get_sse_queue(task) is None
    return frames[-1][1]


@pytest.mark.parametrize("stream", [False, True])
def test_query_runner_scope(legacy, monkeypatch, stream):
    """TEST-209 / SC-209 构造时绑定显式实例，默认图到执行时读取，客户端不能选择运行器或覆盖状态。"""
    runner, updated = Runner("仅此实例"), Runner("运行时默认")
    with pytest.raises(TypeError):
        router.create_query_app(runner)
    bound = router.create_query_app(query_runner=runner)
    default = router.create_query_app(query_runner=None)
    monkeypatch.setattr(router, "query_app", updated)
    for app, expected in ((bound, runner), (default, updated), (router.app, updated)):
        with browser(app) as client:
            response = client.post("/query?query_runner=other", headers={"X-Query-Runner": "other"}, json={
                "query": "问题", "is_stream": stream, "query_runner": "other", "owner": "foreign",
                "task_id": "q_fake", "plan": "malformed", "snapshot": "injected", "evaluation": True,
            })
            assert response.status_code == 200
            data = response.json()
            out = _terminal(client, data, stream)
            assert (out["answer"], out["status"], out["outcome"]) == (expected.answer, "completed", "facts")
            state = expected.calls[-1]
            session = tasks.query_session(state["task_id"])
            assert state == {"original_query": "问题", "task_id": state["task_id"],
                             "session_id": session.scope, "is_stream": stream}
            assert session.sid == data["session_id"] and state["task_id"] != "q_fake"
            assert not {"owner", "query_runner"} & (out.keys() | data.keys())
    assert not legacy.calls and len(runner.calls) == 1 and len(updated.calls) == 2


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("fault", ["error", "partial", "empty", "failed"])
def test_failure_releases_session_without_fallback(legacy, stream, fault):
    runner = Runner("本轮结果")
    with browser(router.create_query_app(query_runner=runner)) as client:
        data = submit(client, stream=stream, query=fault).json()
        failed = _terminal(client, data, stream)
        assert (failed["answer"], failed["outcome"], failed["status"], failed["error"]) == (
            "", "failed", "failed", "query_failed")
        assert "SYNTHETIC_PRIVATE" not in str(failed) and not legacy.calls
        assert len(runner.calls) == 1 and tasks.get_task_status(runner.calls[0]["task_id"]) == "failed"
        followup = submit(client, data["session_id"], stream=False)
        assert followup.status_code == 200 and followup.json()["answer"] == runner.answer
        assert len(runner.calls) == 2 and not legacy.calls


@pytest.mark.parametrize("streams", [(True, False), (False, True), (True, True)])
def test_independent_dispatch_during_overlap(legacy, streams):
    barrier = Barrier(2)
    one, two = Runner("一", barrier=barrier), Runner("二", barrier=barrier)
    with (browser(router.create_query_app(query_runner=one)) as a,
          browser(router.create_query_app(query_runner=two)) as b, ThreadPoolExecutor(2) as pool):
        jobs = [pool.submit(submit, client, stream=stream) for client, stream in zip((a, b), streams)]
        for client, stream, job, runner in zip((a, b), streams, jobs, (one, two)):
            data = job.result(timeout=8).json()
            assert _terminal(client, data, stream)["answer"] == runner.answer
            assert len(runner.calls) == 1
        assert not legacy.calls


@pytest.mark.parametrize("pair", ["different", "shared", "to_default", "from_default"])
@pytest.mark.parametrize("text", ["ok", "error"])
def test_same_identity_cannot_drain_another_instance(legacy, pair, text):
    """TEST-209 / SC-209 同主体同会话甚至同运行器的两个实例也不能互相消费。"""
    first = Runner("甲")
    second = first if pair == "shared" else Runner("乙")
    source = None if pair == "from_default" else first
    other = None if pair == "to_default" else second
    with (browser(router.create_query_app(query_runner=source)) as a,
          browser(router.create_query_app(query_runner=other)) as b):
        row = submit(a, query=text).json()
        tid = row["task_id"]
        path = "/stream/" + tid
        b.cookies.update(a.cookies)
        assert submit(b, row["session_id"], stream=False).status_code == 200
        queue = sse.get_sse_queue(tid)
        before = queue.qsize()
        stolen = b.get(path, params={"owner": tid}, headers={"X-Task-Owner": tid})
        assert stolen.status_code == 404 and stolen.json() == {"detail": "not_found"}
        assert sse.get_sse_queue(tid) is queue and queue.qsize() == before and not queue.subscribed
        result = _terminal(a, row, True)
        expected = legacy if source is None else source
        assert result["answer"] == (expected.answer if text == "ok" else "")
        assert result["status"] == ("completed" if text == "ok" else "failed")
        assert a.get(path).status_code == 404


def test_duplicate_owner_and_cross_instance_while_active(legacy, monkeypatch):
    """TEST-209 / SC-209 竞争中，只有同实例重复订阅得到冲突，别的实例不能探知订阅状态。"""
    entered, release = Event(), Event()
    original = router.sse_generator

    async def hold(*args):
        entered.set()
        assert await asyncio.to_thread(release.wait, 5)
        async for event in original(*args):
            yield event

    monkeypatch.setattr(router, "sse_generator", hold)
    with (browser(router.create_query_app(query_runner=legacy)) as a,
          browser(router.create_query_app(query_runner=legacy)) as b, ThreadPoolExecutor(1) as pool):
        data = submit(a).json()
        task = data["task_id"]
        path = "/stream/" + task
        b.cookies.update(a.cookies)
        queue = sse.get_sse_queue(task)
        size = queue.qsize()
        consuming = pool.submit(a.get, path)
        try:
            assert entered.wait(3) and queue.subscribed
            assert a.get(path).status_code == 409
            assert b.get(path).status_code == 404
            assert sse.get_sse_queue(task) is queue and queue.qsize() == size
        finally:
            release.set()
        final = events(consuming.result(timeout=5))[-1]
        assert final[0] == "final" and final[1]["answer"] == legacy.answer
        assert sse.get_sse_queue(task) is None


def test_shared_session_revoke_still_cancels_queued_result(legacy, monkeypatch):
    from knowledge.tools import chat_memory_utils
    monkeypatch.setattr(router, "clear_history", lambda _: 0)
    monkeypatch.setattr(router, "get_recent_messages", lambda *a, **kw: [])
    monkeypatch.setattr(chat_memory_utils, "clear_summary", lambda _: None)
    monkeypatch.setattr(chat_memory_utils, "clear_fragments", lambda _: None)
    with browser(router.create_query_app(query_runner=legacy)) as a, browser() as b:
        data = submit(a).json()
        tid, sid = data["task_id"], data["session_id"]
        b.cookies.update(a.cookies)
        assert sse.get_sse_queue(tid) is not None
        cleared = b.delete("/history/" + sid, headers={"If-Match": "1", "Idempotency-Key": "revoke"})
        assert cleared.status_code == 200 and sse.get_sse_queue(tid) is None
        assert a.get("/stream/" + tid).status_code == b.get("/stream/" + tid).status_code == 404
        assert submit(a, sid, stream=False).json()["generation"] == 2


def test_claim_checks_owner_identity_before_reserving():
    class Token:
        def __eq__(self, other):
            raise AssertionError("必须用身份匹配")

    task, owner = "test-instance-owner", Token()
    old = sse.create_sse_queue(task, owner=owner)
    try:
        for wrong in (None, Token()):
            with pytest.raises(HTTPException) as denied:
                sse.claim_queue(task, owner=wrong)
            assert denied.value.status_code == 404 and not old.subscribed
        assert sse.claim_queue(task, owner=owner) is old
        replacement = sse.create_sse_queue(task)
        sse.remove_sse_queue(task, old)
        with pytest.raises(HTTPException) as denied:
            sse.claim_queue(task, owner=owner)
        assert denied.value.status_code == 404 and sse.claim_queue(task) is replacement
    finally:
        sse.remove_sse_queue(task, sse.get_sse_queue(task))


@pytest.mark.parametrize("attempt", ["lookup", "unclaimed", "while_subscribed"])
def test_generator_cannot_bypass_instance_claim(attempt):
    """TEST-209 / SC-209 旧的无实例读取入口只服务默认队列，新实例必须交出已经认领的队列。"""
    class Request:
        async def is_disconnected(self):
            return False

    async def receive(instance):
        return [event async for event in sse.sse_generator(task, Request(), instance)]

    task, token = "test-owner-generator", object()
    queue = sse.create_sse_queue(task, owner=token)
    try:
        sse.push_sse_event(task, sse.SSEEvent.FINAL, {"answer": "synthetic"})
        if attempt == "while_subscribed":
            assert sse.claim_queue(task, owner=token) is queue
        assert asyncio.run(receive(queue if attempt == "unclaimed" else None)) == []
        assert queue.qsize() == 1 and sse.get_sse_queue(task) is queue
        if attempt != "while_subscribed":
            assert sse.claim_queue(task, owner=token) is queue
        frames = asyncio.run(receive(queue))
        assert len(frames) == 2 and "event: final" in frames[-1]
        assert sse.get_sse_queue(task) is None
    finally:
        sse.remove_sse_queue(task, queue)
