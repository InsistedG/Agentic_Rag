"""TEST-310 / SC-310 与 TEST-312 / SC-312 即使正文可解析，未完成的模型响应也不能触发写入。"""
import logging
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from langchain_core.messages import AIMessage, AIMessageChunk, HumanMessage

from knowledge.processor.import_process.exceptions import ImportProcessError


_MARK = "SYNTH_RESPONSE_ONLY"
_GRAPH = '{"entities":[{"name":"HDMI","label":"Part"}],"relations":[]}'
_STOP = {"finish_reason": "stop"}


def _message(text, case):
    if case == "chunk":
        return AIMessageChunk(content=text, response_metadata=_STOP)
    if case == "role":
        return HumanMessage(content=text, response_metadata=_STOP)
    if case == "missing":
        return AIMessage(content=text)
    if case == "legacy_conflict":
        return SimpleNamespace(content=text, finish_reason="stop")
    if case == "null":
        return SimpleNamespace(content=text, response_metadata=None)
    if case == "extra":
        return AIMessage(content=text, response_metadata=_STOP, additional_kwargs={"refusal": _MARK})
    if case == "tool":
        return AIMessage(content=text, response_metadata=_STOP,
                         tool_calls=[{"id": "1", "name": _MARK, "args": {}}])
    if case == "direct":
        return AIMessage(content=text, response_metadata=_STOP).model_copy(update={"status": "incomplete"})
    return AIMessage(content=text, response_metadata={"finish_reason": case})


@pytest.fixture
def lab(isolated, monkeypatch, caplog):
    from knowledge.processor.import_process.nodes import item_name_recognition as item, knowledge_graph as graph
    from knowledge.tools import neo4j_utils

    caplog.set_level(logging.INFO)
    model, storage, encoder, graph_db, sleep = (Mock() for _ in range(5))
    config = SimpleNamespace(item_model="synthetic", item_name_chunk_k=3, item_name_collection="",
                             entity_name_collection="", neo4j_database="demo")
    monkeypatch.setattr(item, "get_config", lambda: config)
    for node in (item, graph):
        monkeypatch.setattr(node, "get_llm_client", lambda **kw: model)
        monkeypatch.setattr(node, "get_milvus_client", storage)
    monkeypatch.setattr(item, "get_bge_m3_model", encoder)
    monkeypatch.setattr(graph, "time", SimpleNamespace(sleep=sleep))
    monkeypatch.setattr(neo4j_utils, "get_neo4j_driver", graph_db)
    first = item.ItemNameRecognitionNode(config)
    second = graph.KnowledgeGraphNode(config)
    second._neo4j_writer = Mock()
    return SimpleNamespace(first=first, second=second, model=model, storage=storage, encoder=encoder,
                           graph_db=graph_db, sleep=sleep)


def _state(graph):
    fields = {"item_name": "D2", "chunk_id": "2"} if graph else {}
    return dict(file_title="guide", chunks=[dict(title="", content="test", file_title="guide", **fields)],
                item_name="D2" if graph else "")


@pytest.mark.parametrize("graph", [False, True], ids=["product", "graph"])
@pytest.mark.parametrize("case", ["length", "content_filter", "tool_calls", "chunk", "role", "missing", "null",
                                  "legacy_conflict", "extra", "tool", "direct"])
def test_import_rejects_partial(lab, graph, case, caplog):
    """TEST-312 / SC-312 正文中即使有完整实体也不得进入数据库准备阶段。"""
    node = lab.second if graph else lab.first
    lab.model.invoke.return_value = _message(_GRAPH if graph else "D2", case)
    state = _state(graph)
    with pytest.raises(ImportProcessError) as exc:
        node.process(state)
    assert state == _state(graph)
    assert _MARK not in caplog.text + str(exc.value)
    lab.model.invoke.assert_called_once()
    assert not any(m.mock_calls for m in (lab.storage, lab.encoder, lab.graph_db, lab.sleep,
                                          lab.second._neo4j_writer))


@pytest.mark.parametrize("reason", ["completed", "stop"])
def test_complete_reply(lab, reason):
    """TEST-310 / SC-310 保留含方括号型号的名称和完整图谱回复。"""
    lab.model.invoke.return_value = _message("扩展坞 [D2]", reason)
    assert lab.first.process(_state(False))["item_name"] == "扩展坞 [D2]"
    lab.model.invoke.return_value = _message(_GRAPH, reason)
    assert lab.second.process(_state(True)) == _state(True)
    lab.second._neo4j_writer.replace_item.assert_called_once()


def test_refusal_without_content_is_not_retried(lab):
    lab.model.invoke.return_value = _message("", "extra")
    with pytest.raises(ImportProcessError):
        lab.second.process(_state(True))
    lab.model.invoke.assert_called_once()
    lab.sleep.assert_not_called()
    lab.graph_db.assert_not_called()
