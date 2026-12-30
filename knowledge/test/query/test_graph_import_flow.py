"""TEST-304 / SC-304 保留真实导入图、切片回执、图谱节点和两个 writer。"""
import json
import logging
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock
from uuid import uuid4

import numpy as np
import pytest

from knowledge.test.query.test_import_chunk_flow import _IDS, _PRIVATE, _chunks


@pytest.fixture
def flow(isolated, monkeypatch):
    from knowledge.processor.import_process import main_graph
    from knowledge.processor.import_process.base import BaseNode
    from knowledge.processor.import_process.nodes import (
        bge_embedding, entry_node, import_milvus, item_name_recognition, knowledge_graph,
        md_img_node, pdf_to_md_node,
    )
    from knowledge.processor.import_process.nodes.writers import milvus_entity_writer
    from knowledge.services import file_import_service
    from knowledge.tools import neo4j_utils
    from knowledge.utils import task_utils

    task = str(uuid4())
    chunks = _chunks()
    item = _PRIVATE + "_item"
    for row in chunks:
        row["item_name"] = item

    class StandIn(BaseNode):
        def process(self, state):
            if self.name == "entry_node":
                return {"is_pdf_read_enabled": False, "is_md_read_enabled": True}
            if self.name == "bge_embedding":
                return {"chunks": chunks, "item_name": item, "file_title": "synthetic"}
            return {}

    for module, name in (
        (entry_node, "EntryNode"), (pdf_to_md_node, "PdfToMdNode"),
        (md_img_node, "MarkDownImageNode"), (main_graph, "DocumentSplitNode"),
        (item_name_recognition, "ItemNameRecognitionNode"), (bge_embedding, "BgeEmbeddingNode"),
    ):
        node = getattr(module, name)
        monkeypatch.setattr(module, name, type(name, (StandIn,), {"name": node.name}))

    config = import_milvus.get_config()
    monkeypatch.setattr(config, "chunks_collection", "synthetic_chunks")
    monkeypatch.setattr(config, "entity_name_collection", "synthetic_entities")
    monkeypatch.setattr(config, "neo4j_database", "synthetic_graph")
    store = Mock(spec_set=["has_collection", "insert"])
    store.has_collection.return_value = True
    store.insert.return_value = {"insert_count": 3, "ids": _IDS.copy()}
    monkeypatch.setattr(import_milvus, "get_milvus_client", lambda: store)
    entities = Mock(spec_set=["has_collection", "load_collection", "describe_collection", "delete", "insert"])
    entities.has_collection.return_value = True
    monkeypatch.setattr(knowledge_graph, "get_milvus_client", lambda: entities)
    driver, session, tx = MagicMock(), MagicMock(), MagicMock()
    driver.session.return_value.__enter__.return_value = session
    monkeypatch.setattr(neo4j_utils, "get_neo4j_driver", lambda: driver)
    model, encoder = Mock(), Mock()
    monkeypatch.setattr(knowledge_graph, "get_llm_client", lambda **kw: model)
    monkeypatch.setattr(knowledge_graph, "time", SimpleNamespace(sleep=lambda _: None))
    monkeypatch.setattr(milvus_entity_writer, "get_bge_m3_model", lambda: encoder)
    monkeypatch.setattr(file_import_service, "import_graph", main_graph.create_import_graph())
    try:
        yield SimpleNamespace(task=task, store=store, entities=entities, model=model, encoder=encoder,
                              driver=driver, session=session, tx=tx, item=item)
    finally:
        task_utils.clear_task(task)


_PREPARATION = {"bad_final_json": "extract_2", "llm_timeout": "extract_2", "no_entities": "extract_2",
                "bad_vector": "encode_P2", "encoder_timeout": "encode_P2",
                "load_entities": "load_entities", "probe_neo": "probe_neo", "driver": "driver",
                "wrong_schema": "describe", "describe": "describe"}
_IDS_AS_TEXT = list(map(str, _IDS))


def _simulate(flow, fault):
    """每个事件只记录步骤和序号。故障均发生在实际调用点，异常含合成私密标记。"""
    from knowledge.processor.import_process.nodes.writers import Neo4jGraphWriter

    events = []

    def record(event):
        events.append(event)
        if fault == event:
            raise TimeoutError(_PRIVATE + "_transport")

    def invoke(messages):
        i = int(messages[-1].content.rsplit("_", 1)[1])
        events.append(f"extract_{i}")
        if i == 2 and fault == "bad_final_json":
            return SimpleNamespace(content="invalid_" + _PRIVATE)
        if i == 2 and fault == "llm_timeout":
            raise TimeoutError(_PRIVATE + "_model")
        empty = fault == "no_entities" or fault == "one_empty" and i == 1
        entities = [] if empty else [{"name": f"P{i}", "label": "Part", "description": _PRIVATE}]
        return SimpleNamespace(content=json.dumps({"entities": entities, "relations": []}))

    def encode(names):
        name, = names
        events.append("encode_" + name)
        if name == "P2" and fault == "encoder_timeout":
            raise TimeoutError(_PRIVATE + "_encoder")
        size = 1023 if name == "P2" and fault == "bad_vector" else 1024
        csr = SimpleNamespace(shape=(1, 200), format="csr", indptr=np.array([0, 1]),
                              indices=np.array([101]), data=np.array([1.]))
        return {"dense": [np.ones(size, dtype=np.float32)], "sparse": csr}

    def insert(*, collection_name, data):
        row, = data
        i = _IDS_AS_TEXT.index(row["source_chunk_id"])
        record(f"insert_{i}")
        if i == 1 and fault == "short_receipt":
            return {"insert_count": 1, "ids": []}
        if i == 1 and fault == "duplicate_receipt":
            return {"insert_count": 1, "ids": [str(2**62)]}
        return {"insert_count": 1, "ids": [2**62 + i]}

    def run(statement, **kw):
        if statement == Neo4jGraphWriter.CYPHER_CLEAR_ITEM:
            record("clear_neo")
        elif statement == Neo4jGraphWriter.CYPHER_MERGE_CHUNK:
            record("chunk_" + str(_IDS_AS_TEXT.index(kw["chunk_id"])))
        else:
            events.append("link")
        return Mock()

    def execute_write(fn, *args, **kw):
        result = fn(flow.tx, *args, **kw)
        record("commit")
        return result

    def describe(collection_name):
        record("describe")
        assert collection_name == "synthetic_entities"
        return dict(collection_name=collection_name, auto_id=True, enable_dynamic_field=True, fields=[
            dict(name="pk", type=5, auto_id=True, is_primary=True, params={}),
            dict(name="dense_vector", type=101, params={"dim": 128 if fault == "wrong_schema" else 1024}),
            dict(name="sparse_vector", type=104, params={}),
            *(dict(name=k, type=21, params={"max_length": 65535})
              for k in ("entity_name", "context", "item_name", "source_chunk_id"))])

    flow.model.invoke.side_effect = invoke
    flow.encoder.encode_documents.side_effect = encode
    flow.entities.load_collection.side_effect = lambda *a, **kw: record("load_entities")
    flow.entities.describe_collection.side_effect = describe
    flow.entities.delete.side_effect = lambda **kw: record("clear_entities") or {"delete_count": 1}
    flow.entities.insert.side_effect = insert
    flow.session.run.return_value.consume.side_effect = lambda: record("probe_neo")
    flow.session.execute_write.side_effect = execute_write
    flow.tx.run.side_effect = run
    if fault == "driver":
        from neo4j.exceptions import ServiceUnavailable

        def unavailable(*, database):
            events.append("driver")
            raise ServiceUnavailable("neo4j://synthetic.invalid:17687/" + _PRIVATE)

        flow.driver.session.side_effect = unavailable
    return events


@pytest.mark.parametrize("fault", [
    "ok", "one_empty", *sorted(_PREPARATION), "clear_entities", "insert_0", "insert_1",
    "short_receipt", "duplicate_receipt", "clear_neo", "chunk_1", "commit",
])
def test_graph_import_flow(flow, caplog, capsys, fault):
    from knowledge.services.file_import_service import FileImportService
    from knowledge.services.task_service import IMPORT_FAILURE_MESSAGE, TaskService
    from knowledge.utils import task_utils

    caplog.set_level(logging.INFO)
    for logger in ("import.knowledge_graph", "MilvusEntityWriter", "Neo4jGraphWriter"):
        caplog.set_level(logging.DEBUG, logger=logger)
    events = _simulate(flow, fault)
    tasks = TaskService()
    tasks.update_task_status = Mock(wraps=tasks.update_task_status)
    FileImportService("synthetic", tasks).run_upload_file_task(flow.task, "synthetic", "synthetic.md")
    assert flow.store.insert.call_count == 1
    assert flow.store.insert.call_args.kwargs["collection_name"] == "synthetic_chunks"
    if fault in _PREPARATION:
        assert not flow.entities.delete.called and not flow.session.execute_write.called
        assert not flow.entities.insert.called
    ok = fault in ("ok", "one_empty")
    status = "completed" if ok else "failed"
    info = tasks.get_task_info(flow.task)
    assert [c.args for c in tasks.update_task_status.call_args_list] == [
        (flow.task, "processing"), (flow.task, status)]
    assert info["status"] == status and not info["answer"]
    assert info["error"] == task_utils.get_task_result(flow.task, "error") == ("" if ok else IMPORT_FAILURE_MESSAGE)
    assert not task_utils.get_running_task_list(flow.task)
    assert "导入向量数据库" in info["done_list"]
    assert ("导入知识图谱" in info["done_list"]) == ok
    captured = capsys.readouterr()
    assert _PRIVATE not in str(info) + caplog.text + captured.out + captured.err

    if fault in _PREPARATION:
        assert _PREPARATION[fault] in events
        if fault == "llm_timeout":
            assert events.count("extract_2") == 3
        if fault == "driver":
            flow.driver.session.assert_called_once_with(database="synthetic_graph")
        return
    flow.entities.delete.assert_called_once_with(collection_name="synthetic_entities",
                                                 filter="item_name == {item}", filter_params={"item": flow.item})
    flow.session.run.assert_called_once_with("RETURN 1")
    prior = events[:events.index("clear_entities")]
    indices = [0, 2] if fault == "one_empty" else [0, 1, 2]
    assert sorted(prior) == sorted(["extract_0", "extract_1", "extract_2", "load_entities", "probe_neo", "describe",
                                    *(f"encode_P{i}" for i in indices)])
    writes = ["clear_entities", *(f"insert_{i}" for i in indices), "clear_neo"]
    for i in indices:
        writes.extend([f"chunk_{i}", "link", "link"])
    writes.append("commit")
    if not ok:
        stop = "insert_1" if fault in ("short_receipt", "duplicate_receipt") else fault
        writes = writes[:writes.index(stop) + 1]
    assert events[len(prior):] == writes
    assert flow.session.execute_write.call_count == int("clear_neo" in writes)
    for call in flow.tx.run.call_args_list:
        assert call.kwargs["item_name"] == flow.item
    for call in flow.entities.insert.call_args_list:
        assert call.kwargs["collection_name"] == "synthetic_entities"
        row, = call.kwargs["data"]
        i = _IDS_AS_TEXT.index(row["source_chunk_id"])
        assert row["item_name"] == flow.item and row["entity_name"] == f"P{i}"
        assert row["context"] == _chunks()[i]["content"]
