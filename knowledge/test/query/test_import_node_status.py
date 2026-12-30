"""TEST-289 / SC-289 用进程内任务表核对导入节点的开始、完成与异常收尾。"""
import asyncio
import logging
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest

from knowledge.processor.import_process.exceptions import ImportProcessError, MilvusError
from knowledge.utils import task_utils as tasks


@pytest.fixture
def execution(isolated, monkeypatch):
    from knowledge.processor.import_process.base import BaseNode

    class Node(BaseNode):
        name = "import_milvus"

        def process(self, state):
            if state.get("task_id"):
                assert tasks.get_running_task_list(state["task_id"]) == ["其他节点", "导入向量数据库"]
            if "fault" in state:
                raise state["fault"]
            return state

    task, other = str(uuid4()), str(uuid4())
    tasks.add_running_task(task, "其他节点")
    tasks.add_done_task(task, "bge_embedding")
    tasks.add_running_task(other, Node.name)
    remove = Mock(wraps=tasks.remove_running_task)
    monkeypatch.setattr(tasks, "remove_running_task", remove)
    try:
        yield Node(config=SimpleNamespace()), task, remove
        assert tasks.get_running_task_list(other) == ["导入向量数据库"]
        assert not tasks.get_done_task_list(other)
    finally:
        tasks.clear_task(task)
        tasks.clear_task(other)


@pytest.mark.parametrize("kind", ["domain", "other", "cancel"])
def test_import_node_status_failure(execution, caplog, kind):
    """TEST-289 / SC-289 失败或取消只撤销当前标记，保留已完成项和另一个任务。"""
    node, task, remove = execution
    fault = {"domain": MilvusError("SYNTH_PRIVATE", node_name=node.name),
             "other": RuntimeError("SYNTH_PRIVATE"), "cancel": asyncio.CancelledError()}[kind]
    caplog.set_level(logging.INFO, logger=node.logger.name)
    with pytest.raises(asyncio.CancelledError if kind == "cancel" else ImportProcessError) as caught:
        node({"task_id": task, "fault": fault})
    if kind == "other":
        assert caught.value.cause is fault and caught.value.node_name == node.name
        assert all("SYNTH_PRIVATE" not in text for text in caught.value.args)
    else:
        assert caught.value is fault
    assert tasks.get_running_task_list(task) == ["其他节点"]
    assert tasks.get_done_task_list(task) == ["向量生成"]
    remove.assert_called_once_with(task, node.name)
    assert "SYNTH_PRIVATE" not in caplog.text


def test_import_node_status_success(execution):
    """TEST-289 / SC-289 成功只走原有的完成登记，不重复清理。"""
    node, task, remove = execution
    state = {"task_id": task}
    assert node(state) is state
    assert tasks.get_running_task_list(task) == ["其他节点"]
    assert tasks.get_done_task_list(task) == ["向量生成", "导入向量数据库"]
    remove.assert_not_called()


def test_import_node_status_previous_done(execution):
    """TEST-289 / SC-289 同一节点再次执行失败也不能删除已完成记录。"""
    node, task, remove = execution
    node({"task_id": task})
    done = tasks.get_done_task_list(task)
    with pytest.raises(MilvusError):
        node({"task_id": task, "fault": MilvusError("SYNTH_PRIVATE")})
    assert tasks.get_done_task_list(task) == done == ["向量生成", "导入向量数据库"]
    assert tasks.get_running_task_list(task) == ["其他节点"]
    remove.assert_called_once_with(task, node.name)


@pytest.mark.parametrize("tracked", [True, False])
def test_import_node_status_no_format(execution, tracked, caplog):
    """TEST-289 / SC-289 即使底层异常无法格式化，也须按原类型契约传播。"""
    node, task, remove = execution
    formatted = []

    class Unprintable(Exception):
        def __str__(self):
            formatted.append(True)
            raise RuntimeError("format_failed")

    fault = Unprintable()
    with pytest.raises(ImportProcessError) as caught:
        node({"task_id": task if tracked else "", "fault": fault})
    assert caught.value.cause is fault and not formatted
    assert "format_failed" not in caplog.text
    assert tasks.get_running_task_list(task) == ["其他节点"]
    if tracked:
        remove.assert_called_once_with(task, node.name)
    else:
        remove.assert_not_called()
