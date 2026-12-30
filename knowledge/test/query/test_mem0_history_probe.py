"""TEST-396 / SC-396 只检查本机实验的运行边界。基础测试不导入外部包。"""
from contextlib import contextmanager
import json
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest


VERSIONS = {"mem0ai": "2.2.1", "qdrant-client": "1.20.1", "pydantic": "2.13.3", "numpy": "1.26.4"}


def test_history_probe_explicit():
    from knowledge.test.query import mem0_history_probe as probe

    assert probe.main([]) == 2
    assert probe.main(["--synthetic"]) == 2
    assert probe.main(["--real", "somewhere"]) == 2
    assert "mem0" not in sys.modules


@pytest.mark.parametrize("option", ["isolated", "dont_write_bytecode", "no_site", *VERSIONS, "missing", "valid"])
def test_history_probe_runtime(option):
    from knowledge.test.query import mem0_history_probe as probe

    flags = dict(isolated=1, dont_write_bytecode=1, no_site=1)
    versions = VERSIONS.copy()
    if option in flags:
        flags[option] = 0
    elif option == "missing":
        versions.pop("mem0ai")
    elif option in versions:
        versions[option] = "other"
    assert probe.permitted(SimpleNamespace(**flags), versions) is (option == "valid")


@pytest.mark.parametrize("event", ["socket.connect", "socket.getaddrinfo", "socket.sendto", "socket.sendmsg",
                                   "socket.bind", "subprocess.Popen", "os.system", "os.startfile", "os.spawn"])
def test_history_probe_offline(event):
    from knowledge.test.query import mem0_history_probe as probe

    blocked = []
    audit = probe.offline(blocked)
    with pytest.raises(RuntimeError, match="^offline$"):
        audit(event, ("synthetic",))
    assert blocked == [event]
    audit("import", ())
    assert blocked == [event]


@pytest.mark.parametrize("name", [".env", ".ENV", "nested/.env.local"])
def test_history_probe_environment(name):
    from knowledge.test.query import mem0_history_probe as probe

    blocked = []
    with pytest.raises(RuntimeError, match="^offline$"):
        probe.offline(blocked)("open", (name, "r", 0))
    assert blocked == ["open"]


class Store:
    def __init__(self, fault):
        self.fault = fault
        self.values = {}
        self.events = {}
        self.deleted = []
        self.count = 0

    @contextmanager
    def open(self):
        self.count += 1
        if self.count == 2 and self.fault == "reopen":
            raise OSError("synthetic detail")
        if self.count == 2 and self.fault == "lost":
            self.values.clear()
        if self.count == 2 and self.fault == "memory":
            self.events.clear()
        yield self

    def add(self, text, *, infer, **scope):
        assert infer is False and set(scope) == {"user_id", "run_id"}
        key = str(len(self.values) + 1)
        self.values[key] = dict(id=key, memory=text, **scope)
        self.events[key] = [dict(memory_id=key, event="ADD", old_memory=None, new_memory=text)]
        return {"results": [{"id": key}]}

    def update(self, key, *, text):
        row = self.values[key]
        old = row["memory"]
        if self.fault != "unchanged":
            row["memory"] = text
        self.events[key].append(dict(memory_id=key, event="UPDATE", old_memory=old, new_memory=text))

    def delete(self, key):
        self.deleted.append(key)
        row = self.values[key]
        if self.fault != "undeleted":
            self.values.pop(key)
        self.events[key].append(dict(memory_id=key, event="DELETE", old_memory=row["memory"], new_memory=None))
        if self.fault == "cross":
            self.values.clear()

    def history(self, key):
        if self.fault == "history":
            return [{"memory_id": "wrong", "old_memory": "unrelated"}]
        return self.events.get(key, [])

    def get(self, key):
        return self.values.get(key)

    def get_all(self, *, filters):
        rows = [v for v in self.values.values() if self.fault == "leak" or
                all(v[k] == x for k, x in filters.items())]
        if self.fault == "duplicate":
            rows += rows
        return {"results": rows}


@pytest.mark.parametrize("backend", ["file", "memory"])
def test_mem0_history_probe_lifecycle(backend):
    """TEST-397 / SC-397 两个对照持久保留，只删除一条自己的合成记录。"""
    from knowledge.test.query import mem0_history_probe as probe

    sdk = Store(backend)
    values = ("SYNTH_OLD", "SYNTH_NEW")
    row = probe.measure(sdk.open, values)
    assert row == {"current_absent": True, "reopened_absent": True, "controls": 2,
                   "history_before_close": 3, "history_after_reopen": 3 if backend == "file" else 0,
                   "markers_before_close": 2, "markers_after_reopen": 2 if backend == "file" else 0}
    assert sdk.count == 2 and len(sdk.deleted) == 1 and len(sdk.values) == 2
    assert all(text not in json.dumps(row) for text in values)


@pytest.mark.parametrize("fault", ["reopen", "lost", "unchanged", "undeleted", "cross", "history", "leak",
                                   "duplicate"])
def test_mem0_history_probe_bad_result(fault):
    """TEST-397 / SC-397 任何缺失或作用域混淆均不允许报告实验通过。"""
    from knowledge.test.query import mem0_history_probe as probe

    with pytest.raises((ValueError, OSError)):
        probe.measure(Store(fault).open, ("SYNTH_OLD", "SYNTH_NEW"))


def test_mem0_history_probe_files(tmp_path):
    """TEST-398 / SC-398 分开统计历史库、向量库和其余文件，只读本次合成标记。"""
    from knowledge.test.query import mem0_history_probe as probe

    book = tmp_path / "history.db"
    book.write_bytes(b"exampleOLD_VALUE")
    folder = tmp_path / "vectors"
    folder.mkdir()
    (folder / "data").write_bytes(b"NEW_VALUE" + b"a" * 80000 + b"OLD_VALUE")
    (tmp_path / "side").write_bytes(b"none")
    result = probe.scan(tmp_path, ("OLD_VALUE", "NEW_VALUE"))
    assert result == {"history_hits": 1, "vector_hits": 2, "other_hits": 0, "checked_files": 3,
                      "original_in_vectors": True, "revision_in_vectors": True}
    assert book.read_bytes() == b"exampleOLD_VALUE"


def test_mem0_history_probe_foreign_file(tmp_path):
    """TEST-398 / SC-398 不能由实验根目录内的硬链接读到其它路径。"""
    from knowledge.test.query import mem0_history_probe as probe

    outside = tmp_path / "unrelated"
    outside.write_bytes(b"synthetic")
    lab = tmp_path / "lab"
    lab.mkdir()
    (lab / "alias").hardlink_to(outside)
    with pytest.raises(ValueError, match="^unsafe_scan$"):
        probe.scan(lab, ("OLD_VALUE", "NEW_VALUE"))


@pytest.mark.parametrize("fault", ["extra", "missing", "blocked", "flag", "count", "wrong", "zero",
                                   "negative", "bool", "unchecked", "excess", "partial", "inconsistent", "coerce", "valid"])
def test_mem0_history_probe_report(fault):
    """TEST-398 / SC-398 只有完整、纯计数且无外部事件的双侧报告可标实验完成，业务始终关闭。"""
    from knowledge.test.query import mem0_history_probe as probe

    history = dict(current_absent=True, reopened_absent=True, controls=2, history_before_close=3,
                   history_after_reopen=3, markers_before_close=2, markers_after_reopen=2,
                   history_hits=2, vector_hits=0, original_in_vectors=False,
                   revision_in_vectors=False, other_hits=0, checked_files=4)
    data = {"file": history, "memory": dict(history, history_after_reopen=0, markers_after_reopen=0,
                                            history_hits=0)}
    if fault == "partial":
        del data["memory"]
    elif fault == "missing":
        del history["history_hits"]
    else:
        history.update({"extra": dict(detail="not public"), "flag": dict(current_absent=1),
                        "count": dict(controls=1), "wrong": dict(reopened_absent=False),
                        "zero": dict(history_before_close=0, markers_before_close=0),
                        "negative": dict(other_hits=-1), "bool": dict(history_hits=True),
                        "unchecked": dict(checked_files=0), "excess": dict(vector_hits=3), "inconsistent": dict(vector_hits=1),
                        "coerce": dict(original_in_vectors=0)}.get(fault, {}))
    if fault != "valid":
        with pytest.raises(ValueError):
            probe.report(data, ["network"] if fault == "blocked" else [])
        return
    assert probe.report(data, []) == {"measured": True, "external_events": 0, "real_writes": False,
                                      "physical_erasure_verified": False, "rows": data}


@pytest.mark.parametrize("old,new", [(False, False), (False, True), (True, False), (True, True)])
def test_history_probe_old_and_new(tmp_path, old, new):
    """TEST-398 / SC-398 按标记区分更正前后，禁止输出标记本身。"""
    from knowledge.test.query import mem0_history_probe as probe

    directory = tmp_path / "vectors"
    directory.mkdir()
    tags = ("OLD_MARK", "NEW_MARK")
    (directory / "data").write_bytes(((tags[0] if old else "") + (tags[1] if new else "")).encode())
    result = probe.scan(tmp_path, tags)
    assert result["vector_hits"] == int(old) + int(new)
    assert result.get("original_in_vectors") is old and result.get("revision_in_vectors") is new
    assert not any(tag in json.dumps(result) for tag in tags)
