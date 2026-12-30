"""TEST-285 / SC-285 在创建客户端之前验证整个批次，只使用内存替身。"""
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pytest

from knowledge.processor.import_process.exceptions import MilvusError


@pytest.fixture
def batch(isolated, monkeypatch):
    from knowledge.processor.import_process.nodes import import_milvus

    config = SimpleNamespace(chunks_collection="synthetic_chunks")
    client = Mock(spec=["has_collection", "insert"])
    client.has_collection.return_value = True
    client.insert.return_value = {"insert_count": 2, "ids": [9100000000000001, 0]}
    connect = Mock(return_value=client)
    monkeypatch.setattr(import_milvus, "get_config", lambda: config)
    monkeypatch.setattr(import_milvus, "get_milvus_client", connect)
    return import_milvus.ImportMilvusNode(config), connect


def _row():
    return dict(content="SYNTHETIC_PRIVATE", file_title="合成手册.md", item_name="H1",
                title="", parent_title="", part=0, dense_vector=[.25, -.5], sparse_vector={1: .7})


def _reject(batch, chunks, caplog):
    node, connect = batch
    before = deepcopy(chunks)
    with pytest.raises(MilvusError) as error:
        node.process({"chunks": chunks})
    connect.assert_not_called()
    assert chunks == before
    assert error.value.node_name == node.name
    assert "SYNTHETIC_PRIVATE" not in str(error.value) + caplog.text


@pytest.mark.parametrize("missing", tuple(_row()))
def test_import_chunk_batch_incomplete(batch, caplog, missing):
    last = _row()
    del last[missing]
    _reject(batch, [_row(), last], caplog)


def test_import_chunk_batch_empty(batch):
    node, connect = batch
    assert node.process({"chunks": []})["chunks"] == []
    connect.assert_not_called()


@pytest.mark.parametrize("field", ["content", "file_title", "item_name", "title", "parent_title"])
@pytest.mark.parametrize("value", [
    None, False, 0, ["不应拼接"], "\ud800",
    pytest.param("字" * 21845 + "x", id="65536-utf8-bytes"),
])
def test_import_chunk_batch_varchar(batch, caplog, field, value):
    _reject(batch, [_row(), {**_row(), field: value}], caplog)


@pytest.mark.parametrize("field", ["content", "file_title", "item_name"])
@pytest.mark.parametrize("value", ["", " \t\n　"])
def test_import_chunk_batch_owner(batch, caplog, field, value):
    _reject(batch, [_row(), {**_row(), field: value}], caplog)


@pytest.mark.parametrize("part", [-129, 128, False, True, 1., "1", None])
def test_import_chunk_batch_part(batch, caplog, part):
    _reject(batch, [_row(), dict(_row(), part=part)], caplog)


@pytest.mark.parametrize("vector", [None, [], .5, (.25, -.5), [.25], [.25, 0, .5], "ab", {1: .4}])
def test_import_chunk_batch_dense(batch, caplog, vector):
    _reject(batch, [_row(), dict(_row(), dense_vector=vector)], caplog)


@pytest.mark.parametrize("vector", [
    None, {}, [(1, .4)], "a", {-1: 0}, {2**32 - 1: 1}, {2**32: 1}, {True: .4},
    {1.0: .4}, {"1": .4}, {0: .5, 1: -.1},
])
def test_import_chunk_batch_sparse(batch, caplog, vector):
    _reject(batch, [_row(), dict(_row(), sparse_vector=vector)], caplog)


@pytest.mark.parametrize("dense", [True, False])
@pytest.mark.parametrize("value", [
    True, False, "1", None, [], complex(1, 0), float("nan"), float("inf"), -float("inf"),
    3.402824e38, -3.402824e38, pytest.param(10**400, id="too-large-int"),
])
def test_import_chunk_batch_numbers(batch, caplog, dense, value):
    row = _row()
    if dense:
        row["dense_vector"][1] = value
    else:
        row["sparse_vector"][5] = value
    _reject(batch, [_row(), row], caplog)


@pytest.mark.parametrize("value", ["", None, "0", 0, "9100000000000001"])
def test_import_chunk_batch_old_id(batch, caplog, value):
    _reject(batch, [_row(), dict(_row(), chunk_id=value)], caplog)


@pytest.mark.parametrize("value", [None, {}, "row", 0, [_row()]])
def test_import_chunk_batch_bad_row(batch, caplog, value):
    _reject(batch, [_row(), value], caplog)


def test_import_chunk_batch_alias(batch, caplog):
    row = _row()
    _reject(batch, [row, _row(), row], caplog)


@pytest.mark.parametrize("chunks", [None, (), (_row(), _row()), {}, {"a": _row()}, "", "bad"])
def test_import_chunk_batch_not_list(batch, caplog, chunks):
    _reject(batch, chunks, caplog)


@pytest.mark.parametrize("identical", [False, True])
def test_import_chunk_batch_boundaries(batch, identical):
    node, connect = batch
    # 等值但互不共享的两行必须分别得到自己的主键。
    largest = float(np.finfo(np.float32).max)
    first = dict(_row(), part=-128, dense_vector=[-largest, largest],
                 sparse_vector={0: 0, 2**32 - 2: np.float64(.5)})
    second = deepcopy(first) if identical else dict(
        _row(), part=127, title="字" * 21845, file_title="第二份资料.pdf", content="第二片",
        dense_vector=[0, 1], sparse_vector={2: largest})
    rows = [first, second]
    before = deepcopy(rows)
    inserted = []

    def insert(*, collection_name, data):
        inserted.append((collection_name, deepcopy(data)))
        return {"insert_count": 2, "ids": [9100000000000001, 0]}

    connect.return_value.insert.side_effect = insert
    output = node.process({"chunks": rows})
    connect.assert_called_once()
    assert inserted == [("synthetic_chunks", before)]
    assert output["chunks"] == [dict(before[0], chunk_id="9100000000000001"),
                                dict(before[1], chunk_id="0")]
