"""SC-355 / TEST-355 本机九题工作台使用独立身份与相同候选图。"""
from types import SimpleNamespace as NS
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from knowledge.test.query import bge_live_preview as live
from knowledge.test.query.bge_distractors import expanded
from knowledge.test.query.bge_milvus_index import LiteIndex
from knowledge.test.query.bge_milvus_probe import _verify_modes
from knowledge.test.query.bge_modes import mode_cases
from knowledge.test.query.test_bge_live_preview import _send
from knowledge.test.query.test_bge_mode_runtime import _assert_failure
from knowledge.test.query.test_scoped_delivery import manifest, Store, _model
from knowledge.test.query.test_scoped_page import _page


ORIGIN = "http://127.0.0.1:18772"


@pytest.fixture
def lab(manifest):
    store = Store(expanded())
    index = LiteIndex(manifest, store, modes=True, scoped_delivery=True)
    return NS(index=index, model=_model(), store=store)


def test_scoped_page_and_delivery(monkeypatch, lab):
    app = live.create_scoped_preview(monkeypatch, ORIGIN, lab.index, lab.model)
    with TestClient(app, base_url=ORIGIN, headers={"Origin": ORIGIN}) as client:
        page = client.get("/front/chat.html")
        assert page.status_code == 200 and page.content == _page().encode("utf8")
        assert page.headers["cache-control"] == "no-store"
        assert "connect-src 'self'" in page.headers["content-security-policy"]
        for url in ("/front/ask.html", "/history/123", "/openapi.json"):
            assert client.get(url).status_code == 404
        assert client.post("/query/resolve").status_code == 404
        assert app.state.query_cookie == "scoped_live_18772"
        assert not lab.store.calls
        report = _verify_modes(client, lab.index, hits_per_search=10)
        assert report["ok"], report
        assert len(lab.store.calls) == len(lab.index.search_log) == 82
        assert list(client.cookies.keys()) == ["scoped_live_18772"]


@pytest.mark.parametrize("stream", [False, True])
def test_strict_questions_and_origin(monkeypatch, lab, stream):
    app = live.create_scoped_preview(monkeypatch, ORIGIN, lab.index, lab.model)
    with TestClient(app, base_url=ORIGIN) as client:
        question = mode_cases()["D1-60"].question
        body = {"query": question, "is_stream": stream}
        assert client.post("/query", json=body).status_code == 403
        for origin in (live.ORIGIN, live.QWEN_ORIGIN, "null", ORIGIN+"/"):
            assert client.post("/query", json=body, headers={"Origin": origin}).status_code == 403
        assert client.get("/front/chat.html", headers={"Host": "example.invalid"}).status_code == 400
        client.headers["Origin"] = ORIGIN
        for old, new in (("60Hz", "90Hz"), ("60Hz", ""), ("D1", "D4"), ("1080p", "2160p"),
                         ("S1", "S1（HDMI）"), ("可行", "和投影仪一起可行")):
            _assert_failure(_send(client, question.replace(old, new), stream))
        assert not lab.store.calls and not lab.model.compute_score.called
        assert _send(client, question, stream)["outcome"] == "yes"


@pytest.mark.parametrize("origin", [live.ORIGIN, live.QWEN_ORIGIN, ORIGIN+"/", "", None])
def test_no_other_origin(isolated, monkeypatch, origin):
    with pytest.raises(ValueError, match="invalid_live_origin"):
        live.create_scoped_preview(monkeypatch, origin, None, None)


@pytest.mark.parametrize("index", [None, NS(_scoped_delivery=1), NS(_scoped_delivery=False), Mock()])
def test_no_other_index(isolated, monkeypatch, index):
    with pytest.raises(ValueError, match="wrong_delivery_index"):
        live.create_scoped_preview(monkeypatch, ORIGIN, index, None)


def test_experiment_still_has_no_page(monkeypatch, lab):
    app = live.create_mode_preview(monkeypatch, live.ORIGIN, lab.index, lab.model, scoped_delivery=True)
    with TestClient(app, base_url=live.ORIGIN) as client:
        assert client.get("/front/chat.html").status_code == 404
        assert app.state.query_cookie == "bge_mode_experiment"


# SC-356 / TEST-356 仅在同一索引完整预检通过后开启临时监听。
def _host():
    from knowledge.test.query import scoped_preview
    return scoped_preview


@pytest.fixture
def runtime(monkeypatch, isolated, tmp_path):
    from contextlib import contextmanager
    from knowledge.test.query import (
        agent_preview, bge_live_runtime, bge_milvus_index, bge_milvus_probe, bge_milvus_store, bge_probe,
    )
    from knowledge.tools import reranker_utils

    host = _host()
    lab = NS(root=tmp_path, trace=[], fault=None)
    index = NS(_documents=object(), search_log=[])
    ranker, data, client = object(), object(), object()

    def stage(name, result=None):
        lab.trace.append(name)
        if lab.fault == name:
            raise RuntimeError("PRIVATE")
        return result

    def version(name):
        return stage(name, {"pymilvus": "2.6.12", "milvus-lite": "3.2.2", "faiss-cpu": "1.10.0"}[name])

    @contextmanager
    def database():
        stage("database")
        try:
            yield client
        finally:
            stage("close")

    def make(rows, db, *, modes, scoped_delivery):
        assert rows is data and db is client and modes is scoped_delivery is True
        return stage("index", index)

    def write(db, docs, *, distractors):
        assert db is client and docs is index._documents and distractors is True
        stage("write")

    def verify(actual, model, *, scoped_delivery):
        assert actual is index and model is ranker and scoped_delivery is True
        actual.search_log.extend(["x"] * (81 if lab.fault == "short" else 82))
        return stage("verify", dict(ok={"failed": False, "integer": 1}.get(lab.fault, True)))

    def create(patch, origin, actual, model):
        assert origin == ORIGIN and patch is monkeypatch and actual is index and model is ranker
        index.search_log.append("x")
        assert not index.search_log
        return stage("app", "ok")

    def serve(factory, port, lifetime):
        assert port == 18772 and lifetime == 28800 and factory(monkeypatch, ORIGIN) == "ok"
        stage("serve")

    monkeypatch.setattr(host, "metadata", NS(version=version))
    monkeypatch.setattr(host, "sys", NS(addaudithook=lambda hook: stage("offline")))
    monkeypatch.setattr(bge_probe, "check_models", lambda root: stage("weights"))
    monkeypatch.setattr(bge_probe, "worker", lambda name, root, temp: stage(name, data))
    monkeypatch.setattr(reranker_utils, "get_reranker_model", lambda: stage("ranker", ranker))
    monkeypatch.setattr(bge_live_runtime, "warmup", lambda model: stage("warmup"))
    monkeypatch.setattr(bge_milvus_store, "open_lite", database)
    monkeypatch.setattr(bge_milvus_store, "load_corpus", write)
    monkeypatch.setattr(bge_milvus_index, "LiteIndex", make)
    monkeypatch.setattr(bge_milvus_probe, "verify", verify)
    monkeypatch.setattr(live, "create_scoped_preview", create)
    monkeypatch.setattr(agent_preview, "serve", serve)
    return lab


def test_verified_index_before_listen(runtime):
    _host().run(runtime.root, "temp", 28800)
    assert runtime.trace == ["pymilvus", "milvus-lite", "faiss-cpu", "weights", "encode-scoped-delivery",
                             "offline", "ranker", "warmup", "database", "index", "write", "verify",
                             "app", "serve", "close"]


@pytest.mark.parametrize("fault", ["pymilvus", "milvus-lite", "faiss-cpu", "weights", "encode-scoped-delivery",
                                   "offline", "ranker", "warmup", "database", "index", "write", "verify",
                                   "short", "integer", "failed", "app", "serve"])
def test_failure_stops_and_closes(runtime, fault):
    runtime.fault = fault
    with pytest.raises(RuntimeError):
        _host().run(runtime.root, "temp", 28800)
    assert ("serve" in runtime.trace) == (fault == "serve")
    assert ("close" in runtime.trace) == ("index" in runtime.trace)


@pytest.mark.parametrize("duration", [0, True, 28801, 1.0, None])
def test_duration_before_load(runtime, duration):
    with pytest.raises(ValueError):
        _host().run(runtime.root, "temp", duration)
    assert not runtime.trace


@pytest.mark.parametrize("fault", ["", "busy", "outside", "relative", "missing", "unc", "error", "break"])
def test_isolation_and_exclusive_lock(monkeypatch, tmp_path, isolated, capsys, fault):
    from pathlib import Path
    import sys
    from knowledge.test.query import preview_launcher

    host = _host()
    lock = tmp_path / "scoped-service.lock"
    monkeypatch.setattr(preview_launcher, "LOCAL", tmp_path)
    monkeypatch.setattr(host, "sys", NS(flags=NS(isolated=fault != "outside"), path=[], stderr=sys.stderr))
    monkeypatch.setattr(host, "os", NS(environ={"PRIVATE": "PRIVATE", "PATH": "system"}))
    seen = []

    def run(root, temp, lifetime):
        assert root == tmp_path and lifetime == 28800
        assert "PRIVATE" not in host.os.environ and host.os.environ["BGE_RERANKER_DEVICE"] == "cpu"
        assert host.os.environ["PYTHON_DOTENV_DISABLED"] == host.os.environ["HF_HUB_OFFLINE"] == "1"
        assert host.sys.path[-1] == str(tmp_path) and Path(temp).is_dir()
        seen.append(Path(temp))
        with preview_launcher.single_start(lock) as acquired:
            assert not acquired
        if fault == "error":
            raise RuntimeError("PRIVATE")
        if fault == "break":
            raise KeyboardInterrupt

    monkeypatch.setattr(host, "run", run)
    plugin = {"relative": ".", "missing": str(tmp_path / "absent"), "unc": "//remote/share"}.get(fault, str(tmp_path))
    args = [str(tmp_path), "--packages", plugin]
    if fault == "busy":
        with preview_launcher.single_start(lock) as acquired:
            assert acquired and host.main(args) == 1
    elif fault == "break":
        with pytest.raises(KeyboardInterrupt):
            host.main(args)
    else:
        assert host.main(args) == int(bool(fault))
    assert len(seen) == int(fault in ("", "error", "break")) and not any(p.exists() for p in seen)
    with preview_launcher.single_start(lock) as acquired:
        assert acquired
    assert "PRIVATE" not in capsys.readouterr().err
