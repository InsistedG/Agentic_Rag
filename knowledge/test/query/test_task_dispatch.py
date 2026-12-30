"""TEST-216 / SC-216 验证提交失败、请求取消和后台线程交接之间的边界。"""
import asyncio
from threading import Event

import httpx
import pytest

from knowledge.api import query_router as router
from knowledge.api.app import app as main
from knowledge.test.query.test_query_delivery import browser, events, submit
from knowledge.test.query.test_query_runner_scope import Runner
from knowledge.utils import sse_util as sse, task_utils as tasks


def _client(app, cookies):
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), cookies=cookies,
                             base_url="https://testserver", headers={"Origin": "https://testserver"})


def _post(client, sid, stream=True):
    return client.post("/query", json={"query": "提交", "session_id": sid, "is_stream": stream})


def _released(task):
    assert tasks.query_session(task) is None and not tasks.get_task_status(task)
    assert sse.get_sse_queue(task) is None and task not in tasks._expires


@pytest.mark.parametrize("candidate", [True, False])
@pytest.mark.parametrize("fault", ["queue", "after_queue", "schedule", "before_worker",
                                   "http.response.start", "http.response.body", "cancel"])
def test_task_dispatch_fault(controls, monkeypatch, candidate, fault):
    """在 ASGI 发送、建队列或调度前后中断。旧结果可订阅，当前占用解除，下一问只执行一次。"""
    runner = Runner("已完成")
    monkeypatch.setattr(router, "query_app", runner)
    app = router.create_query_app(query_runner=runner) if candidate else main
    with browser(app) as c:
        old = submit(c).json()
        sid = old["session_id"]
        queue = sse.get_sse_queue(old["task_id"])
        issued = []
        original = router.create_sse_queue

        def create(task, **options):
            issued.append(task)
            if fault == "queue":
                raise BrokenPipeError()
            instance = original(task, **options)
            if fault == "after_queue":
                raise BrokenPipeError()
            return instance

        def schedule(*args, **kwargs):
            raise BrokenPipeError()

        async def transport(scope, receive, send):
            async def emit(msg):
                if msg["type"] == fault:
                    raise BrokenPipeError()
                if fault == "cancel" and msg["type"] == "http.response.body":
                    asyncio.current_task().cancel()
                    await asyncio.sleep(0)
                await send(msg)
            await app(scope, receive, emit)

        async def interrupt():
            async with _client(transport, c.cookies) as http:
                with pytest.raises(asyncio.CancelledError if fault == "cancel" else BrokenPipeError):
                    await _post(http, sid)

        with monkeypatch.context() as p:
            p.setattr(router, "create_sse_queue", create)
            if fault in ("schedule", "before_worker"):
                method = "add_task" if fault == "schedule" else "__call__"
                p.setattr(router.BackgroundTasks, method, schedule)
            asyncio.run(interrupt())

        task, = issued
        assert len(runner.calls) == 1
        _released(task)
        assert sse.get_sse_queue(old["task_id"]) is queue
        assert events(c.get("/stream/" + old["task_id"]))[-1][1]["answer"] == runner.answer
        assert submit(c, sid, stream=False).json()["answer"] == runner.answer
        assert len(runner.calls) == 2


def test_task_dispatch_late_callback_and_replaced_queue(controls, monkeypatch):
    """调度方收下回调后失败。迟到回调不能启动，释放只能针对本次队列实例。"""
    runner = Runner("本轮")
    delayed = []
    original = router.create_sse_queue
    issued = []

    def create(task, **kwargs):
        issued.append(task)
        return original(task, **kwargs)

    def schedule(self, func, *args, **kwargs):
        delayed.append(lambda: func(*args, **kwargs))
        sse.create_sse_queue(issued[0])
        raise BrokenPipeError()

    with browser(router.create_query_app(query_runner=runner)) as c:
        sid = submit(c, stream=False).json()["session_id"]
        with monkeypatch.context() as p, pytest.raises(BrokenPipeError):
            p.setattr(router, "create_sse_queue", create)
            p.setattr(router.BackgroundTasks, "add_task", schedule)
            submit(c, sid)
        task, = issued
        fresh = sse.get_sse_queue(task)
        try:
            assert fresh is not None and fresh.owner is None
            delayed[0]()
            assert len(runner.calls) == 1 and not fresh.qsize()
            assert tasks.query_session(task) is None and not tasks.get_task_status(task)
            assert submit(c, sid, stream=False).status_code == 200
        finally:
            sse.remove_sse_queue(task, fresh)


@pytest.mark.parametrize("stream", [True, False])
def test_task_dispatch_cancel_after_start(controls, monkeypatch, stream):
    """真实工作线程启动后请求被取消。原任务继续独占会话，清理和重试都不能抢占。"""
    entered, release, finished = Event(), Event(), Event()
    runner = Runner("正常终态")
    app = router.create_query_app(query_runner=runner)
    original = runner.stream
    finish = router.release_query

    def hold(state):
        entered.set()
        assert release.wait(6)
        yield from original(state)

    def notify(task):
        finish(task)
        finished.set()

    with browser(app) as c:
        sid = submit(c, stream=False).json()["session_id"]
        monkeypatch.setattr(router, "release_query", notify)
        monkeypatch.setattr(runner, "stream", hold)

        async def interrupt():
            async with _client(app, c.cookies) as http:
                job = asyncio.create_task(_post(http, sid, stream))
                try:
                    assert await asyncio.to_thread(entered.wait, 3)
                    tid = tasks._in_flight[sid]
                    instance = sse.get_sse_queue(tid)
                    job.cancel()
                    with pytest.raises(asyncio.CancelledError):
                        await asyncio.wait_for(job, 2)
                    assert (await _post(http, sid)).status_code == 409
                    assert tasks.get_task_status(tid) == "processing"
                    assert tasks.query_session(tid).sid == sid
                    assert sse.get_sse_queue(tid) is instance
                finally:
                    release.set()
                assert await asyncio.to_thread(finished.wait, 3)
                return tid

        task = asyncio.run(interrupt())
        assert len(runner.calls) == 2 and tasks.get_task_status(task) == "completed"
        if stream:
            assert events(c.get("/stream/" + task))[-1][1]["answer"] == runner.answer
        assert submit(c, sid, stream=False).status_code == 200 and len(runner.calls) == 3


def test_task_dispatch_reaper_start_failed(controls, monkeypatch):
    """首次登记的回收线程不能启动时，登记必须撤回，下一次能重新调度。"""
    started = []

    class Timer:
        def __init__(self, delay, callback):
            pass

        def start(self):
            started.append(self)
            if len(started) == 1:
                raise RuntimeError("timer unavailable")

    runner = Runner("已恢复")
    with browser(router.create_query_app(query_runner=runner)) as c:
        sid = submit(c, stream=False).json()["session_id"]
        monkeypatch.setattr(tasks, "_reaper", None)
        monkeypatch.setattr(tasks, "Timer", Timer)
        with pytest.raises(RuntimeError, match="timer unavailable"):
            submit(c, sid)
        assert sid not in tasks._in_flight and tasks._reaper is None
        assert submit(c, sid, stream=False).json()["answer"] == runner.answer
        assert len(started) == 2 and tasks._reaper is started[-1]


def test_task_dispatch_cancel_during_setup(controls, monkeypatch):
    """建队列时请求被撤销，事件循环仍可退出。线程恢复时清掉尚未交接的任务。"""
    entered, release, blocked = Event(), Event(), Event()
    created = []
    runner = Runner("未重跑")
    app = router.create_query_app(query_runner=runner)
    original = router.create_sse_queue

    def hold(task, **options):
        created.append(task)
        entered.set()
        if not release.wait(3):
            blocked.set()
        return original(task, **options)

    with browser(app) as c:
        sid = submit(c, stream=False).json()["session_id"]
        monkeypatch.setattr(router, "create_sse_queue", hold)

        async def interrupt():
            async with _client(app, c.cookies) as http:
                job = asyncio.create_task(_post(http, sid))
                try:
                    assert await asyncio.to_thread(entered.wait, 3)
                    job.cancel()
                    with pytest.raises(asyncio.CancelledError):
                        await job
                finally:
                    release.set()
                async with asyncio.timeout(3):
                    while sid in tasks._in_flight:
                        await asyncio.sleep(0.01)

        asyncio.run(interrupt())
        assert not blocked.is_set() and len(runner.calls) == 1
        _released(created[0])
        assert submit(c, sid, stream=False).status_code == 200
