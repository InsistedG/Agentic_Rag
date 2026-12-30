"""SC-336 / TEST-336 独立预览的预热、准入与资源生命周期。"""
from contextlib import contextmanager
from importlib import metadata
from pathlib import Path
import sys
from types import SimpleNamespace as NS
from unittest.mock import Mock

import pytest

from knowledge.test.query import (
    agent_preview, bge_live_preview, bge_live_runtime, bge_milvus_index, bge_milvus_store,
    bge_probe, preview_launcher, qwen_planner, qwen_probe,
)
from knowledge.test.query.bge_cases import cases
from knowledge.tools import reranker_utils


def module():
    from knowledge.test.query import qwen_lite_preview
    return qwen_lite_preview


@pytest.fixture
def runtime(isolated, monkeypatch, tmp_path):
    trace = []
    lab = NS(root=tmp_path, qwen=tmp_path / "qwen", trace=trace, fault=None)
    llm = NS(records=[])
    ranker = object()
    data = object()
    index = NS(_documents=object(), search_log=[])
    client = object()

    def stage(name):
        trace.append(name)
        if lab.fault == name:
            raise RuntimeError("PRIVATE")

    @contextmanager
    def database():
        stage("database")
        try:
            yield client
        finally:
            stage("close")

    @contextmanager
    def restrictions():
        stage("scope")
        try:
            yield
        finally:
            stage("restore")

    def evaluate(planner, scoped):
        assert planner is llm and scoped is True and "scope" in trace
        stage("evaluate")
        for key in cases():
            llm.records.append(dict(case=key, scoped=True))
        if lab.fault == "swapped":
            llm.records[-1] = llm.records[0]
        if lab.fault == "unscoped":
            llm.records[-1]["scoped"] = False
        if lab.fault == "extra":
            llm.records.append(llm.records[0])
        counts = dict(total=5, schema=5, coverage=5, dag=5, authorized=5, accepted=5)
        if lab.fault in counts:
            counts[lab.fault] = 4
        if lab.fault == "float_count":
            counts["authorized"] = 5.0
        return dict(counts=counts)

    def factory(patch, origin, actual, model, *, planner):
        assert (actual is index and planner is llm and model is ranker
                and origin == "http://127.0.0.1:18771" and patch is monkeypatch)
        assert not planner.records and "restore" not in trace
        stage("app")
        return "app"

    def serve(factory, port, lifetime):
        assert port == 18771 and lifetime == 28800
        assert factory(monkeypatch, "http://127.0.0.1:18771") == "app"
        stage("serve")
        for n in range(100):
            llm.records.append(n)
            index.search_log.append(n)
        assert len(llm.records) <= 5 and len(index.search_log) <= 5

    versions = {"pymilvus": "2.6.12", "milvus-lite": "3.2.2", "faiss-cpu": "1.10.0"}
    monkeypatch.setattr(metadata, "version", lambda key: "wrong" if lab.fault == key else versions[key])
    monkeypatch.setattr(bge_probe, "check_models", lambda root: stage("weights"))
    monkeypatch.setattr(bge_probe, "worker", lambda mode, root, temp: stage(mode) or data)
    monkeypatch.setattr(sys, "addaudithook", lambda hook: stage("offline") if hook is bge_probe._offline else None)
    monkeypatch.setattr(qwen_planner.QwenPlanner, "load", lambda path: stage("load") or llm)
    monkeypatch.setattr(qwen_planner, "scoped_prompt", restrictions)
    monkeypatch.setattr(qwen_probe, "_group", evaluate)
    monkeypatch.setattr(reranker_utils, "get_reranker_model", lambda: stage("reranker") or ranker)
    monkeypatch.setattr(bge_live_runtime, "warmup", lambda model: stage("warmup"))
    monkeypatch.setattr(bge_milvus_store, "open_lite", database)
    monkeypatch.setattr(bge_milvus_index, "LiteIndex",
                        lambda payload, db: stage("index") or (payload is data and db is client and index))
    monkeypatch.setattr(bge_milvus_store, "load_corpus",
                        lambda db, docs: stage("write") if db is client and docs is index._documents else None)
    monkeypatch.setattr(bge_live_preview, "create_qwen_preview", factory, raising=False)
    monkeypatch.setattr(agent_preview, "serve", serve)
    return lab


def test_scoped_until_server_exits(runtime):
    module().run(runtime.root, runtime.qwen, "temp", 28800)
    assert runtime.trace == ["weights", "encode-delivery", "offline", "load", "scope", "evaluate",
                             "reranker", "warmup", "database", "index", "write", "app", "serve",
                             "close", "restore"]


@pytest.mark.parametrize("fault", [
    "pymilvus", "milvus-lite", "faiss-cpu", "weights", "encode-delivery", "offline", "load",
    "scope", "evaluate", "total", "schema", "coverage", "dag", "authorized", "accepted",
    "swapped", "unscoped", "extra", "float_count", "reranker", "warmup", "database", "index", "write", "app", "serve",
])
def test_fails_closed_and_releases(runtime, fault):
    runtime.fault = fault
    with pytest.raises((RuntimeError, ValueError)):
        module().run(runtime.root, runtime.qwen, "temp", 28800)
    assert ("serve" in runtime.trace) == (fault == "serve")
    assert ("close" in runtime.trace) == (fault in {"index", "write", "app", "serve"})
    assert ("restore" in runtime.trace) == ("scope" in runtime.trace and fault != "scope")


@pytest.mark.parametrize("lifetime", [0, True, 28801, 1.0, None])
def test_invalid_duration_before_start(runtime, lifetime):
    with pytest.raises(ValueError):
        module().run(runtime.root, runtime.qwen, "temp", lifetime)
    assert not runtime.trace


@pytest.fixture
def entry(tmp_path, monkeypatch, isolated):
    host = module()
    local = tmp_path / "local"
    local.mkdir()
    monkeypatch.setattr(preview_launcher, "LOCAL", local)
    monkeypatch.setattr(host, "sys", NS(flags=NS(isolated=True), path=[], stderr=sys.stderr))
    monkeypatch.setattr(host, "os", NS(environ={"PRIVATE": "PRIVATE", "PATH": "system"}))
    monkeypatch.setattr(host, "run", Mock())
    return NS(host=host, lock=local / "qwen-service.lock", local=local,
              args=[str(local), "--qwen", str(local), "--packages", str(local), "--lifetime", "28800"])


@pytest.mark.parametrize("fault", ["", "busy", "error", "interrupt"])
def test_lock_environment_and_cleanup(entry, fault, capsys):
    seen = []
    def run(root, qwen, temp, lifetime):
        assert "PRIVATE" not in entry.host.os.environ
        assert entry.host.os.environ["TRANSFORMERS_OFFLINE"] == "1"
        assert entry.host.os.environ["PYTHON_DOTENV_DISABLED"] == "1"
        assert root == qwen == entry.local and Path(temp).is_dir() and lifetime == 28800
        seen.append(Path(temp))
        with preview_launcher.single_start(entry.lock) as acquired:
            assert not acquired
        if fault == "error":
            raise RuntimeError("PRIVATE")
        if fault == "interrupt":
            raise KeyboardInterrupt
    entry.host.run.side_effect = run
    if fault == "busy":
        with preview_launcher.single_start(entry.lock) as acquired:
            assert acquired and entry.host.main(entry.args) == 1
    elif fault == "interrupt":
        with pytest.raises(KeyboardInterrupt):
            entry.host.main(entry.args)
    else:
        assert entry.host.main(entry.args) == int(bool(fault))
    assert len(seen) == int(fault != "busy") and not any(p.exists() for p in seen)
    with preview_launcher.single_start(entry.lock) as released:
        assert released
    assert "PRIVATE" not in capsys.readouterr().err


@pytest.mark.parametrize("index", [0, 2, 4])
@pytest.mark.parametrize("invalid", ["relative", "//remote/unused", "unknown"])
def test_reject_nonlocal_or_missing_before_plugins(entry, index, invalid):
    entry.args[index] = str(entry.local / "missing") if invalid == "unknown" else invalid
    assert entry.host.main(entry.args) == 1
    assert str(entry.local) not in entry.host.sys.path
    entry.host.run.assert_not_called()


def test_requires_isolated_python(entry):
    entry.host.sys.flags.isolated = False
    assert entry.host.main(entry.args) == 1
    entry.host.run.assert_not_called()
