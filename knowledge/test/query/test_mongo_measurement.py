"""TEST-214 / SC-214 检查实验判据。基础套件不加载 MongoDB 插件、不接触真实集合。"""
import json
import sys
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest


class Lab:
    name = "rag_lab_" + "a" * 32

    def __init__(self):
        self.collections = {}
        self.client = {self.name: self.collections}

    def list_collection_names(self):
        return list(self.collections)

    def create_collection(self, name):
        assert name.startswith("measure_") and name not in self.collections
        self.collections[name] = object()

    def __getitem__(self, name):
        return self.collections[name]


@pytest.mark.parametrize("name", [
    "business", None, 4, "rag_lab_" + "f" * 31, "rag_lab_" + "F" * 32, Lab.name + "\n", Lab.name + "1",
])
def test_mongo_measurement_scope(isolated, name):
    """TEST-214 / SC-214 非专用库在导入插件、访问客户端、查询集合之前拒绝。"""
    from knowledge.test.recovery.mongo_cases import measure

    with pytest.raises(ValueError, match="^invalid_lab$"):
        measure(SimpleNamespace(name=name))


def test_mongo_measurement_collision(isolated):
    from knowledge.test.recovery.mongo_cases import measure

    db = Lab()
    db.collections["measure_writes_pending"] = object()
    with pytest.raises(ValueError, match="^collection_exists$"):
        measure(db)
    assert list(db.collections) == ["measure_writes_pending"]


def test_mongo_measurement_crash(isolated, monkeypatch):
    from knowledge.test.recovery.mongo_cases import measure

    def broken(*args, **kwargs):
        raise RuntimeError("private detail")

    monkeypatch.setitem(sys.modules, "langgraph.checkpoint.mongodb", SimpleNamespace(MongoDBSaver=broken))
    db = Lab()
    db.collections["control"] = object()
    report = measure(db)
    assert report["release"] is False and report["complete"] is False
    assert report["errors"]["recovery"] == "RuntimeError"
    assert "private detail" not in json.dumps(report) and db.name not in json.dumps(report)
    assert "control" in db.collections


def test_mongo_measurement_recovery(isolated, monkeypatch):
    """新 Saver 共用存储。换归属时读到同一标记必须如实列入风险。"""
    from langgraph.checkpoint.memory import InMemorySaver
    from knowledge.test.recovery.mongo_cases import measure

    backing = InMemorySaver()
    opened = []

    def reopen(client, name, snapshots, pending, *, ttl, serde):
        if snapshots != "measure_recovery_snapshots":
            raise TimeoutError
        assert snapshots in client[name] and pending in client[name]
        saver = InMemorySaver(serde=serde)
        saver.storage, saver.writes, saver.blobs = backing.storage, backing.writes, backing.blobs
        opened.append(saver)
        return saver

    monkeypatch.setitem(sys.modules, "langgraph.checkpoint.mongodb", SimpleNamespace(MongoDBSaver=reopen))
    report = measure(Lab())
    assert len(opened) == 2 and opened[0] is not opened[1]
    assert report["checks"]["recovery"] == {
        "paused": True, "restored": True, "delivered_once": True,
        "foreign_blocked": False, "other_thread_empty": True,
    }
    assert "recovery.foreign_blocked" in report["risks"]
    assert report["complete"] is False and report["release"] is False
    json.dumps(report)


@pytest.mark.parametrize("code", [11000, 99])
def test_mongo_measurement_writes(isolated, monkeypatch, code):
    """仅已预期位置的唯一键冲突是实测结果，其他失败保留为缺测。"""
    from pymongo.errors import BulkWriteError
    from knowledge.test.recovery.mongo_cases import measure

    saver = MagicMock()
    saver.get_tuple.return_value.pending_writes = [("retry", "marker", 1)]
    saver.writes_collection.count_documents.side_effect = [1, 1]
    failure = BulkWriteError({"writeErrors": [{"index": 1, "code": code}], "writeConcernErrors": []})
    saver.put_writes.side_effect = [None, None, None, failure]

    def create(client, name, snapshots, pending, **kwargs):
        if pending == "measure_writes_pending":
            return saver
        raise TimeoutError

    monkeypatch.setitem(sys.modules, "langgraph.checkpoint.mongodb", SimpleNamespace(MongoDBSaver=create))
    report = measure(Lab())
    assert report["release"] is False
    if code == 11000:
        assert report["checks"]["writes"] == {"retry_stable": True, "distinct_paths": False, "batch_atomic": False}
        assert "writes.batch_atomic" in report["risks"]
    else:
        assert report["errors"]["writes"] == "BulkWriteError"


def test_mongo_measurement_transaction(isolated, monkeypatch):
    """原生写入绕过事务，事务控制记录已回滚。"""
    from knowledge.test.recovery.mongo_cases import measure

    db = Lab()
    db.client = MagicMock()
    control = MagicMock()
    control.count_documents.side_effect = [1, 0]
    monkeypatch.setattr(Lab, "__getitem__", lambda self, name: {"measure_control": control}[name], raising=False)
    saver = MagicMock()
    for collection in (saver.checkpoint_collection, saver.writes_collection):
        # 同一事务的快照看不到晚于它的事务外写入。
        collection.count_documents.side_effect = lambda query, session=None: int(session is None)

    def create(client, name, snapshots, pending, **kwargs):
        if pending == "measure_transaction_pending":
            return saver
        raise TimeoutError

    monkeypatch.setitem(sys.modules, "langgraph.checkpoint.mongodb", SimpleNamespace(MongoDBSaver=create))
    report = measure(db)
    session = db.client.start_session.return_value.__enter__.return_value
    session.abort_transaction.assert_called_once_with()
    assert control.insert_one.call_args.kwargs["session"] is session
    assert report["checks"]["transaction"] == {
        "control_rolled_back": True, "snapshot_rolled_back": False, "pending_rolled_back": False,
    }
    assert "transaction.snapshot_rolled_back" in report["risks"] and report["release"] is False


def test_mongo_measurement_indexes(isolated, monkeypatch):
    """已存在同键不唯一索引，构造成功不能判为唯一。"""
    from knowledge.test.recovery.mongo_cases import measure

    db = Lab()
    indexes = {}

    def collection(self, name):
        assert name in self.collections
        result = MagicMock()
        result.create_index.side_effect = lambda keys, **kwargs: indexes.update({name: dict(keys)})
        result.list_indexes.side_effect = lambda: [{"key": indexes[name]}]
        return result

    def create(client, name, snapshots, pending, **kwargs):
        if snapshots == "measure_indexes_snapshots":
            return SimpleNamespace(checkpoint_collection=db[snapshots], writes_collection=db[pending])
        raise TimeoutError

    monkeypatch.setattr(Lab, "__getitem__", collection)
    monkeypatch.setitem(sys.modules, "langgraph.checkpoint.mongodb", SimpleNamespace(MongoDBSaver=create))
    report = measure(db)
    assert report["checks"]["indexes"] == {"snapshot_unique": False, "pending_unique": False}
    assert "indexes.snapshot_unique" in report["risks"] and "indexes.pending_unique" in report["risks"]
    assert "task_id" in indexes["measure_indexes_pending"]


@pytest.mark.parametrize("code", [85, 13])
def test_mongo_measurement_ttl(isolated, monkeypatch, code):
    from pymongo.errors import OperationFailure
    from knowledge.test.recovery.mongo_cases import measure

    opened = []
    savers = {}

    def create(client, name, snapshots, pending, *, ttl, serde):
        if ttl is None:
            raise TimeoutError
        opened.append(ttl)
        if ttl not in (0, 3600):
            raise OperationFailure("private detail", code=code)
        if ttl not in savers:
            saver = savers[ttl] = MagicMock()
            for collection in (saver.checkpoint_collection, saver.writes_collection):
                collection.list_indexes.return_value = [{"key": {"created_at": 1}, "expireAfterSeconds": ttl}]
                collection.count_documents.side_effect = [1, int(bool(ttl)), int(not ttl)]
                collection.update_one.return_value.modified_count = 1
        return savers[ttl]

    monkeypatch.setitem(sys.modules, "langgraph.checkpoint.mongodb", SimpleNamespace(MongoDBSaver=create))
    report = measure(Lab())
    assert report["release"] is False and "private detail" not in json.dumps(report)
    assert opened[:4] == [0, 0, 3600, 3600]
    if code == 85:
        assert report["checks"]["ttl"] == {
            "zero_index": True, "zero_dates": False, "zero_reopened": True,
            "positive_index": True, "positive_dates": True, "positive_reopened": True,
            "change_supported": False, "positive_purged": True, "zero_purged": False,
        }
        assert "ttl.change_supported" in report["risks"]
    else:
        assert report["errors"]["ttl"] == "OperationFailure"


@pytest.mark.parametrize("kind", ["all_true", "risks", "missing", "invalid"])
def test_mongo_measurement_report(isolated, monkeypatch, kind):
    """取证完整与准入分离。输出缺字段、非布尔值不得误报完整，即使全部通过也不能发布。"""
    from knowledge.test.recovery import mongo_cases

    probes = {
        "recovery": "paused restored delivered_once foreign_blocked other_thread_empty",
        "writes": "retry_stable distinct_paths batch_atomic",
        "transaction": "control_rolled_back snapshot_rolled_back pending_rolled_back",
        "indexes": "snapshot_unique pending_unique",
        "ttl": ("zero_index zero_dates zero_reopened positive_index positive_dates positive_reopened "
                "change_supported positive_purged zero_purged"),
    }
    monkeypatch.setitem(sys.modules, "langgraph.checkpoint.mongodb", SimpleNamespace(MongoDBSaver=None))
    for name, keys in probes.items():
        answers = dict.fromkeys(keys.split(), True)
        if name == "ttl":
            if kind == "risks":
                answers["change_supported"] = False
            elif kind == "missing":
                del answers["zero_dates"]
            elif kind == "invalid":
                answers["zero_dates"] = "private detail"
        monkeypatch.setattr(mongo_cases, "_" + name, lambda *args, answers=answers: answers)
    report = mongo_cases.measure(Lab())
    assert report["release"] is False and report["complete"] is (kind in ("all_true", "risks"))
    if kind == "risks":
        assert report["risks"] == ["ttl.change_supported"]
    if kind in ("missing", "invalid"):
        assert report["errors"]["ttl"] == "invalid_measurement"
    assert "private detail" not in json.dumps(report)
