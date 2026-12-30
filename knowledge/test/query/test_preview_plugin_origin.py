"""测试启动器的真实子进程探针。插件替身只在临时目录和内存数据库中运行。"""
import os
from pathlib import Path
import sys

import pytest

from knowledge.test.query import preview_launcher as launch


PLUGINS = {
    "langgraph-checkpoint-sqlite": "langgraph/checkpoint/sqlite",
    "aiosqlite": "aiosqlite",
    "sqlite-vec": "sqlite_vec",
}
PINS = dict(line.split("==") for line in (launch.ROOT / "knowledge/test/recovery/requirements.txt")
            .read_text(encoding="utf8").splitlines() if line and not line.startswith("#"))
SAVER = """
from contextlib import contextmanager, closing
import sqlite3

class SqliteSaver:
    def __init__(self, db):
        self.db = db

    @classmethod
    @contextmanager
    def from_conn_string(cls, path):
        assert path == ":memory:"
        with closing(sqlite3.connect(path)) as db:
            yield cls(db)

    def setup(self):
        self.db.execute("CREATE TABLE checks (id INTEGER)")
"""


def _write(path, source):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(source, encoding="utf8")


def _install(root, name, module, *, fault="", fallback=None):
    version = "0.0.0" if fault == "version" else PINS[name]
    info = name.replace("-", "_") + "-" + version + ".dist-info"
    metadata = (fallback if fault == "metadata" else root) / info
    entry = module + "/__init__.py"
    package = (fallback if fault == "module" else root) / entry
    declared = "other-package" if fault == "name" else name
    _write(metadata / "METADATA", f"Metadata-Version: 2.1\nName: {declared}\nVersion: {version}\n")
    records = [info + "/METADATA", info + "/RECORD"]
    if fault != "record":
        records.append(entry)
    _write(metadata / "RECORD", "".join(f"{p},,\n" for p in records))
    source = SAVER if name == "langgraph-checkpoint-sqlite" else ""
    if fault == "setup":
        source += "\nSqliteSaver.setup = None\n"
    if fault == "redirect":
        source += "\n__file__ = 'different_entry.py'\n"
    _write(package, source)


@pytest.fixture
def paths(tmp_path, monkeypatch):
    monkeypatch.setattr(launch, "LOCAL", tmp_path / "中文 预览")
    return launch.LOCAL / "sqlite", tmp_path / "其他环境"


def _probe():
    return launch.sqlite_ok(Path(sys.executable), launch.environment(18766))


@pytest.mark.parametrize("fault,expected", [("", True), ("version", False), ("setup", False)])
def test_preview_plugin_origin(paths, fault, expected):
    """TEST-204 / SC-204 仅指定覆盖目录的三个固定版本插件可参与真实内存建表探针。"""
    root, _ = paths
    for name, module in PLUGINS.items():
        _install(root, name, module, fault=fault if name == "langgraph-checkpoint-sqlite" else "")
    assert _probe() is expected


@pytest.mark.parametrize("package", PLUGINS)
@pytest.mark.parametrize("fault", ["metadata", "module", "record", "redirect", "name"])
def test_plugin_files_and_metadata_must_agree(paths, monkeypatch, package, fault):
    root, fallback = paths
    for name, module in PLUGINS.items():
        _install(root, name, module, fault=fault if name == package else "", fallback=fallback)
    # 模拟基础解释器也有同版插件。启动器收到的 PYTHONPATH 始终保持正确。
    run = launch.subprocess.run

    def with_fallback(args, **options):
        script = f"import sys\nsys.path.append({str(fallback)!r})\n" + args[-1]
        return run([*args[:-1], script], **options)

    monkeypatch.setattr(launch.subprocess, "run", with_fallback)
    assert not _probe()


@pytest.mark.parametrize("kind", ["metadata", "module"])
@pytest.mark.parametrize("name,module", [
    ("langgraph", "langgraph/graph"), ("langgraph-checkpoint", "langgraph/checkpoint/base"),
])
def test_overlay_does_not_shadow_graph(paths, kind, name, module):
    root, _ = paths
    for plugin, folder in PLUGINS.items():
        _install(root, plugin, folder)
    if kind == "metadata":
        _install(root, name, "unused")
    else:
        _write(root / module / "__init__.py", "")
    assert not _probe()


@pytest.mark.parametrize("namespace", ["langgraph", "langgraph/checkpoint"])
def test_overlay_must_preserve_namespace(paths, namespace):
    root, _ = paths
    for name, module in PLUGINS.items():
        _install(root, name, module)
    _write(root / namespace / "__init__.py",
           "from pkgutil import extend_path\n__path__ = extend_path(__path__, __name__)\n")
    assert not _probe()


@pytest.mark.parametrize("override", ["different", "extra", "missing"])
def test_only_designated_path(paths, override):
    root, other = paths
    for name, module in PLUGINS.items():
        _install(other if override == "different" else root, name, module)
    env = launch.environment(18766)
    if override == "missing":
        env.pop("PYTHONPATH")
    elif override == "extra":
        env["PYTHONPATH"] += os.pathsep + str(other)
    else:
        env["PYTHONPATH"] = str(other)
    assert not launch.sqlite_ok(Path(sys.executable), env)
    assert "PYTHONPATH" not in launch.environment(18765)
