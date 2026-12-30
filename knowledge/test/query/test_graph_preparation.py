"""TEST-301 / SC-301 和 TEST-304 / SC-304，批次来源、抽取与更新顺序。"""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import json
import logging
from threading import Barrier, Event, Lock
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from knowledge.processor.import_process.exceptions import ImportProcessError


_SYNTHETIC_MARKER = "SYNTH_ONLY"
_IDS = ("9223372036854775807", "0", "-9223372036854775808")
_GOOD = {"entities": [{"name": "HDMI", "label": "Part"}], "relations": []}
_EMPTY = {"entities": [], "relations": []}


def _state(keys=_IDS):
    return dict(item_name="D1", file_title="synthetic", chunks=[
        dict(chunk_id=k, content=f"{_SYNTHETIC_MARKER}_{i}", file_title="synthetic", item_name="D1")
        for i, k in enumerate(keys)])


@pytest.fixture
def lab(isolated, monkeypatch):
    from knowledge.processor.import_process.nodes import knowledge_graph as kg
    from knowledge.tools import neo4j_utils

    replies, events = {}, []
    def invoke(messages):
        content = messages[1].content.split("\n\n", 1)[1]
        events.append("extract")
        result = replies.get(content, _GOOD)
        if isinstance(result, Exception):
            raise result
        return SimpleNamespace(content=json.dumps(result) if isinstance(result, dict) else result)

    model = Mock(return_value=SimpleNamespace(invoke=invoke))
    monkeypatch.setattr(kg, "get_llm_client", model)
    monkeypatch.setattr(kg, "time", SimpleNamespace(sleep=lambda _: None))
    graph = Mock(return_value=object())
    vector = Mock(return_value=object())
    monkeypatch.setattr(neo4j_utils, "get_neo4j_driver", graph)
    monkeypatch.setattr(kg, "get_milvus_client", vector)
    config = SimpleNamespace(entity_name_collection="entity", neo4j_database="test")
    node = kg.KnowledgeGraphNode(config)
    vm, gm = Mock(), Mock()
    node._milvus_writer = vm
    node._neo4j_writer = gm

    def prepare(entities, key, content, item, embedding_lock=None):
        events.append("encode")
        return [dict(source_chunk_id=key, entity_name=e["name"]) for e in entities]

    vm.prepare_rows.side_effect = prepare
    vm.ensure_ready.side_effect = lambda _: events.append("vector_ready")
    gm.ensure_ready.side_effect = lambda _: events.append("graph_ready")
    vm.clear.side_effect = lambda *_: events.append("vector_clear")
    gm.clear.side_effect = lambda *_: events.append("graph_clear")
    def insert(_, rows):
        events.append("insert")
        return [str(len(events) * 100 + i) for i, _ in enumerate(rows)]

    vm.insert_prepared.side_effect = insert
    gm.replace_item.side_effect = lambda *_: events.append("replace")
    return SimpleNamespace(node=node, config=config, model=model, replies=replies, events=events,
                           milvus=vm, neo=gm, graph=graph, vector=vector)


def _expect_failure(lab, state, caplog):
    before = deepcopy(state)
    caplog.set_level(logging.DEBUG, logger="import.knowledge_graph")
    with pytest.raises(ImportProcessError) as failure:
        lab.node.process(state)
    assert failure.value.node_name == "knowledge_graph" and failure.value.cause is None
    assert _SYNTHETIC_MARKER not in str(failure.value) and _SYNTHETIC_MARKER not in caplog.text
    assert state == before


@pytest.mark.parametrize("field,value", [
    ("chunks", None), ("chunks", {}), ("chunks", ()), ("chunks", [None]),
    ("chunks", ["bad"]), ("chunks", [{}]), ("item_name", ""), ("item_name", " D1"),
    ("item_name", "D2"), ("file_title", "other"), ("file_title", None),
    ("file_title", ""), ("file_title", " "), ("file_title", 1),
])
def test_invalid_source(lab, caplog, field, value):
    state = _state()
    state[field] = value
    _expect_failure(lab, state, caplog)
    assert not lab.model.called and not lab.graph.called and not lab.vector.called


@pytest.mark.parametrize("field,value", [
    ("item_name", None), ("item_name", "D2"), ("item_name", ""), ("file_title", None),
    ("file_title", "other"), ("content", None), ("content", ""), ("content", 3),
    ("content", "  "), ("content", "\ud800"), pytest.param("content", "字" * 21846, id="oversize"),
    *(("chunk_id", v) for v in (None, 0, True, 1., "0", "01", "-0", "5.0", "+1", " 9",
                                "1_0", "１２", "0x1", "x", "1" * 80, str(2**63), str(-2**63-1))),
])
def test_last_invalid_chunk(lab, caplog, field, value):
    state = _state()
    if value is None:
        state["chunks"][-1].pop(field)
    else:
        state["chunks"][-1][field] = value
    _expect_failure(lab, state, caplog)
    assert not lab.events and not lab.model.called and not lab.graph.called and not lab.vector.called


@pytest.mark.parametrize("reply", [
    RuntimeError(_SYNTHETIC_MARKER), "", None, " ", "bad" + _SYNTHETIC_MARKER, "{}", "[]", "null", "42",
    '{"entities":[],"entities":[],"relations":[]}', '{"entities":[],"relations":[],"other":NaN}',
    {"entities": []}, {"relations": []}, {"entities": None, "relations": []},
    {"entities": [], "relations": {}}, {"entities": [None], "relations": []},
    {"entities": [], "relations": [{"head": "H", "tail": "T", "type": "HAS_PART"}]},
    *({**_GOOD, "entities": [dict(name="D2", label="Device") | {k: v}]} for k, v in (
        ("label", "NotKnown"), ("label", []), ("label", None), ("name", " "), ("name", {}),
        ("name", None), ("name", 7), ("name", "\ud800"), ("description", 1))),
    *({**_GOOD, "relations": [value]} for value in (None, {}, ["a"], {"head": None, "tail": "HDMI"},
       {"head": "HDMI", "tail": "HDMI", "type": 3})),
])
def test_broken_extraction_preserves_old_data(lab, caplog, reply):
    lab.replies[_SYNTHETIC_MARKER + "_2"] = reply
    _expect_failure(lab, _state(), caplog)
    assert set(lab.events) == {"extract"}
    assert lab.events.count("extract") == (5 if isinstance(reply, Exception) or reply in ("", " ", None) else 3)
    assert not lab.graph.called and not lab.vector.called


def test_empty_inputs_and_no_entities(lab, caplog):
    assert lab.node.process(_state(())) == _state(()) and not lab.model.called
    lab.replies[_SYNTHETIC_MARKER + "_0"] = _EMPTY
    _expect_failure(lab, _state(("0",)), caplog)
    assert lab.events == ["extract"]


def test_valid_mixed_batch(lab):
    lab.replies[_SYNTHETIC_MARKER + "_1"] = _EMPTY
    lab.replies[_SYNTHETIC_MARKER + "_2"] = "```json\n" + json.dumps({
        "entities": [*_GOOD["entities"], *_GOOD["entities"], {"name": "H1", "label": "Device"}],
        "relations": [{"head": "H1", "tail": "HDMI", "type": "UNKNOWN_TYPE"},
                      {"head": "H1", "tail": "D9", "type": "HAS_PART"}]}) + "\n```"
    state = _state()
    assert lab.node.process(deepcopy(state)) == state
    assert lab.events[:5] == ["extract"] * 3 + ["encode"] * 2
    assert sorted(lab.events[5:7]) == ["graph_ready", "vector_ready"]
    assert lab.events[7:] == ["vector_clear", "insert", "insert", "replace"]
    driver, item, parts = lab.neo.replace_item.call_args.args
    assert driver is lab.graph.return_value and item == "D1"
    assert parts == [(_IDS[0], _GOOD["entities"], []),
                     (_IDS[2], [*_GOOD["entities"], {"name": "H1", "label": "Device"}],
                      [{"head": "H1", "tail": "HDMI", "type": "RELATED_TO"}])]
    assert [c.args[1][0]["source_chunk_id"] for c in lab.milvus.insert_prepared.call_args_list] == [_IDS[0], _IDS[2]]


def test_graph_only(lab):
    lab.node._milvus_writer = None
    assert lab.node.process(_state()) == _state()
    assert not lab.vector.called and lab.events == ["extract"] * 3 + ["graph_ready", "replace"]


def test_multiple_batches_share_no_entity_ids(lab, caplog):
    lab.milvus.insert_prepared.side_effect = [["42"], ["42"], ["44"]]
    _expect_failure(lab, _state(), caplog)
    assert lab.milvus.insert_prepared.call_count == 2
    assert not lab.neo.replace_item.called


@pytest.mark.parametrize("fail", [False, True])
def test_same_item_updates_are_serialized_across_nodes(lab, fail):
    """两个准备好的批次同一时间尝试替换同一商品，直到前一事务退出后才可进入。"""
    ready, first, overlap, mutex = Barrier(2), Event(), Event(), Lock()
    trace = []

    def enter(label):
        with mutex:
            trace.append("begin_" + label)
        if first.is_set():
            overlap.set()
        else:
            first.set()
            overlap.wait(timeout=.2)

    def leave(label):
        with mutex:
            trace.append("end_" + label)
        if fail and label == "a":
            raise TimeoutError(_SYNTHETIC_MARKER)

    def execute(label):
        node = type(lab.node)(lab.config)
        node._neo4j_writer = Mock()
        node._milvus_writer = Mock()
        node._milvus_writer.prepare_rows.return_value = [{"source_chunk_id": "42"}]
        node._milvus_writer.ensure_ready.side_effect = lambda _: ready.wait(timeout=5)
        node._milvus_writer.clear.side_effect = lambda *_: enter(label)
        node._milvus_writer.insert_prepared.return_value = ["11"]
        node._neo4j_writer.replace_item.side_effect = lambda *_: leave(label)
        if fail and label == "a":
            with pytest.raises(ImportProcessError):
                node.process(_state(("42",)))
        else:
            node.process(_state(("42",)))

    with ThreadPoolExecutor(2) as pool:
        list(pool.map(execute, "ab"))
    assert trace in (["begin_a", "end_a", "begin_b", "end_b"], ["begin_b", "end_b", "begin_a", "end_a"])


@pytest.mark.parametrize("bad", ["", " ", " D1", "D1 ", "D1\x00", "D1\nX", "D1\rX", "\ud800"])
def test_noncanonical_item_never_starts_preparation(lab, caplog, bad):
    state = _state()
    state["item_name"] = bad
    for row in state["chunks"]:
        row["item_name"] = bad
    _expect_failure(lab, state, caplog)
    assert not lab.model.called and not lab.events


@pytest.mark.parametrize("fault", ["milvus", "neo", "last_embedding", "clear", "insert", "graph"])
def test_write_or_prepare_failure(lab, fault, caplog):
    failure = RuntimeError(_SYNTHETIC_MARKER)
    if fault == "last_embedding":
        lab.milvus.prepare_rows.side_effect = [[{}], [{}], failure]
    else:
        call = dict(milvus=lab.vector, neo=lab.graph, clear=lab.milvus.clear,
                    insert=lab.milvus.insert_prepared, graph=lab.neo.replace_item)[fault]
        call.side_effect = failure
    _expect_failure(lab, _state(), caplog)
    assert lab.milvus.clear.call_count == int(fault in ("clear", "insert", "graph"))
    assert lab.milvus.insert_prepared.call_count == {"insert": 1, "graph": 3}.get(fault, 0)
    assert lab.neo.replace_item.call_count == int(fault == "graph")


def _long(name):
    return {"name": name, "label": "Device"}


def test_neo_and_entity_vectors_use_identical_names(lab):
    name = "A" * 19 + " 第二代"
    lab.replies[_SYNTHETIC_MARKER + "_0"] = {
        "entities": [_long(name), *_GOOD["entities"]],
        "relations": [{"head": name, "tail": "HDMI", "type": "HAS_PART"}],
    }
    lab.node.process(_state(("1",)))
    entities = lab.milvus.prepare_rows.call_args.args[0]
    _, graph_entities, edges = lab.neo.replace_item.call_args.args[-1][0]
    assert entities == graph_entities
    assert entities[0]["name"] == edges[0]["head"] == "A" * 19


@pytest.mark.parametrize("where", ["same", "later", "edge", "prefix"])
def test_truncation_never_merges_different_entities(lab, caplog, where):
    prefix = "X" * 20
    a, b = _long(prefix + "A"), _long(prefix + "B")
    packet = {"entities": [a], "relations": []}
    lab.replies[_SYNTHETIC_MARKER + "_0"] = packet
    if where == "same":
        packet["entities"].append(b)
    elif where == "edge":
        packet["relations"].append({"head": a["name"], "tail": b["name"], "type": "HAS_PART"})
    else:
        lab.replies[_SYNTHETIC_MARKER + "_2"] = {"entities": [b if where == "later" else _long(prefix)], "relations": []}
    _expect_failure(lab, _state(), caplog)
    assert not lab.vector.called and not lab.graph.called


def test_unexpected_entity_schema_before_delete(lab, caplog):
    lab.milvus.verify_target.side_effect = RuntimeError(_SYNTHETIC_MARKER)
    _expect_failure(lab, _state(), caplog)
    lab.milvus.verify_target.assert_called_once_with(lab.vector.return_value)
    assert not lab.milvus.clear.called and not lab.neo.replace_item.called
