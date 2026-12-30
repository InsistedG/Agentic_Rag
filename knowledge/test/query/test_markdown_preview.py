"""SC-373 / TEST-373 本机手册页的隔离入口及进程内传输。"""
from types import SimpleNamespace as NS
from unittest.mock import Mock

from fastapi.testclient import TestClient
import pytest

from knowledge.test.query import bge_live_preview as live
from knowledge.test.query.bge_markdown import corpus, questions
from knowledge.test.query.bge_markdown_delivery import verify_groups
from knowledge.test.query.bge_milvus_index import LiteIndex
from knowledge.test.query.test_bge_live_preview import _send
from knowledge.test.query.test_bge_markdown_delivery import manifest
from knowledge.test.query.test_bge_mode_runtime import _assert_failure
from knowledge.test.query.test_markdown_page import _page
from knowledge.test.query.test_scoped_delivery import Store


ORIGIN = "http://127.0.0.1:18773"


@pytest.fixture
def lab(manifest):
    store = Store(corpus())
    index = LiteIndex(manifest, store, modes=True, markdown_delivery=True)
    model = NS(compute_score=Mock(side_effect=lambda pairs: [.95 if "Hz" in text else .12 for _, text in pairs]))
    return NS(index=index, model=model, store=store)


def test_page_and_real_graph(monkeypatch, lab):
    app = live.create_manual_reader(monkeypatch, ORIGIN, lab.index, lab.model)
    with TestClient(app, base_url=ORIGIN, headers={"Origin": ORIGIN}) as client:
        page = client.get("/front/chat.html")
        assert page.status_code == 200 and page.text == _page()
        assert page.headers["cache-control"] == "no-store"
        assert "connect-src 'self'" in page.headers["content-security-policy"]
        for path in ("/front/ask.html", "/history/123", "/openapi.json", "/file", "/manual/D1"):
            assert client.get(path).status_code == 404
        assert client.post("/query/resolve").status_code == 404
        assert not lab.store.calls
        assert verify_groups(client, lab.index)["ok"]
        assert len(lab.store.calls) == lab.model.compute_score.call_count == 78
        assert list(client.cookies.keys()) == ["manual_live_18773"]


@pytest.mark.parametrize("stream", [False, True])
def test_boundary(monkeypatch, lab, stream):
    app = live.create_manual_reader(monkeypatch, ORIGIN, lab.index, lab.model)
    with TestClient(app, base_url=ORIGIN) as client:
        question = questions()["D1-60"].question
        payload = {"query": question, "is_stream": stream}
        assert client.post("/query", json=payload).status_code == 403
        for origin in (live.ORIGIN, live.QWEN_ORIGIN, live.SCOPED_ORIGIN, "null", ORIGIN+"/"):
            assert client.post("/query", json=payload, headers={"Origin": origin}).status_code == 403
        assert client.get("/front/chat.html", headers={"Host": "example.invalid"}).status_code == 400
        client.headers["Origin"] = ORIGIN
        for text in ("对比 A1 和 B2 的接口", "D1 手册", "你好", question + "PRIVATE",
                     question.replace("60Hz", "120Hz"), question.replace("D1", "D4")):
            _assert_failure(_send(client, text, stream))
        assert not lab.store.calls and not lab.model.compute_score.called
        assert _send(client, question, stream)["outcome"] == "yes"


@pytest.mark.parametrize("origin", [live.ORIGIN, live.SCOPED_ORIGIN, live.QWEN_ORIGIN, ORIGIN+"/", None])
def test_exclusive_origin(monkeypatch, lab, origin):
    with pytest.raises(ValueError):
        live.create_manual_reader(monkeypatch, origin, lab.index, lab.model)


@pytest.mark.parametrize("index", [None, NS(_markdown_delivery=1), NS(_markdown_delivery=False), Mock()])
def test_wrong_index(isolated, monkeypatch, index):
    with pytest.raises(ValueError):
        live.create_manual_reader(monkeypatch, ORIGIN, index, Mock())


def test_cli_verification_host_stays_headless(monkeypatch, lab):
    app = live.create_markdown_preview(monkeypatch, live.ORIGIN, lab.index, lab.model)
    with TestClient(app, base_url=live.ORIGIN) as client:
        assert client.get("/front/chat.html").status_code == 404


# SC-374 / TEST-374 只能在本次独立索引和完整预检上监听。
@pytest.mark.parametrize("fault", ["", "failed", "short", "extra", "integer", "warmup", "write", "serve"])
def test_reader_precheck(monkeypatch, tmp_path, isolated, fault):
    from contextlib import contextmanager
    from knowledge.test.query import (
        agent_preview, bge_live_runtime, bge_milvus_index, bge_milvus_probe, bge_milvus_store, bge_probe,
        scoped_preview as host,
    )
    from knowledge.tools import reranker_utils

    index = NS(_documents=object(), search_log=[])
    client, model, data = object(), object(), object()
    seen = []

    def stage(name, result=None):
        seen.append(name)
        if name == fault:
            raise RuntimeError("PRIVATE")
        return result

    @contextmanager
    def database():
        try:
            yield client
        finally:
            seen.append("close")

    def verify(actual, ranker, *, markdown_delivery):
        assert actual is index and ranker is model and markdown_delivery is True
        index.search_log.extend(["ok"] * {"short": 77, "extra": 79}.get(fault, 78))
        return stage("verified", dict(ok={"failed": False, "integer": 1}.get(fault, True)))

    def serve(create, port, lifetime):
        assert port == 18773 and lifetime == 28800
        assert create(monkeypatch, ORIGIN) == "ready"
        index.search_log.append("ignored")
        assert not index.search_log
        stage("serve")

    make, write, create = Mock(return_value=index), Mock(side_effect=lambda *a, **kw: stage("write")), Mock(return_value="ready")
    monkeypatch.setattr(host, "metadata", NS(version={"pymilvus": "2.6.12", "milvus-lite": "3.2.2",
                                                      "faiss-cpu": "1.10.0"}.get))
    monkeypatch.setattr(host, "sys", NS(addaudithook=lambda hook: stage("offline")))
    monkeypatch.setattr(bge_probe, "check_models", lambda root: stage("weights"))
    monkeypatch.setattr(bge_probe, "worker", lambda name, root, temp: stage(name, data))
    monkeypatch.setattr(reranker_utils, "get_reranker_model", lambda: model)
    monkeypatch.setattr(bge_live_runtime, "warmup", lambda model: stage("warmup"))
    monkeypatch.setattr(bge_milvus_store, "open_lite", database)
    monkeypatch.setattr(bge_milvus_store, "load_corpus", write)
    monkeypatch.setattr(bge_milvus_index, "LiteIndex", make)
    monkeypatch.setattr(bge_milvus_probe, "verify", verify)
    monkeypatch.setattr(live, "create_manual_reader", create)
    monkeypatch.setattr(agent_preview, "serve", serve)
    if fault:
        with pytest.raises(RuntimeError):
            host.run(tmp_path, "temp", 28800, manual=True)
        assert ("serve" in seen) == (fault == "serve")
        assert ("close" in seen) == (fault != "warmup")
        return
    host.run(tmp_path, "temp", 28800, manual=True)
    assert seen == ["weights", "encode-markdown-delivery", "offline", "warmup", "write", "verified", "serve", "close"]
    make.assert_called_once_with(data, client, modes=True, markdown_delivery=True)
    write.assert_called_once_with(client, index._documents, markdown=True)
    create.assert_called_once_with(monkeypatch, ORIGIN, index, model)


@pytest.mark.parametrize("busy", [False, True])
def test_dedicated_lock(tmp_path, isolated, monkeypatch, busy):
    from contextlib import nullcontext
    import sys
    from knowledge.test.query import preview_launcher, scoped_preview as host

    lock = tmp_path / "manual-service.lock"
    monkeypatch.setattr(preview_launcher, "LOCAL", tmp_path)
    monkeypatch.setattr(host, "sys", NS(flags=NS(isolated=True), path=[], stderr=sys.stderr))
    monkeypatch.setattr(host, "os", NS(environ={"PRIVATE": "PRIVATE", "PATH": "system"}))

    def run(root, temp, lifetime, *, manual):
        assert manual is True and lifetime == 28800 and root == tmp_path
        assert "PRIVATE" not in host.os.environ
        with preview_launcher.single_start(lock) as acquired:
            assert not acquired

    start = Mock(side_effect=run)
    monkeypatch.setattr(host, "run", start)
    with preview_launcher.single_start(tmp_path / "scoped-service.lock") as owned:
        assert owned
        with preview_launcher.single_start(lock) if busy else nullcontext():
            assert host.main([str(tmp_path), "--packages", str(tmp_path), "--manual"]) == int(busy)
    assert start.call_count == int(not busy)
    with preview_launcher.single_start(lock) as acquired:
        assert acquired
