"""TEST-290 / SC-290 导入任务对外只交付进度或固定终态，查询身份另行核验。"""
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from types import SimpleNamespace
from uuid import uuid4

import pytest

from knowledge.api.app import app
from knowledge.services import file_import_service
from knowledge.services.task_service import TaskService
from knowledge.test.query.test_query_delivery import browser
from knowledge.utils import task_utils as tasks


_MESSAGE = "导入失败，请先核对入库情况，避免重复导入"
_PRIVATE = "SYNTHETIC_PRIVATE"


@pytest.fixture
def task(isolated):
    tid = str(uuid4())
    try:
        yield tid
    finally:
        tasks.clear_task(tid)


def _status(client, tid):
    reply = client.get("/status/" + tid)
    assert reply.status_code == 200
    state = reply.json()
    assert state == TaskService().get_task_info(tid)
    return state


@pytest.mark.parametrize("status", ["processing", "failed", "completed"])
@pytest.mark.parametrize("stored", [None, "", _PRIVATE, _MESSAGE])
def test_import_status_projection(task, status, stored):
    """状态决定展示内容，包括旧记录遗留的运行项、错误和答案。"""
    tasks.add_done_task(task, "document_split")
    tasks.add_running_task(task, "bge_embedding")
    tasks.set_task_result(task, "answer", _PRIVATE)
    if stored is not None:
        tasks.set_task_result(task, "error", stored)
    tasks.update_task_status(task, status)
    with browser(app) as client:
        info = _status(client, task)
        assert info == dict(status=status, done_list=["文档切分"], answer="",
                            error=_MESSAGE if status == "failed" else "",
                            running_list=["向量生成"] if status == "processing" else [])
        assert client.get("/status/" + str(uuid4())).status_code == 404
        assert client.get("/status/invalid").status_code == 404


@pytest.mark.parametrize("fault", ["domain", "ordinary", "unprintable", "setup", "storage"])
@pytest.mark.parametrize("managed", [True, False])
def test_import_task_safe_failure(task, monkeypatch, capsys, caplog, managed, fault):
    """原始异常即使无法转成文本或本地明细不可写，也不能阻止可用的状态服务收尾。"""
    from knowledge.processor.import_process import base
    from knowledge.processor.import_process.exceptions import MilvusError

    class Unprintable(Exception):
        def __str__(self):
            raise RuntimeError(_PRIVATE)

    def fail(*args):
        if fault == "domain":
            raise MilvusError(_PRIVATE, node_name="import_milvus", cause=ValueError(_PRIVATE))
        if fault == "unprintable":
            raise Unprintable()
        raise RuntimeError(_PRIVATE)

    monkeypatch.setattr(file_import_service, "import_graph", SimpleNamespace(stream=fail))
    if fault == "setup":
        monkeypatch.setattr(base, "setup_logging", fail)
    if fault == "storage":
        monkeypatch.setattr(tasks, "set_task_result", fail)
    service = TaskService() if managed else None
    worker = file_import_service.FileImportService(base_dir="synthetic", task_service=service)
    worker.run_upload_file_task(task, "synthetic", "synthetic.md")
    captured = capsys.readouterr()
    assert _PRIVATE not in captured.out + captured.err + caplog.text
    assert _MESSAGE in captured.out
    if managed:
        with browser(app) as client:
            assert _status(client, task) == dict(status="failed", done_list=[], running_list=[],
                                                 answer="", error=_MESSAGE)
        if fault != "storage":
            assert tasks.get_task_result(task, "error") == _MESSAGE
    else:
        assert tasks.get_task_status(task) == ""


@pytest.mark.parametrize("position", ["before", "after"])
def test_import_failure_publication(task, monkeypatch, position):
    """按写入顺序在 failed 前后各暂停一次，另一个任务可独立完成，读取不阻塞。"""
    reached, release = Event(), Event()
    other = str(uuid4())
    service = TaskService()
    update = service.update_task_status

    def publish(tid, status):
        if tid != task or status != "failed":
            return update(tid, status)
        if position == "after":
            update(tid, status)
        reached.set()
        if not release.wait(10):
            raise TimeoutError("worker_stalled")
        if position == "before":
            update(tid, status)

    def stream(state):
        tid = state["task_id"]
        service.mark_node_done(tid, "document_split")
        yield {"document_split": {}}
        if tid == task:
            service.mark_node_running(tid, "import_milvus")
            raise RuntimeError(_PRIVATE)
        service.mark_node_done(tid, "bge_embedding")
        yield {"bge_embedding": {}}

    monkeypatch.setattr(service, "update_task_status", publish)
    monkeypatch.setattr(file_import_service, "import_graph", SimpleNamespace(stream=stream))
    worker = file_import_service.FileImportService(base_dir="synthetic", task_service=service)
    failed = dict(status="failed", done_list=["文档切分"], running_list=[], answer="", error=_MESSAGE)
    processing = dict(status="processing", done_list=["文档切分"], running_list=["导入向量数据库"],
                      answer="", error="")
    try:
        with browser(app) as client, ThreadPoolExecutor(max_workers=2) as pool:
            pending = pool.submit(worker.run_upload_file_task, task, "synthetic", "manual.pdf")
            try:
                assert reached.wait(5)
                assert tasks.get_task_result(task, "error") == _MESSAGE
                assert _status(client, task) == (failed if position == "after" else processing)
                pool.submit(worker.run_upload_file_task, other, "synthetic", "manual.md").result(timeout=5)
                successful = _status(client, other)
                assert successful == dict(status="completed", done_list=["文档切分", "向量生成"],
                                          running_list=[], answer="", error="")
            finally:
                release.set()
            pending.result(timeout=5)
            assert _status(client, task) == failed
            assert _status(client, other) == successful
    finally:
        tasks.clear_task(other)
