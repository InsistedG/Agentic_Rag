"""仅由 mongo_lab 在已验证的临时副本集中运行，所有样例均为合成数据。"""
from datetime import UTC, datetime
import re
from time import monotonic, sleep
from typing import TypedDict


class Marker(TypedDict):
    stamp: str
    version: int
    step: int


def _recovery(db, open_saver):
    from langgraph.graph import END, START, StateGraph
    from langsmith import tracing_context

    initial = Marker(stamp="synthetic", version=1, step=0)
    config = {"configurable": {"thread_id": "thread", "scope": "a"}}
    calls = []

    def build(saver, pause):
        def advance(node, step):
            def apply(state):
                if state != dict(initial, step=step):
                    raise ValueError("unexpected_marker")
                calls.append(node)
                return {"step": step + 1}
            return apply

        graph = StateGraph(Marker)
        graph.add_node("seal", advance("seal", 0))
        graph.add_node("deliver", advance("deliver", 1))
        graph.add_edge(START, "seal")
        graph.add_edge("seal", "deliver")
        graph.add_edge("deliver", END)
        return graph.compile(checkpointer=saver, interrupt_after=["seal"] if pause else None)

    with tracing_context(enabled=False):
        first = build(open_saver("recovery"), True)
        first.invoke(initial, config, durability="sync")
        snapshot = first.get_state(config)
        paused = snapshot.next == ("deliver",) and snapshot.values == dict(initial, step=1) and calls == ["seal"]
        saver = open_saver("recovery")
        second = build(saver, False)
        latest = second.get_state(config)
        restored = latest.next == ("deliver",) and latest.values == dict(initial, step=1)
        foreign = saver.get_tuple({"configurable": {"thread_id": "thread", "scope": "b"}})
        other = saver.get_tuple({"configurable": {"thread_id": "other", "scope": "a"}})
        second.invoke(None, config, durability="sync")
        final = second.get_state(config)
        delivered = not final.next and final.values == dict(initial, step=2) and calls == ["seal", "deliver"]
        return {"paused": paused, "restored": restored, "delivered_once": delivered,
                "foreign_blocked": foreign is None, "other_thread_empty": other is None}


def _names(case):
    return f"measure_{case}_snapshots", f"measure_{case}_pending"


def _put(saver):
    from langgraph.checkpoint.base import empty_checkpoint

    config = {"configurable": {"thread_id": "sample", "checkpoint_ns": ""}}
    return saver.put(config, empty_checkpoint(), {"source": "input", "step": -1}, {})


def _indexes(db, open_saver):
    keys = [("thread_id", 1), ("checkpoint_ns", 1), ("checkpoint_id", -1)]
    pending = keys + [("task_id", 1), ("idx", 1)]
    left, right = _names("indexes")
    db[left].create_index(keys, unique=False)
    db[right].create_index(pending, unique=False)
    saver = open_saver("indexes")

    def unique(collection, expected):
        return any(list(i["key"].items()) == expected and i.get("unique") is True
                   for i in collection.list_indexes())

    return {"snapshot_unique": unique(saver.checkpoint_collection, keys),
            "pending_unique": unique(saver.writes_collection, pending)}


def _ttl(db, open_saver):
    from pymongo.errors import OperationFailure

    def indexed(collection, seconds):
        return any(i["key"] == {"created_at": 1} and i.get("expireAfterSeconds") == seconds
                   for i in collection.list_indexes())

    def counts(collections, query):
        return [c.count_documents(query) for c in collections]

    checks = {}
    groups = {}
    for key, seconds in (("zero", 0), ("positive", 3600)):
        saver = open_saver(key, ttl=seconds)
        config = _put(saver)
        saver.put_writes(config, [("marker", 1)], "expiry")
        pair = groups[key] = (saver.checkpoint_collection, saver.writes_collection)
        if counts(pair, {}) != [1, 1]:
            raise RuntimeError("incomplete_sample")
        checks[key + "_index"] = all(indexed(c, seconds) for c in pair)
        checks[key + "_dates"] = counts(pair, {"created_at": {"$type": "date"}}) == [1, 1]
        checks[key + "_reopened"] = open_saver(key, ttl=seconds).get_tuple(config) is not None

    try:
        open_saver("positive", ttl=7200)
    except OperationFailure as exc:
        if exc.code != 85:  # IndexOptionsConflict，不将鉴权或网络故障算作实证。
            raise
        checks["change_supported"] = False
    else:
        checks["change_supported"] = all(indexed(c, 7200) for c in groups["positive"])

    # 只回填正 TTL 两条合成记录的日期，等待真实 TTL 监视器删除，不主动删库或删记录。
    for collection in groups["positive"]:
        update = collection.update_one({}, {"$set": {"created_at": datetime(2000, 1, 1, tzinfo=UTC)}})
        if update.modified_count != 1:
            raise RuntimeError("missing_ttl_sample")
    deadline = monotonic() + 6
    while True:
        checks["positive_purged"] = counts(groups["positive"], {}) == [0, 0]
        if checks["positive_purged"] or monotonic() >= deadline:
            break
        sleep(.1)
    checks["zero_purged"] = counts(groups["zero"], {}) == [0, 0]
    return checks


def _writes(db, open_saver):
    from pymongo.errors import BulkWriteError

    saver = open_saver("writes")
    config = _put(saver)
    for _ in range(2):
        saver.put_writes(config, [("marker", 1)], "retry", task_path="a")
    retry = (saver.writes_collection.count_documents({}) == 1
             and saver.get_tuple(config).pending_writes == [("retry", "marker", 1)])
    # __error__ 使用固定负索引。第二次调用中首项可落盘，第二项与原路径冲突。
    saver.put_writes(config, [("__error__", "failed")], "collision", task_path="a")
    try:
        saver.put_writes(config, [("marker", 2), ("__error__", "failed")], "collision", task_path="b")
    except BulkWriteError as exc:
        errors = exc.details.get("writeErrors", [])
        if (exc.details.get("writeConcernErrors") or len(errors) != 1 or errors[0]["code"] != 11000
                or errors[0]["index"] != 1):
            raise
        remaining = saver.writes_collection.count_documents({"task_id": "collision", "task_path": "b"})
        return {"retry_stable": retry, "distinct_paths": False, "batch_atomic": remaining == 0}
    raise RuntimeError("expected_conflict_missing")


def _transaction(db, open_saver):
    saver = open_saver("transaction")
    control = db["measure_control"]
    with db.client.start_session() as session:
        session.start_transaction()
        control.insert_one({"_id": "control"}, session=session)
        if control.count_documents({}, session=session) != 1:
            raise RuntimeError("control_missing")
        # 官方接口没有 session 参数。在同一个 client 上验证实际回滚边界。
        saver.put_writes(_put(saver), [("marker", 1)], "control")
        for collection in (saver.checkpoint_collection, saver.writes_collection):
            if collection.count_documents({}) + collection.count_documents({}, session=session) != 1:
                raise RuntimeError("write_missing")
        session.abort_transaction()
    return {"control_rolled_back": control.count_documents({}) == 0,
            "snapshot_rolled_back": saver.checkpoint_collection.count_documents({}) == 0,
            "pending_rolled_back": saver.writes_collection.count_documents({}) == 0}


def measure(db):
    """只操作专用新集合。complete 表示测量完成，不表示满足准入。"""
    if type(db.name) is not str or not re.fullmatch(r"rag_lab_[a-f0-9]{32}", db.name):
        raise ValueError("invalid_lab")
    names = [n for key in ("recovery", "zero", "positive", "indexes", "writes", "transaction")
             for n in _names(key)] + ["measure_control"]
    if set(names).intersection(db.list_collection_names()):
        raise ValueError("collection_exists")
    report = {"checks": {}, "errors": {}, "risks": [], "complete": False, "release": False}
    try:
        from langgraph.checkpoint.mongodb import MongoDBSaver
        from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
        for name in names:
            db.create_collection(name)
    except Exception as exc:
        report["errors"]["setup"] = type(exc).__name__
        return report

    def open_saver(case, ttl=None):
        return MongoDBSaver(db.client, db.name, *_names(case), ttl=ttl,
                            serde=JsonPlusSerializer(allowed_msgpack_modules=[]))

    probes = {
        "recovery": (_recovery, "paused restored delivered_once foreign_blocked other_thread_empty"),
        "writes": (_writes, "retry_stable distinct_paths batch_atomic"),
        "transaction": (_transaction, "control_rolled_back snapshot_rolled_back pending_rolled_back"),
        "indexes": (_indexes, "snapshot_unique pending_unique"),
        "ttl": (_ttl, "zero_index zero_dates zero_reopened positive_index positive_dates positive_reopened "
                      "change_supported positive_purged zero_purged"),
    }
    for name, (probe, expected) in probes.items():
        try:
            checks = probe(db, open_saver)
            if checks.keys() != set(expected.split()) or any(type(v) is not bool for v in checks.values()):
                report["errors"][name] = "invalid_measurement"
                continue
            report["checks"][name] = checks
            report["risks"].extend(f"{name}.{key}" for key, passed in checks.items() if not passed)
        except Exception as exc:
            report["errors"][name] = type(exc).__name__
    report["complete"] = report["checks"].keys() == probes.keys()
    return report
