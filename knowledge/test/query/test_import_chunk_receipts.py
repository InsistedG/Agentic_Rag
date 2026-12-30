"""TEST-286 / SC-286 切片来源回执必须整批有效才可继续。"""
import copy
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest.mock import Mock

import pytest
from pymilvus.client.abstract import MutationResult
from pymilvus.grpc_gen import milvus_pb2

from knowledge.processor.import_process.exceptions import MilvusError
from knowledge.processor.import_process.nodes import import_milvus as target


def batch(count=2):
    return [dict(content=f"样本{i}", item_name="D2", title="端口", file_title="手册",
                 part=i, parent_title="", dense_vector=[.5, .1], sparse_vector={1: .2})
            for i in range(count)]


def sdk_keys():
    msg = milvus_pb2.MutationResult(insert_cnt=2)
    msg.IDs.int_id.data.extend([9007199254740993, 2**63 - 1])
    return MutationResult(msg).primary_keys


@pytest.mark.parametrize("ids", [
    [-(2**63), 2**63 - 1], ["0", "-1"], [9007199254740993, "9007199254740994"],
    ("8", "2"), sdk_keys(),
])
def test_import_chunk_receipts_exact(isolated, ids):
    rows = batch()
    expected = [dict(row, chunk_id=str(k)) for row, k in zip(rows, ids, strict=True)]
    client = Mock()
    client.insert.return_value = {"insert_count": 2, "ids": ids, "cost": 0}
    target.ImportMilvusNode()._insert_and_backfill_ids(client, "dry", rows)
    assert rows == expected and client.insert.call_count == 1
    assert all(type(row["chunk_id"]) is str for row in rows)


@pytest.mark.parametrize("invalid", [
    None, 4, "12", b"12", bytearray(b"12"), memoryview(b"12"), {"0": 1, "1": 2}, {1, 2},
    [], [123], [1, 2, 3], [1, 1], [0, "0"], [1, None], [1, False], [True, 3],
    [0., 1], [1, float("nan")], [1, 2**63], [-(2**63)-1, 3], [1, str(2**63)],
    [1, " 2"], [1, "0x2"], [1, "+2"], [1, "-0"], [1, "01"], [1, "２"], [1, "2\n"],
    ["", 2], [1, "SYNTHETIC_PRIVATE"], [1, ["2"]], [1, "2" * 5000],
])
def test_import_chunk_receipts_invalid(isolated, invalid, caplog):
    _refuse({"insert_count": 2, "ids": invalid}, caplog)


@pytest.mark.parametrize("reply", [
    None, "SYNTHETIC_PRIVATE", {}, {"ids": [1, 2]}, {"insert_count": 2},
    *[{"insert_count": count, "ids": [1, 2]} for count in (None, 0, 1, 3, 2., "2", True)],
])
def test_import_chunk_receipts_count(isolated, reply, caplog):
    _refuse(reply, caplog)


def _refuse(reply, caplog):
    data = batch()
    before = copy.deepcopy(data)
    client = Mock()
    client.insert.return_value = reply
    with pytest.raises(MilvusError) as error:
        target.ImportMilvusNode()._insert_and_backfill_ids(client, "dry", data)
    assert error.value.node_name == "import_milvus"
    assert "核对" in str(error.value) and "SYNTHETIC_PRIVATE" not in str(error.value) + caplog.text
    assert client.insert.call_count == 1 and data == before


@pytest.mark.parametrize("failure", ["insert", "count", "client", "create", "domain"])
def test_import_chunk_receipts_failure(isolated, monkeypatch, caplog, failure):
    data = batch(1)
    before = copy.deepcopy(data)
    client = Mock()
    client.has_collection.return_value = failure != "create"
    private = RuntimeError("SYNTHETIC_PRIVATE")
    if failure == "insert":
        def interrupted(**opts):
            opts["data"][0]["chunk_id"] = 55
            raise private
        client.insert.side_effect = interrupted
    if failure == "create":
        client.create_collection.side_effect = private
    if failure == "domain":
        client.has_collection.side_effect = MilvusError("SYNTHETIC_PRIVATE", cause=private)
    # True == 1 也不能代替写入数量。
    client.insert.return_value = {"insert_count": True, "ids": [1]}
    factory = Mock(return_value=client, side_effect=private if failure == "client" else None)
    monkeypatch.setattr(target, "get_milvus_client", factory)
    with pytest.raises(MilvusError) as exc:
        target.ImportMilvusNode()({"chunks": data})
    assert "SYNTHETIC_PRIVATE" not in str(exc.value) + caplog.text
    assert client.insert.call_count == int(failure in ("insert", "count"))
    assert data == before and "核对" in str(exc.value)


@pytest.mark.parametrize("field,wrong", [("item_name", "D3"), ("file_title", "另一份手册")])
def test_import_chunk_receipts_owner(isolated, monkeypatch, field, wrong):
    """TEST-285 / SC-285 图状态声明了来源，后续行不允许串到其他型号或资料。"""
    data = batch()
    state = {"chunks": data, "item_name": "D2", "file_title": "手册"}
    data[-1][field] = wrong
    factory = Mock()
    monkeypatch.setattr(target, "get_milvus_client", factory)
    with pytest.raises(MilvusError):
        target.ImportMilvusNode()(state)
    factory.assert_not_called()


def test_import_chunk_receipts_parallel(isolated):
    node = target.ImportMilvusNode()
    barrier = Barrier(2)

    def upload(index):
        rows = batch()
        client = Mock()

        def insert(**kwargs):
            barrier.wait(timeout=4)
            return {"insert_count": 2, "ids": [1, 2] if index == 0 else [3, "3"]}

        client.insert.side_effect = insert
        if index:
            with pytest.raises(MilvusError):
                node._insert_and_backfill_ids(client, "dry", rows)
        else:
            node._insert_and_backfill_ids(client, "dry", rows)
        return [row.get("chunk_id") for row in rows]

    with ThreadPoolExecutor(2) as pool:
        assert list(pool.map(upload, [0, 1])) == [["1", "2"], [None, None]]
