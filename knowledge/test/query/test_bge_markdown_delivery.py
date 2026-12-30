"""TEST-369 / SC-369 Markdown 交付的独立索引与补查绑定。"""
import json
from time import monotonic
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from knowledge.test.query import bge_markdown as lab, bge_probe
from knowledge.test.query.bge_bindings import hyde_text
from knowledge.test.query.bge_milvus_index import LiteIndex
from knowledge.test.query.test_bge_live_index import _fetch, _unit
from knowledge.test.query.test_scoped_delivery import Store
from knowledge.tools.milvus_utils import query_deadline


@pytest.fixture
def manifest(isolated):
    texts = (*lab.query_texts(), hyde_text())
    return dict(documents=[dict(row, dense_vector=_unit(i), sparse_vector={str(i): 1.})
                           for i, row in enumerate(lab.corpus())],
                queries={text: dict(dense=_unit(i), sparse={str(i): 1.}) for i, text in enumerate(texts)})


def test_encoding(manifest, monkeypatch):
    from knowledge.processor.import_process.nodes.bge_embedding import BgeEmbeddingNode
    from knowledge.tools import embedding_utils

    def documents(self, state):
        assert state["chunks"] == lab.corpus()
        return {"chunks": [dict(row, dense_vector=_unit(i), sparse_vector={i: 1.})
                           for i, row in enumerate(state["chunks"])]}

    def encode(texts):
        i = tuple(manifest["queries"]).index(texts[0])
        return {"dense": [_unit(i)], "sparse": [{i: 1.}]}

    monkeypatch.setattr(BgeEmbeddingNode, "process", documents)
    monkeypatch.setattr(embedding_utils, "generate_hybrid_embeddings", encode)
    monkeypatch.setattr(embedding_utils, "get_bge_m3_model", lambda: SimpleNamespace(model="fake"))
    monkeypatch.setattr(bge_probe, "check_runtime", lambda model: None)
    monkeypatch.setattr(bge_probe, "restore", lambda *a: pytest.fail("缺少交付编码"))
    data = bge_probe._measure("encode-markdown-delivery", None)
    assert tuple(data["queries"]) == tuple(manifest["queries"]) and len(data["queries"]) == 15
    assert json.loads(json.dumps(data)) == manifest


def test_lite_target_and_supplement(manifest):
    client = Store(lab.corpus())
    index = LiteIndex(manifest, client, modes=True, markdown_delivery=True)
    token = query_deadline.set(monotonic() + 30)
    try:
        for text in ("A1 接口", hyde_text(), lab.query_texts()[0].replace("75Hz", "72Hz")):
            with pytest.raises(ValueError):
                index.embed([text])
        assert not client.calls
        for text in manifest["queries"]:
            assert len(_fetch(index, text)) == 5
        assert index.search_log == list(manifest["queries"])
        with pytest.raises(ValueError):
            index.embed([hyde_text()])
    finally:
        query_deadline.reset(token)


@pytest.mark.parametrize("fault", ["no_modes", "flag", "other", "first", "stale", "foreign", "order", "legacy"])
def test_index_boundary(manifest, fault):
    if fault == "first":
        manifest["queries"].pop(hyde_text())
    elif fault == "stale":
        manifest["documents"][1]["content"] += " 已撤回。"
    elif fault == "foreign":
        manifest["queries"]["A1 接口"] = manifest["queries"].pop(hyde_text())
    elif fault == "order":
        manifest["queries"] = dict(reversed(manifest["queries"].items()))
    with pytest.raises(ValueError):
        LiteIndex(manifest, None, modes=fault != "no_modes", scoped_delivery=fault == "other",
                  markdown_delivery=1 if fault == "flag" else fault != "legacy")


# TEST-370 / SC-370 真实候选服务，Milvus 响应与重排模型为替身。
@pytest.fixture
def bound(manifest, monkeypatch):
    from fastapi.testclient import TestClient
    from knowledge.test.query import bge_live_preview as live

    index = LiteIndex(manifest, Store(lab.corpus()), modes=True, markdown_delivery=True)
    model = SimpleNamespace(compute_score=Mock(side_effect=lambda pairs: [
        .95 if "Hz" in text else .12 for _, text in pairs]))
    app = live.create_markdown_preview(monkeypatch, live.ORIGIN, index, model)
    with TestClient(app, base_url=live.ORIGIN, headers={"Origin": live.ORIGIN}) as client:
        yield client, index, model


@pytest.mark.parametrize("stream", [False, True])
def test_markdown_terminal(bound, stream):
    from knowledge.test.query import bge_markdown_delivery as delivery
    from knowledge.processor.query_process.agent.planning import search_text

    client, index, model = bound
    citations = origins = 0
    for name, intent in lab.questions().items():
        start = len(index.search_log)
        row = delivery.submit(client, name, stream)
        assert row["outcome"] == {"D1": "no", "D5": "conflict", "D3": "unknown"}.get(name, "yes")
        assert row["done_list"].count("定向补查 1") == int(name == "D3")
        targets = [search_text(g) for g in intent.goals]
        if name == "D3":
            targets.append(hyde_text())
        assert sorted(index.search_log[start:]) == sorted(targets)
        answer = row["answer"]
        assert "# " not in answer and ("75Hz" if name.endswith("-60") else "60Hz") not in answer
        if name == "D5":
            assert answer.count("〔D5 · 原片 9300000000000042〕") == 2
            assert "75Hz 下支持 HDMI" in answer and "75Hz 下不支持 HDMI" in answer
            assert sum(o["item"] == "D5" for o in row["citation_origins"]) == 1
        if name == "D3":
            assert "未找到适用依据" in answer and "D3 · 原片" not in answer
        citations += answer.count(" · 原片 ")
        origins += len(row["citation_origins"])
    assert (citations, origins) == (32, 31)
    assert len(index.search_log) == model.compute_score.call_count == 33


def test_host_rejects_incompatible_source(isolated, monkeypatch):
    from knowledge.test.query import bge_live_preview as live

    for origin, marker in ((live.ORIGIN, False), (live.ORIGIN, 1), (live.SCOPED_ORIGIN, True)):
        with pytest.raises(ValueError):
            live.create_markdown_preview(monkeypatch, origin, SimpleNamespace(_markdown_delivery=marker), None)


def test_does_not_expand_queries(bound):
    from knowledge.test.query.bge_cases import cases
    from knowledge.test.query.test_bge_live_preview import _send

    client, index, model = bound
    assert client.get("/front/chat.html").status_code == 404
    for text in (cases()["compare"].question, "你好", "A1 的接口有哪些？", "PRIVATE"):
        row = _send(client, text, False)
        assert row["status"] == "failed" and "PRIVATE" not in str(row)
    assert not index.search_log
    model.compute_score.assert_not_called()


@pytest.mark.parametrize("stream", [False, True])
def test_old_terminal_rejects_new_corpus(bound, stream):
    from knowledge.test.query.bge_terminal import submit

    client, _, _ = bound
    with pytest.raises(ValueError):
        submit(client, "D5", stream, modes=True)


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("fault", ["lost", "twice", "frequency", "source", "round", "foreign", "progress"])
def test_tamper_real_response(bound, monkeypatch, stream, fault):
    from knowledge.test.query.bge_markdown_delivery import submit

    client, _, _ = bound
    original = client.send
    changed = []

    def send(request, **kwargs):
        response = original(request, **kwargs)
        if stream and request.method == "POST":
            return response
        body = response.text
        prefix = ""
        if stream:
            prefix, body = body.rsplit("event: final\ndata: ", 1)
            prefix += "event: final\ndata: "
        row = json.loads(body)
        lines = row["answer"].split("\n\n")
        assert "75Hz 下支持" in lines[1] and "75Hz 下不支持" in lines[2]
        if fault == "lost":
            lines.pop(2)
        elif fault == "twice":
            lines[2] = lines[1]
        elif fault == "frequency":
            lines[1] = lines[1].replace("75Hz", "60Hz")
        elif fault == "source":
            row["citation_origins"].append(row["citation_origins"][0])
        elif fault == "round":
            row["citation_origins"][0]["hits"][0]["round"] = True
        elif fault == "foreign":
            lines[2] = lines[2].replace("9300000000000042", "9300000000000032")
        else:
            row["done_list"].pop()
        row["answer"] = "\n\n".join(lines)
        response._content = (prefix + json.dumps(row) + ("\n\n" if stream else "")).encode()
        changed.append(fault)
        return response

    monkeypatch.setattr(client, "send", send)
    with pytest.raises(ValueError, match="invalid_bge_terminal"):
        submit(client, "D5", stream)
    assert changed == [fault]


# TEST-371 / SC-371 交替会话、故障保留与独立命令。
@pytest.mark.parametrize("fault", ["", "search", "terminal", "session", "count", "last"])
def test_full_delivery_report(manifest, monkeypatch, fault):
    from fastapi.testclient import TestClient
    from knowledge.test.query import bge_markdown_delivery as delivery, bge_milvus_probe as probe

    index = LiteIndex(manifest, Store(lab.corpus()), modes=True, markdown_delivery=True)
    model = SimpleNamespace(compute_score=Mock(side_effect=lambda pairs: [
        .95 if "Hz" in text else .12 for _, text in pairs]))
    original, observe = delivery.submit, TestClient.send
    calls, sessions = [], []

    def record(self, request, **kwargs):
        response = observe(self, request, **kwargs)
        if request.method == "POST":
            body = json.loads(request.content)
            sessions.append((body.get("session_id"), response.json()["session_id"]))
            if fault == "session" and len(sessions) == 18:
                row = response.json()
                row["session_id"] = "0" * 48
                response._content = json.dumps(row).encode()
        return response

    def submit(client, case, stream):
        calls.append((case, stream))
        row = original(client, case, stream)
        if fault == "search" and len(calls) == 3:
            index.search_log[-1] = "PRIVATE"
        if fault == "terminal" and len(calls) == 10:
            raise ValueError("PRIVATE")
        if fault == "count" and len(calls) == 8:
            row["citation_origins"].pop()
        if fault == "last" and len(calls) == 19:
            index.search_log.pop()
        return row

    monkeypatch.setattr(TestClient, "send", record)
    monkeypatch.setattr(delivery, "submit", submit)
    report = probe.verify(index, model, markdown_delivery=True)
    assert report["ok"] is (not fault) and "PRIVATE" not in str(report)
    assert calls == [(key, s) for s in (False, True) for key in lab.questions()] + [
        ("D5", False), ("D5-60", True), ("D5", False)]
    assert [len(report[mode]["rows"]) for mode in ("sync", "sse", "switch")] == [8, 8, 3]
    assert sessions[-3][0] is None and sessions[-2][0] == sessions[-1][0] == sessions[-3][1]
    if fault:
        assert any("error" in r for mode in ("sync", "sse", "switch") for r in report[mode]["rows"])
    else:
        assert len(index.search_log) == model.compute_score.call_count == 78
        for mode in ("sync", "sse", "switch"):
            group = report[mode]
            assert (group["searches"], group["hits"], group["citations"], group["origins"]) == (
                (12, 60, 14, 12) if mode == "switch" else (33, 165, 32, 31))
        assert [r["outcome"] for r in report["switch"]["rows"]] == ["conflict", "yes", "conflict"]


@pytest.mark.parametrize("ok", [True, False])
def test_cli(monkeypatch, tmp_path, capsys, ok):
    import sys
    from knowledge.test.query import bge_milvus_probe as probe, bge_live_preview

    run = Mock(return_value={"results": {"ok": ok}})
    monkeypatch.setattr(probe, "_run", run)
    monkeypatch.setattr(probe, "sys", SimpleNamespace(flags=SimpleNamespace(isolated=True), stderr=sys.stderr, path=[]))
    monkeypatch.setattr(probe, "os", SimpleNamespace(environ={}))
    monkeypatch.setattr(bge_live_preview, "offline_environment", lambda *_: {})
    args = ["probe", str(tmp_path), "--markdown-delivery"]
    monkeypatch.setattr(sys, "argv", args)
    assert probe.main() == int(not ok)
    assert run.call_args.kwargs == {"modes": False, "markdown_delivery": True}
    assert json.loads(capsys.readouterr().out)["results"]["ok"] is ok
    for flag in ("--modes", "--distractors", "--scoped-distractors", "--scoped-delivery", "--markdown"):
        monkeypatch.setattr(sys, "argv", args + [flag])
        with pytest.raises(SystemExit) as error:
            probe.main()
        assert error.value.code == 2 and run.call_count == 1


@pytest.mark.parametrize("extra", [{"modes": True}, {"scoped_delivery": True}, {"markdown_delivery": 1}])
def test_reject_before_loading(extra):
    from knowledge.test.query import bge_milvus_probe as probe

    options = {"markdown_delivery": True} | extra
    with pytest.raises(ValueError, match="invalid_lite_mode"):
        probe._run(None, None, **options)
    with pytest.raises(ValueError, match="invalid_lite_mode"):
        probe.verify(None, None, **options)
    with pytest.raises(ValueError, match="invalid_lite_mode"):
        probe.verify(None, None, markdown_delivery=True, planner=object())
