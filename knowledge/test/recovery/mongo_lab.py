"""显式调用的 Windows 临时副本集实验。没有外部服务器、库名、端口或数据目录参数。"""
from argparse import ArgumentParser
from contextlib import contextmanager
from hashlib import file_digest
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from uuid import uuid4


# MongoDB 官方 Windows x86_64 8.0.40 Community ZIP 内 bin/mongod.exe。
_PROGRAM = "5dbbe39532f8b6d7b97159b918c283ab0ddb86f09a2c836b10bab2b01fff7da0"
_VERSION = "8.0.40"


def parse_args(argv):
    parser = ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--mongod", type=Path, required=True)
    return parser.parse_args(argv)


def verified_program(path):
    if (not path.is_absolute() or path.drive.startswith("\\\\") or path.name != "mongod.exe"
            or not path.is_file() or path.resolve(strict=True) != path):
        raise ValueError("invalid_program")
    with path.open("rb") as stream:
        if file_digest(stream, "sha256").hexdigest() != _PROGRAM:
            raise ValueError("unverified_program")
    return path


def verify_instance(*, path, port, name, process, status, config):
    """在副本集初始化、写入及关机之前核对进程真实归属。"""
    net = config.get("net", {})
    if (not process or process.poll() is not None or status.get("pid") != process.pid
            or status.get("version") != _VERSION or net.get("bindIp") != "127.0.0.1"
            or net.get("bindIpAll") or net.get("port") != port
            or not re.fullmatch("rag_lab_[a-f0-9]{32}", name)
            or config.get("replication", {}).get("replSet") != name
            or config.get("storage", {}).get("dbPath") != str(path)):
        raise ValueError("unexpected_mongod")


def verify_primary(info, port, name):
    local = f"127.0.0.1:{port}"
    if (info.get("setName") != name or info.get("hosts") != [local]
            or info.get("primary") != local or info.get("me") != local
            or info.get("arbiters") or info.get("passives") or info.get("isWritablePrimary") is not True):
        raise ValueError("unexpected_replica_set")


def _listener_pid(port):
    ps = Path(os.environ["SYSTEMROOT"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    cmd = (f"Get-NetTCPConnection -LocalAddress 127.0.0.1 -LocalPort {int(port)} "
           "-State Listen -ErrorAction SilentlyContinue | Select-Object -ExpandProperty OwningProcess")
    result = subprocess.run([str(ps), "-NoProfile", "-NonInteractive", "-Command", cmd],
                            capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW, timeout=10)
    return result.stdout.decode("ascii").strip()


def wait_for_owned_socket(process, port):
    deadline = monotonic() + 20
    while process.poll() is None and monotonic() < deadline:
        owner = _listener_pid(port)
        if owner:
            if owner == str(process.pid) and process.poll() is None:
                return
            break
        sleep(.2)
    raise ValueError("unverified_listener")


@contextmanager
def _local_replica(executable):
    from pymongo import MongoClient
    from pymongo.errors import AutoReconnect

    with TemporaryDirectory(prefix="checkpoint-lab-") as folder:
        root = Path(folder).resolve(strict=True)
        path = root / "db"
        path.mkdir()
        name = "rag_lab_" + uuid4().hex
        with socket.socket() as local:
            local.bind(("127.0.0.1", 0))
            port = local.getsockname()[1]
        args = [str(verified_program(executable)), "--dbpath", str(path), "--bind_ip", "127.0.0.1",
                "--port", str(port), "--replSet", name, "--oplogSize", "50", "--wiredTigerCacheSizeGB", "0.25",
                "--setParameter", "ttlMonitorSleepSecs=1", "--setParameter", "diagnosticDataCollectionEnabled=false",
                "--logpath", str(root / "server.log")]
        process = subprocess.Popen(args, cwd=root, creationflags=subprocess.CREATE_NO_WINDOW,
                                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            wait_for_owned_socket(process, port)
            with MongoClient("127.0.0.1", port, directConnection=True, serverSelectionTimeoutMS=15000,
                             connectTimeoutMS=2000, socketTimeoutMS=15000, retryWrites=False) as client:
                def guard():
                    verify_instance(path=path, port=port, name=name, process=process,
                                    status=client.admin.command("serverStatus"),
                                    config=client.admin.command("getCmdLineOpts")["parsed"])

                guard()
                client.admin.command("replSetInitiate", {
                    "_id": name, "members": [{"_id": 0, "host": f"127.0.0.1:{port}"}],
                })
                deadline = monotonic() + 25
                while monotonic() < deadline:
                    if client.admin.command("hello").get("isWritablePrimary"):
                        break
                    sleep(.2)
                guard()
                verify_primary(client.admin.command("hello"), port, name)
                try:
                    # 初始化前的连接池可能仍将本机识别为不支持事务的未初始化节点。
                    with MongoClient("127.0.0.1", port, directConnection=True, replicaSet=name,
                                     serverSelectionTimeoutMS=10000, socketTimeoutMS=15000,
                                     retryWrites=False) as primary:
                        verify_primary(primary.admin.command("hello"), port, name)
                        yield primary[name]
                finally:
                    guard()
                    try:
                        client.admin.command("shutdown", force=True, timeoutSecs=1)
                    except AutoReconnect:
                        pass
        finally:
            try:
                process.wait(timeout=8)
            except subprocess.TimeoutExpired:
                process.terminate()
                process.wait(timeout=10)


def lease_control(db):
    """对照快照读与条件更新。并发撤销发生在事务内读取之后、写入标记之前。"""
    if not re.fullmatch("rag_lab_[a-f0-9]{32}", db.name):
        raise ValueError("unexpected_database")
    from pymongo.errors import OperationFailure
    from pymongo.read_concern import ReadConcern

    tasks = db.create_collection("control_lease")
    marks = db.create_collection("control_marks")
    results = {}
    with db.client.start_session() as session:
        for case in ("read_only", "fenced", "current"):
            lease = {"_id": case, "epoch": 1, "active": True}
            tasks.insert_one(dict(lease))
            conflict = False
            try:
                with session.start_transaction(read_concern=ReadConcern("snapshot")):
                    if not tasks.find_one(lease, session=session):
                        raise RuntimeError("missing_fixture")
                    if case != "current":
                        revoked = tasks.update_one(lease, {"$set": {"active": False}, "$inc": {"epoch": 1}})
                        if revoked.modified_count != 1:
                            raise RuntimeError("cancel_failed")
                    marks.insert_one({"_id": case, "epoch": 1}, session=session)
                    if case != "read_only":
                        updated = tasks.update_one(lease, {"$inc": {"writes": 1}}, session=session)
                        if updated.modified_count != 1:
                            raise RuntimeError("lease_rejected")
            except OperationFailure as exc:
                if case != "fenced" or exc.code != 112:
                    raise
                conflict = True
            results[case] = {"write_conflict": conflict, "committed": marks.count_documents({"_id": case}),
                             "epoch": tasks.find_one({"_id": case})["epoch"]}
    return results


def plugin_versions(version):
    expected = {"pymongo": "4.17.0", "langgraph": "1.2.2", "langgraph-checkpoint": "4.1.1",
                "langgraph-checkpoint-mongodb": "0.5.0", "langchain-mongodb": "0.11.0"}
    actual = {name: version(name) for name in expected}
    if actual != expected:
        raise ValueError("plugin_versions_changed")
    return actual


def lease_matches(rows):
    expected = {
        "read_only": dict(write_conflict=False, committed=1, epoch=2),
        "fenced": dict(write_conflict=True, committed=0, epoch=2),
        "current": dict(write_conflict=False, committed=1, epoch=1),
    }
    return json.dumps(rows, sort_keys=True) == json.dumps(expected, sort_keys=True)


def main(argv):
    args = parse_args(argv)
    if sys.platform != "win32" or not sys.flags.isolated:
        raise RuntimeError("isolated_windows_required")
    for key in tuple(os.environ):
        if key.upper() not in {"SYSTEMROOT", "WINDIR", "PATH", "PATHEXT", "COMSPEC", "TEMP", "TMP"}:
            os.environ.pop(key)
    os.environ.update(PYTHON_DOTENV_DISABLED="1", LANGGRAPH_STRICT_MSGPACK="true",
                      LANGSMITH_TRACING="false", LANGCHAIN_TRACING_V2="false", LANGCHAIN_TRACING="false")
    from importlib.metadata import version
    versions = plugin_versions(version)
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
    from knowledge.test.recovery.mongo_cases import measure

    with _local_replica(args.mongod) as db:
        leases = lease_control(db)
        saver = measure(db)
    complete = lease_matches(leases) and saver["complete"] is True and saver["release"] is False
    print(json.dumps({"server": _VERSION, "packages": versions, "primary": True,
                      "leases": leases, "saver": saver, "complete": complete, "release": False}))
    return 0 if complete else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
