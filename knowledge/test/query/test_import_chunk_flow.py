"""TEST-287 / SC-287 在真实导入图和后台任务中核对切片回执与后继边界。"""
from copy import deepcopy
import logging
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest


_PRIVATE = "SYNTH_PRIVATE"
_IDS = [2**63 - 1, "0", -(2**63)]


def _chunks():
    """合成 BGE 输出。每行含全部标量、1024 维稠密向量和非空稀疏向量。"""
    return [dict(content=f"{_PRIVATE}_content_{i}", title=f"第{i}节", parent_title="合成手册",
                 part=i, item_name="S1", file_title="synthetic",
                 dense_vector=[0.] * i + [1.] + [0.] * (1023 - i), sparse_vector={100 + i: 1.})
            for i in range(3)]


@pytest.fixture
def flow(isolated, monkeypatch):
    from knowledge.processor.import_process import main_graph
    from knowledge.processor.import_process.base import BaseNode
    from knowledge.processor.import_process.nodes import (
        bge_embedding, entry_node, import_milvus, item_name_recognition, knowledge_graph,
        md_img_node, pdf_to_md_node,
    )
    from knowledge.services import file_import_service
    from knowledge.utils import task_utils

    task = str(uuid4())
    chunks, forwarded, visited, inserted = _chunks(), [], [], []
    client = Mock(spec_set=["has_collection", "insert"])
    client.has_collection.return_value = True
    receipt = {"insert_count": len(chunks), "ids": _IDS.copy()}

    def insert(*, collection_name, data):
        inserted.append((collection_name, deepcopy(data)))
        if isinstance(client.insert.return_value, Exception):
            raise client.insert.return_value
        return receipt

    client.insert.side_effect = insert
    monkeypatch.setattr(import_milvus.get_config(), "chunks_collection", "synthetic_chunks")
    monkeypatch.setattr(import_milvus, "get_milvus_client", lambda: client)

    class StandIn(BaseNode):
        def process(self, state):
            visited.append(self.name)
            if self.name == "entry_node":
                pdf = state["import_file_path"].endswith(".pdf")
                return {"is_pdf_read_enabled": pdf, "is_md_read_enabled": not pdf}
            if self.name == "bge_embedding":
                return {"chunks": chunks, "item_name": "S1", "file_title": "synthetic"}
            if self.name == "knowledge_graph":
                forwarded.append(deepcopy(state["chunks"]))
            return {}

    # 替换构造入口后再按原拓扑编译，原图谱节点和文件处理方法均不执行。
    for module, name in (
        (entry_node, "EntryNode"), (pdf_to_md_node, "PdfToMdNode"),
        (md_img_node, "MarkDownImageNode"), (main_graph, "DocumentSplitNode"),
        (item_name_recognition, "ItemNameRecognitionNode"), (bge_embedding, "BgeEmbeddingNode"),
        (knowledge_graph, "KnowledgeGraphNode"),
    ):
        node = getattr(module, name)
        monkeypatch.setattr(module, name, type(name, (StandIn,), {"name": node.name}))
    graph = main_graph.create_import_graph()
    monkeypatch.setattr(file_import_service, "import_graph", graph)
    try:
        yield SimpleNamespace(graph=graph, task=task, client=client, chunks=chunks, receipt=receipt,
                              forwarded=forwarded, visited=visited, inserted=inserted)
    finally:
        task_utils.clear_task(task)


@pytest.mark.parametrize("path", ["synthetic.md", "synthetic.pdf"])
@pytest.mark.parametrize("mode", ["graph", "background"])
@pytest.mark.parametrize("fault", ["ok", "count", "short", "duplicate", "bad_id", "insert_error"])
def test_import_chunk_flow(flow, caplog, capsys, path, mode, fault):
    """计数或主键可疑、SDK 异常时，不执行图谱、不重试、不交付底层错误。"""
    from knowledge.processor.import_process.exceptions import MilvusError
    from knowledge.processor.import_process.state import create_default_state
    from knowledge.services.file_import_service import FileImportService
    from knowledge.services.task_service import TaskService

    caplog.set_level(logging.INFO, logger="import.import_milvus")
    if fault == "count":
        flow.receipt["insert_count"] -= 1
    if fault == "short":
        flow.receipt["ids"].pop()
    if fault == "duplicate":
        flow.receipt["ids"][-1] = str(_IDS[0])
    if fault == "bad_id":
        flow.receipt["ids"][-1] = _PRIVATE + "_id"
    if fault == "insert_error":
        flow.client.insert.return_value = RuntimeError(_PRIVATE + "_client_error")

    ok = fault == "ok"
    expected = [dict(row, chunk_id=str(cid)) for row, cid in zip(_chunks(), _IDS, strict=True)]
    public = ""
    if mode == "graph":
        state = create_default_state(task_id=flow.task, import_file_path=path, file_dir="synthetic")
        if ok:
            assert flow.graph.invoke(state)["chunks"] == expected
        else:
            with pytest.raises(MilvusError) as caught:
                flow.graph.invoke(state)
            public = str(caught.value)
    else:
        tasks = TaskService()
        tasks.update_task_status = Mock(wraps=tasks.update_task_status)
        service = FileImportService(base_dir="synthetic", task_service=tasks)
        service.run_upload_file_task(flow.task, "synthetic", path)
        info = tasks.get_task_info(flow.task)
        public = str(info)
        status = "completed" if ok else "failed"
        assert [c.args for c in tasks.update_task_status.call_args_list] == [
            (flow.task, "processing"), (flow.task, status)]
        assert info["status"] == status and not info["answer"]
        assert bool(info["error"]) == (not ok)
        assert ("导入向量数据库" in info["done_list"]) == ok
        assert ("导入知识图谱" in info["done_list"]) == ok

    assert flow.client.insert.call_count == 1
    assert flow.inserted == [("synthetic_chunks", _chunks())]
    assert flow.visited == [
        "entry_node", *(["pdf_to_md_node"] if path.endswith(".pdf") else []),
        "md_img_node", "document_split", "item_name_recognition", "bge_embedding",
        *(["knowledge_graph"] if ok else []),
    ]
    assert flow.forwarded == ([expected] if ok else [])
    if not ok:
        assert flow.chunks == _chunks()
    captured = capsys.readouterr()
    assert _PRIVATE not in public + caplog.text + captured.out + captured.err
