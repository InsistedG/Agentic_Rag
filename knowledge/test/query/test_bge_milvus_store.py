"""TEST-325 / SC-325 只用 SDK 本地结构及替身验证一次性 Lite 库。"""
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import Mock

import pymilvus
import pytest

from knowledge.test.query.bge_cases import corpus
from knowledge.test.query.bge_milvus_store import load_corpus, open_lite


@pytest.mark.parametrize("fault", [
    None, "open", "build", "bind", "port", "start", "connect", "body", "client", "stop", "wait", "timeout", "db",
])
def test_lite_lifecycle(isolated, monkeypatch, fault):
    events, paths = [], []

    def event(name):
        events.append(name)
        if name == fault:
            raise RuntimeError(name)

    def database(data_dir):
        path = Path(data_dir)
        assert path.is_dir() and not list(path.iterdir())
        paths.append(path)
        event("open")
        return SimpleNamespace(close=lambda: event("db"))

    def build(db, max_workers):
        event("build")

        def bind(address):
            assert address == "127.0.0.1:0"
            event("bind")
            return 0 if fault == "port" else 47351

        def stop(grace):
            assert 0 <= grace <= 10
            event("stop")
            return SimpleNamespace(wait=wait)

        def wait(timeout):
            assert 0 < timeout <= 30
            event("wait")
            return fault != "timeout"

        return SimpleNamespace(add_insecure_port=bind, start=lambda: event("start"), stop=stop)

    def start(*, data_dir, host, port):
        # 复现 3.2.2 的一体启动接口。它在返回前失败时不会清理已取得的资源。
        db = database(data_dir)
        server = build(db, 10)
        bound = server.add_insecure_port(f"{host}:{port}")
        server.start()
        return server, db, bound

    def connect(*, uri, timeout):
        assert uri == "http://127.0.0.1:47351" and 0 < timeout <= 30
        event("connect")
        return client

    client = SimpleNamespace(close=lambda: event("client"))
    module = SimpleNamespace(start_server_in_thread=start, MilvusLite=database, _build_server=build)
    monkeypatch.setitem(sys.modules, "milvus_lite.adapter.grpc.server", module)
    monkeypatch.setattr(pymilvus, "MilvusClient", connect)

    def run():
        with open_lite() as active:
            assert active is client and paths[-1].is_dir()
            event("body")

    if fault == "port":
        with pytest.raises(ValueError, match="invalid_lite_port"):
            run()
    elif fault == "timeout":
        with pytest.raises(TimeoutError, match="lite_shutdown_timeout"):
            run()
    elif fault:
        with pytest.raises(RuntimeError, match=f"^{fault}$"):
            run()
    else:
        run()
        run()
        assert paths[0] != paths[1]
    order = ["open", "build", "bind", "start", "connect", "body"]
    failed = "bind" if fault == "port" else fault
    if failed in order:
        order = order[:order.index(failed) + 1]
    if "body" in order:
        order += ["client"]
    if "bind" in order:
        order += ["stop"] + ([] if fault == "stop" else ["wait"])
    if "build" in order:
        order += ["db"]
    assert events == order * (1 if fault else 2)
    assert all(not path.exists() for path in paths)


@pytest.fixture
def sample(isolated):
    from pymilvus.grpc_gen import milvus_pb2

    client = Mock()
    client.create_schema = pymilvus.MilvusClient.create_schema
    client.prepare_index_params = pymilvus.MilvusClient.prepare_index_params
    documents = [dict(doc, dense_vector=[1.] + [0.] * 1023, sparse_vector={i: 1.})
                 for i, doc in enumerate(corpus())]
    # 返回真实 Protobuf 序列。查询结果可以乱序，仍须按原号逐行核对。
    keys = milvus_pb2.MutationResult().IDs.int_id.data
    keys.extend(int(row["chunk_id"]) for row in documents)
    client.insert.return_value = {"insert_count": 45, "ids": keys}
    client.query.return_value = [dict(row, chunk_id=int(row["chunk_id"])) for row in reversed(corpus())]
    return client, documents


def test_load_frozen_corpus(sample):
    from pymilvus import DataType

    client, docs = sample
    load_corpus(client, docs)
    for method in (client.create_collection, client.insert, client.query):
        method.assert_called_once()
        assert method.call_args.kwargs["collection_name"] == "bge_replay"
        assert 0 < method.call_args.kwargs["timeout"] <= 30
    create = client.create_collection.call_args.kwargs
    schema = create["schema"]
    schema.verify()
    fields = {f.name: f for f in schema.fields}
    assert not schema.enable_dynamic_field and not schema.auto_id
    assert fields["chunk_id"].is_primary and fields["chunk_id"].dtype == DataType.INT64
    assert fields["dense_vector"].dtype == DataType.FLOAT_VECTOR and fields["dense_vector"].params["dim"] == 1024
    assert fields["sparse_vector"].dtype == DataType.SPARSE_FLOAT_VECTOR
    assert {f.name for f in fields.values() if f.dtype == DataType.VARCHAR} == {"item_name", "title", "content"}
    assert {(p.field_name, p.to_dict()["index_type"], p.to_dict()["metric_type"]) for p in create["index_params"]} == {
        ("dense_vector", "FLAT", "IP"), ("sparse_vector", "SPARSE_INVERTED_INDEX", "IP"),
    }
    assert client.insert.call_args.kwargs["data"] == [dict(d, chunk_id=int(d["chunk_id"])) for d in docs]
    assert [d["chunk_id"] for d in docs] == [d["chunk_id"] for d in corpus()]
    query = client.query.call_args.kwargs
    assert set(query["output_fields"]) == set(corpus()[0]) and query["limit"] == 46


@pytest.mark.parametrize("fault", ["count", "float_count", "missing", "duplicate", "swap", "float_id", "wrong_id"])
def test_lite_bad_receipt(sample, fault):
    client, docs = sample
    receipt = client.insert.return_value
    ids = receipt["ids"] = list(receipt["ids"])
    if fault in ("count", "float_count"):
        receipt["insert_count"] = 44 if fault == "count" else 45.
    elif fault == "missing":
        ids.pop()
    elif fault == "duplicate":
        ids[1] = ids[0]
    elif fault == "swap":
        ids[0], ids[1] = ids[1], ids[0]
    elif fault == "float_id":
        ids[0] = float(ids[0])  # 选取能无损转换成浮点的偶数。
    else:
        ids[0] += 6
    with pytest.raises(ValueError):
        load_corpus(client, docs)
    client.query.assert_not_called()
    client.insert.assert_called_once()


@pytest.mark.parametrize("fault", ["missing", "extra", "duplicate", "chunk_id", "title", "content", "item_name", "column"])
def test_lite_bad_readback(sample, fault):
    client, docs = sample
    rows = client.query.return_value
    if fault == "missing":
        rows.pop()
    elif fault == "extra":
        rows.append(rows[0])
    elif fault == "duplicate":
        rows[1] = rows[0]
    elif fault == "column":
        del rows[0]["title"]
    elif fault == "chunk_id":
        rows[0][fault] = float(rows[0][fault])
    else:
        rows[0][fault] = rows[-1][fault]
    with pytest.raises(ValueError):
        load_corpus(client, docs)
    client.query.assert_called_once()


@pytest.mark.parametrize("stage", ["create_collection", "insert", "query"])
def test_lite_no_retry_after_partial_failure(sample, stage):
    client, docs = sample
    getattr(client, stage).side_effect = TimeoutError
    with pytest.raises(TimeoutError):
        load_corpus(client, docs)
    stages = ["create_collection", "insert", "query"]
    assert [call[0] for call in client.method_calls] == stages[:stages.index(stage) + 1]
