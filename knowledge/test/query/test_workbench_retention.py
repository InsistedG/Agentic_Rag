"""TEST-229 / SC-229 工作台交付正文，不给公共轮询缓存留副本。"""
import asyncio
from collections import defaultdict
from types import SimpleNamespace

import pytest

from knowledge.api import query_router
from knowledge.api.app import create_agent_app
from knowledge.test.query.test_query_delivery import browser, events, submit
from knowledge.test.query.test_query_runner_scope import Runner
from knowledge.test.query.test_task_owner import host
from knowledge.test.query.test_workbench_app import resources
from knowledge.utils import sse_util as sse, task_utils as tasks


@pytest.fixture
def workbench(resources, controls, monkeypatch):
    service, catalog, _ = resources
    runner = Runner("合成终态正文〔A1 · 原片 -9007199254740993〕")
    monkeypatch.setattr(service, "stream", runner.stream)
    return create_agent_app(service=service, public_catalog=catalog), runner


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("query", ["ok", "error", "partial", "empty", "failed"])
def test_workbench_retention_delivery(workbench, monkeypatch, stream, query):
    """TEST-229 / SC-229 检查首次写入，不能交付后才抹掉临时副本。"""
    app, runner = workbench
    writes = []

    class Cache(defaultdict):
        def __setitem__(self, key, value):
            writes.append((key, value.copy()))
            super().__setitem__(key, value)

    monkeypatch.setattr(tasks, "_tasks_result", Cache(dict))
    with browser(app) as client:
        response = client.post("/query", json={"query": query, "is_stream": stream, "retain_answer": True})
        assert response.status_code == 200
        row = response.json()
        task = runner.calls[0]["task_id"]
        success = query == "ok"
        expected = runner.answer if success else ""
        status = "completed" if success else "failed"
        code = "facts" if success else "failed"
        error = "" if success else "query_failed"
        if stream:
            assert row["task_id"] == task and "answer" not in row
            assert sse.get_sse_queue(task).finished
            frames = events(client.get("/stream/" + task))
            assert [name for name, _ in frames].count("final") == 1
            assert frames[-1][0] == "final" and runner.answer not in str(frames[:-1])
            row = frames[-1][1]
        assert row["answer"] == expected and row["status"] == status
        assert row["error"] == error and row["outcome"] == code
        assert sse.get_sse_queue(task) is None
        assert tasks.get_task_status(task) == status and tasks.get_task_result(task, "outcome") == code
        assert tasks.get_task_result(task, "error") == error
        assert tasks.get_task_result(task, "answer") == tasks.query_progress(task)["answer"] == ""
        assert runner.answer not in str(writes)


def _disconnect(app, task):
    async def disconnect():
        request = SimpleNamespace(is_disconnected=lambda: asyncio.sleep(0, result=True))
        claimed = sse.claim_queue(task, owner=app.state.query_owner)
        return [frame async for frame in sse.sse_generator(task, request, claimed)]

    frames = asyncio.run(disconnect())
    assert len(frames) == 1 and "event: ready" in frames[0]
    assert sse.get_sse_queue(task) is None


def test_workbench_retention_late_final(workbench, monkeypatch):
    """TEST-229 / SC-229 工作线程在订阅断开之后才拿到正文，不能重建队列或公开缓存。"""
    app, runner = workbench
    finish = query_router.finish_query

    def after_disconnect(task, answer, *args, **kwargs):
        assert answer == runner.answer and not sse.get_sse_queue(task).finished
        _disconnect(app, task)
        return finish(task, answer, *args, **kwargs)

    monkeypatch.setattr(query_router, "finish_query", after_disconnect)
    with browser(app) as client:
        task = submit(client).json()["task_id"]
        assert sse.get_sse_queue(task) is None and client.get("/stream/" + task).status_code == 404
        assert tasks.get_task_status(task) == "completed" and tasks.query_progress(task)["answer"] == ""


@pytest.mark.parametrize("action", ["consume", "disconnect", "expire"])
def test_workbench_retention_queue(workbench, action):
    """TEST-229 / SC-229 越权不消费，订阅断开或未订阅到期也没有轮询回退。"""
    app, runner = workbench
    with browser(app) as client, browser(app) as other:
        task = submit(client).json()["task_id"]
        path = "/stream/" + task
        queue = sse.get_sse_queue(task)
        assert queue.finished and not queue.subscribed
        assert submit(other, stream=False).status_code == 200
        assert other.get(path).status_code == 404 and not queue.subscribed
        cached = tasks.query_progress(task)["answer"]
        if action == "consume":
            assert events(client.get(path))[-1][1]["answer"] == runner.answer
        elif action == "disconnect":
            _disconnect(app, task)
        else:
            deadline = tasks._expires[task]
            tasks.reap_queries(now=deadline - 1)
            assert sse.get_sse_queue(task) is queue
            tasks.reap_queries(now=deadline)
            assert tasks.query_session(task) is None and not tasks.get_task_status(task)
            assert task not in tasks._tasks_result
        assert sse.get_sse_queue(task) is None and client.get(path).status_code == 404
        assert cached == tasks.query_progress(task)["answer"] == ""


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("explicit", [False, True])
def test_workbench_retention_legacy(controls, monkeypatch, stream, explicit):
    """TEST-229 / SC-229 旧站与显式查询工厂仍能在交付前后轮询原终态。"""
    runner = Runner("原查询可轮询的合成正文")
    monkeypatch.setattr(query_router, "query_app", runner)
    with browser(host(runner if explicit else None)) as client:
        row = client.post("/query", json={"query": "ok", "is_stream": stream, "retain_answer": False}).json()
        task = runner.calls[0]["task_id"]
        status = "/status/" + task
        assert client.get(status).json()["answer"] == runner.answer
        if stream:
            row = events(client.get("/stream/" + task))[-1][1]
        assert row["answer"] == client.get(status).json()["answer"] == runner.answer
        assert tasks.query_progress(task)["answer"] == runner.answer
