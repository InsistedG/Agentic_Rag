"""TEST-213 / SC-213 只验离线守卫，不启动 mongod、不依赖 MongoDB 插件。"""
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.fixture
def owned(tmp_path):
    dbpath = tmp_path / "临时 目录" / "db"
    dbpath.mkdir(parents=True)
    port = 54217
    name = "rag_lab_" + "a" * 32
    config = {"net": {"bindIp": "127.0.0.1", "port": port},
              "replication": {"replSet": name}, "storage": {"dbPath": str(dbpath)}}
    process = SimpleNamespace(pid=1877, poll=lambda: None)
    return dict(path=dbpath, port=port, name=name, process=process,
                status={"pid": 1877, "version": "8.0.40"}, config=config)


def test_mongo_lab_guard_owned(owned):
    """TEST-213 / SC-213 仅接受已启动的当前隔离实例，不能接收外部连接信息。"""
    from knowledge.test.recovery.mongo_lab import verify_instance, parse_args

    verify_instance(**owned)
    for args in ([], ["--port", "27017"], ["--uri", "connection"], ["--mongod", "x", "--dbpath", "db"]):
        with pytest.raises(SystemExit):
            parse_args(args)


@pytest.mark.parametrize("field,invalid", [
    ("pid", 1700), ("pid", "1877"), ("version", "8.0.39"), ("version", None), ("bindIp", "0.0.0.0"),
    ("bindIp", "127.0.0.1,::1"), ("bindIp", "localhost"), ("bindIpAll", True), ("port", 27017),
    ("port", "54217"), ("dbPath", "db"), ("dbPath", "elsewhere"), ("replSet", "other"),
    ("process", None), ("name", "business"), ("exit", 0), ("status", {}), ("config", {}),
])
def test_mongo_lab_guard_foreign_instance(owned, field, invalid):
    from knowledge.test.recovery.mongo_lab import verify_instance

    if field == "exit":
        owned["process"].poll = lambda: invalid
    elif field in owned["status"]:
        owned["status"][field] = invalid
    elif field in ("bindIp", "bindIpAll", "port"):
        owned["config"]["net"][field] = invalid
    elif field == "dbPath":
        owned["config"]["storage"][field] = invalid
    elif field == "replSet":
        owned["config"]["replication"][field] = invalid
    elif field == "name":
        owned["name"] = owned["config"]["replication"]["replSet"] = invalid
    else:
        owned[field] = invalid
    with pytest.raises(ValueError):
        verify_instance(**owned)


@pytest.mark.parametrize("patch", [
    {"hosts": ["127.0.0.1:54217", "example.invalid:27017"]}, {"hosts": []},
    {"setName": "other"}, {"isWritablePrimary": False}, {"arbiters": ["example.invalid:27017"]},
    {"passives": ["example.invalid:27017"]}, {"me": "other"}, {"primary": "other"},
])
def test_mongo_lab_guard_primary(owned, patch):
    from knowledge.test.recovery.mongo_lab import verify_primary

    address = "127.0.0.1:54217"
    info = dict(isWritablePrimary=True, setName=owned["name"], hosts=[address], me=address, primary=address)
    verify_primary(info, owned["port"], owned["name"])
    with pytest.raises(ValueError):
        verify_primary(info | patch, owned["port"], owned["name"])


def test_mongo_lab_guard_executable(tmp_path):
    from knowledge.test.recovery.mongo_lab import verified_program

    fake = tmp_path / "mongod.exe"
    fake.write_bytes(b"not a database")
    for path in (fake, tmp_path, Path("mongod.exe"), tmp_path / "absent.exe"):
        with pytest.raises(ValueError):
            verified_program(path)


@pytest.mark.parametrize("pid,owner", [(1877, "1877"), (1855, "1877"), (1877, "1877\n1878"), (1877, "unknown")])
def test_mongo_lab_guard_before_connect(pid, owner, monkeypatch):
    from knowledge.test.recovery import mongo_lab

    process = SimpleNamespace(pid=pid, poll=lambda: None)
    monkeypatch.setattr(mongo_lab, "_listener_pid", lambda port: owner)
    if owner == str(pid):
        mongo_lab.wait_for_owned_socket(process, 54217)
    else:
        with pytest.raises(ValueError):
            mongo_lab.wait_for_owned_socket(process, 54217)
    process.poll = lambda: 1
    with pytest.raises(ValueError):
        mongo_lab.wait_for_owned_socket(process, 54217)


@pytest.mark.parametrize("bad", ["business", "rag_lab_", "rag_lab_" + "a" * 31, "rag_lab_" + "B" * 32])
def test_mongo_lab_guard_lease_database(bad):
    from knowledge.test.recovery.mongo_lab import lease_control

    with pytest.raises(ValueError):
        lease_control(SimpleNamespace(name=bad))


@pytest.mark.parametrize("fault", ["", "missing", "read_only", "fenced", "current", "type", "extra"])
def test_mongo_lab_guard_lease_comparison(fault):
    from knowledge.test.recovery.mongo_lab import lease_matches

    rows = {
        "read_only": dict(write_conflict=False, committed=1, epoch=2),
        "fenced": dict(write_conflict=True, committed=0, epoch=2),
        "current": dict(write_conflict=False, committed=1, epoch=1),
    }
    if fault in rows:
        rows[fault]["committed"] ^= 1
    elif fault == "missing":
        del rows["current"]
    elif fault == "type":
        rows["fenced"]["committed"] = False
    elif fault == "extra":
        rows["other"] = {}
    assert lease_matches(rows) is (not fault)


@pytest.mark.parametrize("bad", ["pymongo", "langgraph", "langgraph-checkpoint", "langgraph-checkpoint-mongodb",
                                 "langchain-mongodb"])
def test_mongo_lab_guard_versions(bad):
    from knowledge.test.recovery.mongo_lab import plugin_versions

    versions = {"pymongo": "4.17.0", "langgraph": "1.2.2", "langgraph-checkpoint": "4.1.1",
                "langgraph-checkpoint-mongodb": "0.5.0", "langchain-mongodb": "0.11.0"}
    assert plugin_versions(versions.__getitem__) == versions
    versions[bad] = "unverified"
    with pytest.raises(ValueError):
        plugin_versions(versions.__getitem__)
