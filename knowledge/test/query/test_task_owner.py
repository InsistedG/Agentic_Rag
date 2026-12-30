"""TEST-215 / SC-215 同主体在多个应用上轮询、订阅、撤销和回收任务。"""
from unittest.mock import patch
from uuid import uuid4

import pytest

from knowledge.api import query_router
from knowledge.api.app import app as main
from knowledge.api.import_file_router import router as import_router
from knowledge.services.task_service import TaskService
from knowledge.test.query.test_query_delivery import browser, events, submit
from knowledge.test.query.test_query_runner_scope import Runner
from knowledge.utils import sse_util, task_utils as tasks


def host(runner):
    app = query_router.create_query_app(query_runner=runner)
    app.include_router(import_router)
    return app


@pytest.mark.parametrize("pair", ["shared", "distinct", "to_default", "from_default"])
@pytest.mark.parametrize("stream", [True, False])
def test_task_owner(controls, monkeypatch, pair, stream):
    """归属跟随任务，不依赖队列存在或运行器是否相同。外实例不能触碰结果。"""
    runner = Runner("本轮合成答案")
    monkeypatch.setattr(query_router, "query_app", runner)
    source = main if pair == "from_default" else host(runner)
    other = main if pair == "to_default" else host(Runner("其他") if pair == "distinct" else runner)
    with browser(source) as a, browser(other) as b:
        row = submit(a, stream=stream).json()
        tid = runner.calls[0]["task_id"]
        status, channel = "/status/" + tid, "/stream/" + tid
        b.cookies.update(a.cookies)
        queue = sse_util.get_sse_queue(tid)

        def check():
            with patch.object(TaskService, "get_task_info", wraps=TaskService().get_task_info) as read:
                for url in (status, channel):
                    rejected = b.get(url, params={"owner": tid}, headers={"X-Task-Owner": tid})
                    assert rejected.status_code == 404 and rejected.json() == {"detail": "not_found"}
                read.assert_not_called()
            progress = a.get(status)
            assert progress.status_code == 200 and progress.json()["answer"] == runner.answer
            assert "owner" not in progress.text

        check()
        if stream:
            assert tid == row["task_id"] and sse_util.get_sse_queue(tid) is queue and not queue.subscribed
            assert events(a.get(channel))[-1][1]["answer"] == runner.answer
            assert sse_util.get_sse_queue(tid) is None
            check()
        else:
            assert queue is None and row["answer"] == runner.answer
        tasks.reap_queries(now=float("inf"))
        assert tasks.query_session(tid) is None and not tasks.get_task_status(tid)
        assert a.get(status).status_code == b.get(status).status_code == 404


def test_task_owner_same_app_wrong_actor_and_generation(controls):
    candidate = host(Runner("不可公开"))
    with browser(candidate) as a, browser(candidate) as b:
        row = submit(a).json()
        status, channel = (path + row["task_id"] for path in ("/status/", "/stream/"))
        assert b.get(status).status_code == 401
        assert submit(b, stream=False).status_code == 200
        assert b.get(status).status_code == b.get(channel).status_code == 404
        assert a.get(status).status_code == 200
        controls.docs[row["session_id"]]["generation"] += 1
        assert a.get(status).status_code == a.get(channel).status_code == 404


@pytest.mark.parametrize("expiry", ["revoke", "reap"])
def test_task_owner_invalidated_during_read(controls, monkeypatch, expiry):
    with browser(host(Runner("过期答案"))) as client:
        row = submit(client).json()
        original = TaskService.get_task_info

        def expired(*args, **kwargs):
            snapshot = original(*args, **kwargs)
            if expiry == "revoke":
                controls.docs[row["session_id"]]["generation"] += 1
            else:
                tasks.reap_queries(now=float("inf"))
            return snapshot

        monkeypatch.setattr(TaskService, "get_task_info", expired)
        result = client.get("/status/" + row["task_id"])
        assert result.status_code == 404 and result.json() == {"detail": "not_found"}


def test_task_owner_legacy_domain_and_upload(controls, monkeypatch):
    monkeypatch.setattr(query_router, "query_app", Runner("默认图"))
    with browser(host(None)) as a, browser(main) as b, browser(host(Runner("候选"))) as candidate:
        row = submit(a).json()
        b.cookies.update(a.cookies)
        tid = row["task_id"]
        assert b.get("/status/" + tid).json()["answer"] == "默认图"
        assert events(b.get("/stream/" + tid))[-1][1]["answer"] == "默认图"
        assert a.get("/status/" + tid).json()["answer"] == "默认图"
        uid = str(uuid4())
        try:
            tasks.update_task_status(uid, "completed")
            tasks.set_task_result(uid, "answer", "不得携带查询结果")
            for client in (a, b, candidate):
                result = client.get("/status/" + uid)
                assert result.status_code == 200 and result.json()["answer"] == ""
        finally:
            tasks.clear_task(uid)
