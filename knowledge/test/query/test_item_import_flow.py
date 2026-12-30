"""TEST-312 / SC-312 商品节点失败必须截断真实导入图，成功后再交接切片与主键。"""
from copy import deepcopy
import logging
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import numpy as np
import pytest


_PRIVATE = "SYNTH_PRIVATE"
_TITLE = _PRIVATE + "_readme"
_ITEM = _PRIVATE + "_D2"
_CONTENT = [f"# 参数{i}\n\n{_PRIVATE}_body_{i}" for i in range(4)]
_KEYS = [0, 2**53 + 1, -(2**63), 2**63 - 1]


def _vectors(texts):
    n = len(texts)
    csr = SimpleNamespace(shape=(n, 128), format="csr", indptr=np.arange(n + 1),
                          indices=np.arange(1, n + 1), data=np.ones(n, dtype=np.float32))
    return {"dense": np.eye(n, 1024, dtype=np.float32), "sparse": csr}


@pytest.fixture
def flow(isolated, monkeypatch):
    from knowledge.processor.import_process import main_graph
    from knowledge.processor.import_process.base import BaseNode
    from knowledge.processor.import_process.nodes import (
        bge_embedding, document_split_node, entry_node, import_milvus, item_name_recognition as item,
        knowledge_graph, md_img_node, pdf_to_md_node,
    )
    from knowledge.services import file_import_service
    from knowledge.utils import task_utils

    task = str(uuid4())
    config = SimpleNamespace(item_name_collection="synthetic_items", chunks_collection="synthetic_chunks",
                             milvus_url="http://synthetic.invalid", embedding_batch_size=2, item_model="offline",
                             item_name_chunk_k=3, max_content_length=1000, min_content_length=300,
                             overlap_sentences=1)
    for module in (item, document_split_node, bge_embedding, import_milvus):
        monkeypatch.setattr(module, "get_config", lambda: config)

    timeline = Mock()
    forwarded = []

    class StandIn(BaseNode):
        def process(self, state):
            if self.name == "entry_node":
                return {"is_md_read_enabled": True, "file_title": _TITLE}
            if self.name == "md_img_node":
                return {"md_content": "\n\n".join(_CONTENT)}
            if self.name == "knowledge_graph":
                timeline.graph()
                forwarded.append(deepcopy(state))
            return {}

    for module, name in (
        (entry_node, "EntryNode"), (pdf_to_md_node, "PdfToMdNode"),
        (md_img_node, "MarkDownImageNode"), (knowledge_graph, "KnowledgeGraphNode"),
    ):
        node = getattr(module, name)
        monkeypatch.setattr(module, name, type(name, (StandIn,), {"name": node.name}))

    llm, product, chunks = Mock(), Mock(), Mock()
    llm.invoke.return_value = SimpleNamespace(content=f'"{_ITEM}"')
    product.encode_documents.side_effect = chunks.encode_documents.side_effect = _vectors
    monkeypatch.setattr(item, "get_llm_client", lambda **kw: llm)
    monkeypatch.setattr(item, "get_bge_m3_model", lambda: product)
    monkeypatch.setattr(bge_embedding, "get_bge_m3_model", lambda: chunks)
    items = Mock(spec_set=["has_collection", "describe_collection", "insert"])
    items.has_collection.return_value = True
    items.describe_collection.return_value = dict(
        collection_name="synthetic_items", auto_id=True, enable_dynamic_field=False, fields=[
            dict(name="pk", type=21, auto_id=True, is_primary=True, params={"max_length": 100}),
            *(dict(name=k, type=21, params={"max_length": 65535}) for k in ("file_title", "item_name")),
            dict(name="dense_vector", type=101, params={"dim": 1024}),
            dict(name="sparse_vector", type=104, params={})])
    items.insert.return_value = {"insert_count": 1, "ids": ["123"]}
    store = Mock(spec_set=["has_collection", "insert"])
    store.has_collection.return_value = True
    store.insert.return_value = {"insert_count": len(_KEYS), "ids": _KEYS.copy()}
    for fn, label in ((llm.invoke, "recognize"), (product.encode_documents, "product"),
                      (items.describe_collection, "describe"), (items.insert, "save_item"),
                      (chunks.encode_documents, "chunks"), (store.insert, "save_chunks")):
        timeline.attach_mock(fn, label)
    monkeypatch.setattr(item, "get_milvus_client", lambda: items)
    monkeypatch.setattr(import_milvus, "get_milvus_client", lambda: store)
    monkeypatch.setattr(file_import_service, "import_graph", main_graph.create_import_graph())
    try:
        yield SimpleNamespace(task=task, config=config, llm=llm, product=product, chunks=chunks,
                              items=items, store=store, timeline=timeline, forwarded=forwarded)
    finally:
        task_utils.clear_task(task)


_START = ["entry_node", "Markdown图片处理", "文档切分"]
_RECOGNIZED = [*_START, "主体名称识别", "向量生成"]
_DONE = [*_RECOGNIZED, "导入向量数据库", "导入知识图谱"]
_FAILURES = {
    "wrong_file": [], "old_key": [],
    "empty": ["recognize"], "timeout": ["recognize"], "multiline": ["recognize"],
    "structured": ["recognize"], "disabled_empty": ["recognize"],
    "no_vector": ["recognize", "product"], "encoder": ["recognize", "product"],
    "unreachable": ["recognize", "product", "describe"], "wrong_schema": ["recognize", "product", "describe"],
    "bad_receipt": ["recognize", "product", "describe", "save_item"],
    "wrong_type": ["recognize", "product", "describe", "save_item"],
    "insert_timeout": ["recognize", "product", "describe", "save_item"],
}


def _run(flow, caplog, capsys, expected):
    from knowledge.services.file_import_service import FileImportService
    from knowledge.services.task_service import IMPORT_FAILURE_MESSAGE, TaskService
    from knowledge.utils import task_utils

    caplog.set_level(logging.INFO)
    caplog.set_level(logging.DEBUG, logger="import.item_name_recognition")
    tasks = TaskService()
    tasks.update_task_status = Mock(wraps=tasks.update_task_status)
    # 空 file_dir 使真实 DocumentSplitNode 只分块，不写切片备份。
    FileImportService("synthetic", tasks).run_upload_file_task(flow.task, "", "readme.md")
    info = tasks.get_task_info(flow.task)
    status, error = ("completed", "") if expected == _DONE else ("failed", IMPORT_FAILURE_MESSAGE)
    assert [c.args for c in tasks.update_task_status.call_args_list] == [
        (flow.task, "processing"), (flow.task, status)]
    assert info["status"] == status and info["done_list"] == expected and not info["answer"]
    assert info["error"] == task_utils.get_task_result(flow.task, "error") == error
    assert not info["running_list"] and not task_utils.get_running_task_list(flow.task)
    captured = capsys.readouterr()
    assert _PRIVATE not in str(info) + captured.out + captured.err + caplog.text
    return [name for name, *_ in flow.timeline.mock_calls]


@pytest.mark.parametrize("fault", _FAILURES)
def test_item_import_flow(flow, monkeypatch, caplog, capsys, fault):
    """最后一片在识别窗口外，混入旧主键或其他文件时也须阻断整批。"""
    from knowledge.processor.import_process.nodes.document_split_node import DocumentSplitNode

    if fault in ("wrong_file", "old_key"):
        def corrupt(self, state, sections):
            sections[-1].update({"file_title": "other"} if fault == "wrong_file" else {"chunk_id": "1"})
        monkeypatch.setattr(DocumentSplitNode, "_backup_chunks", corrupt)
    if fault == "disabled_empty":
        flow.config.item_name_collection = ""
    if fault in ("empty", "disabled_empty"):
        flow.llm.invoke.return_value.content = ""
    if fault == "timeout":
        flow.llm.invoke.side_effect = TimeoutError(_PRIVATE)
    if fault == "multiline":
        flow.llm.invoke.return_value.content = _ITEM + "\nD3"
    if fault == "structured":
        flow.llm.invoke.return_value.content = '{"item":"D2"}'
    if fault == "no_vector":
        flow.product.encode_documents.side_effect = lambda _: {}
    if fault == "encoder":
        flow.product.encode_documents.side_effect = RuntimeError(_PRIVATE)
    if fault == "unreachable":
        flow.items.describe_collection.side_effect = TimeoutError(_PRIVATE)
    if fault == "wrong_schema":
        flow.items.describe_collection.return_value["fields"][3]["params"]["dim"] = 128
    if fault == "bad_receipt":
        flow.items.insert.return_value["ids"] = []
    if fault == "wrong_type":
        flow.items.insert.return_value["ids"] = [123]
    if fault == "insert_timeout":
        flow.items.insert.side_effect = TimeoutError(_PRIVATE)
    assert _run(flow, caplog, capsys, _START) == _FAILURES[fault]
    assert not flow.chunks.mock_calls and not flow.store.mock_calls and not flow.forwarded


@pytest.mark.parametrize("mode", ["enabled", "disabled", "matches_title", "chunk_failure"])
def test_item_import_flow_confirmed(flow, caplog, capsys, mode):
    """即使切片写入后才发现回执损坏，已确认的商品也不能重传。"""
    name = _TITLE if mode == "matches_title" else _ITEM
    if mode == "matches_title":
        flow.llm.invoke.return_value.content = _TITLE
    if mode == "disabled":
        flow.config.item_name_collection = ""
    if mode == "chunk_failure":
        flow.store.insert.return_value["ids"].pop()
    trace = _run(flow, caplog, capsys, _RECOGNIZED if mode == "chunk_failure" else _DONE)
    expected = ["recognize"]
    if mode == "disabled":
        assert not flow.items.mock_calls and not flow.product.mock_calls
    else:
        expected.extend(["product", "describe", "save_item"])
        flow.product.encode_documents.assert_called_once_with([name])
        sent = flow.items.insert.call_args.kwargs
        assert sent["collection_name"] == "synthetic_items"
        row, = sent["data"]
        assert row["item_name"] == name and row["file_title"] == _TITLE
        assert len(row["dense_vector"]) == 1024 and row["sparse_vector"] == {1: 1.}
    prompt = flow.llm.invoke.call_args.args[0][-1].content
    assert all(c in prompt for c in _CONTENT[:3]) and _CONTENT[3] not in prompt
    texts = [t for batch in flow.chunks.encode_documents.call_args_list for t in batch.args[0]]
    assert texts == [name + "\n" + c for c in _CONTENT]
    rows = flow.store.insert.call_args.kwargs["data"]
    assert [r["content"] for r in rows] == _CONTENT
    assert all(r["item_name"] == name and r["file_title"] == _TITLE and "chunk_id" not in r for r in rows)
    expected.extend(["chunks", "chunks", "save_chunks"])
    if mode == "chunk_failure":
        assert not flow.forwarded
    else:
        expected.append("graph")
        graph, = flow.forwarded
        assert graph["item_name"] == name
        assert graph["chunks"] == [dict(r, chunk_id=str(k)) for r, k in zip(rows, _KEYS, strict=True)]
    assert trace == expected
