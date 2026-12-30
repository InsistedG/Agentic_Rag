"""TEST-366 / SC-366 从实际切片到临时库。外部权重与库使用替身。"""
from collections import Counter
import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from knowledge.processor.query_process.agent.planning import search_text
from knowledge.test.query import bge_probe
from knowledge.test.query.bge_modes import mode_cases
from knowledge.test.query.test_bge_live_index import _unit


ITEMS = ("H1", "D1", "D2", "D3", "D5", "S1", "S2")
TEXTS = tuple(dict.fromkeys(search_text(g) for name, q in mode_cases().items()
                            if name != "compare" for g in q.goals))


@pytest.fixture
def encoded(isolated, monkeypatch):
    from knowledge.processor.import_process.nodes.bge_embedding import BgeEmbeddingNode
    from knowledge.tools import embedding_utils

    def documents(self, state):
        return {"chunks": [dict(row, dense_vector=_unit(i), sparse_vector={i: 1.})
                           for i, row in enumerate(state["chunks"])]}

    def encode(texts):
        i = TEXTS.index(texts[0])
        return {"dense": [_unit(i)], "sparse": [{i: 1.}]}

    monkeypatch.setattr(BgeEmbeddingNode, "process", documents)
    monkeypatch.setattr(embedding_utils, "generate_hybrid_embeddings", encode)
    monkeypatch.setattr(embedding_utils, "get_bge_m3_model", lambda: SimpleNamespace(model="fake"))
    monkeypatch.setattr(bge_probe, "check_runtime", lambda model: None)
    with monkeypatch.context() as patch:
        patch.setattr(bge_probe, "restore", lambda *a: pytest.fail("缺少 Markdown 独立编码"))
        data = bge_probe._measure("encode-markdown", None)
    return json.loads(json.dumps(data))


def test_encoding_uses_splitter(isolated, monkeypatch, request):
    from knowledge.processor.import_process.nodes.document_split_node import DocumentSplitNode

    seen = []
    original = DocumentSplitNode.process

    def observe(self, state):
        assert set(state) == {"md_content", "file_title"}
        result = original(self, state)
        chunk, = result["chunks"]
        seen.append((chunk["title"], chunk["content"]))
        return result

    monkeypatch.setattr(DocumentSplitNode, "process", observe)
    data = request.getfixturevalue("encoded")
    rows = data["documents"]
    assert tuple(data["queries"]) == TEXTS and len(TEXTS) == 14
    assert seen == [(r["title"], r["content"]) for r in rows]
    assert len(set(seen)) == len({r["chunk_id"] for r in rows}) == 35
    assert Counter(r["item_name"] for r in rows) == dict.fromkeys(ITEMS, 5)
    for i, item in enumerate(ITEMS):
        docs = rows[i * 5:i * 5 + 5]
        for j, row in enumerate(docs):
            assert row["title"] == f"# {item} 手册"
            assert row["chunk_id"] == str(9300000000000001 + 10 * i + j)
            assert row["content"].startswith(row["title"] + "\n\n" + item)
            if j != 1:
                assert "Hz" not in row["content"]
        low, *high = docs[1]["content"].splitlines()[2:]
        assert "1080p 60Hz 下支持" in low
        assert len(high) == {"D3": 0, "D5": 2}.get(item, 1)
        assert all("1080p 75Hz" in s for s in high)
        assert sum("不支持" in s for s in high) == int(item in ("D1", "D5"))


def test_duplicate_json_keys(monkeypatch, tmp_path):
    fake = SimpleNamespace(returncode=0, stdout='{"queries":{"t":{"1":1,"1":2}}}')
    monkeypatch.setattr(bge_probe.subprocess, "run", lambda *a, **kw: fake)
    with pytest.raises(RuntimeError, match="duplicate_field"):
        bge_probe.worker("encode-markdown", tmp_path, tmp_path)


@pytest.mark.parametrize("fault", [
    "none", "missing", "extra", "wrong_id", "title", "content", "swap", "reorder", "target",
    "nonfinite", "sparse", "dimension", "label", "dense", "fields", "empty", "query_order",
])
def test_encoded_manifest(encoded, fault):
    from knowledge.test.query import bge_markdown

    docs, queries = encoded["documents"], encoded["queries"]
    last = docs[-1]
    if fault == "none":
        rows, restored = bge_markdown.verify_manifest(encoded)
        assert rows[-1]["sparse_vector"] == {34: 1.} and last["sparse_vector"] == {"34": 1.}
        assert tuple(restored) == TEXTS
        return
    if fault == "missing":
        docs.pop()
    elif fault == "extra":
        docs.append(docs[-1])
    elif fault == "wrong_id":
        last["chunk_id"] = docs[1]["chunk_id"]
    elif fault in ("title", "content"):
        last[fault] = docs[1][fault]
    elif fault == "swap":
        last["item_name"] = "S1"
    elif fault == "reorder":
        docs.reverse()
    elif fault == "target":
        queries["other"] = queries.pop(TEXTS[-1])
    elif fault == "nonfinite":
        queries[TEXTS[-1]]["dense"][-1] = float("nan")
    elif fault == "sparse":
        last["sparse_vector"] = {"01": 1.}
    elif fault == "dimension":
        queries[TEXTS[1]]["sparse"] = {str(2**32): 1.}
    elif fault == "label":
        last["gold"] = 1
    elif fault == "dense":
        last["dense_vector"] = [1.]
    elif fault == "fields":
        encoded["other"] = []
    elif fault == "empty":
        queries[TEXTS[0]]["sparse"] = {}
    else:
        queries[TEXTS[0]] = queries.pop(TEXTS[0])
    with pytest.raises(ValueError, match="invalid_markdown_manifest"):
        bge_markdown.verify_manifest(encoded)


@pytest.mark.parametrize("fault", ["none", "flag", "both", "corrupt", "missing", "duplicate", "extra", "count"])
def test_readback(encoded, fault):
    from pymilvus import MilvusClient
    from knowledge.test.query.bge_milvus_store import load_corpus

    client = Mock()
    client.create_schema = MilvusClient.create_schema
    client.prepare_index_params = MilvusClient.prepare_index_params
    docs = encoded["documents"]
    rows = [{k: d[k] for k in ("title", "item_name", "content")} | {"chunk_id": int(d["chunk_id"])}
            for d in docs]
    client.insert.return_value = {"insert_count": 34 if fault == "count" else 35,
                                  "ids": [r["chunk_id"] for r in rows]}
    client.query.return_value = rows
    if fault == "corrupt":
        docs[6]["content"] = docs[1]["content"]
    elif fault == "missing":
        rows.pop()
    elif fault == "duplicate":
        rows[-1] = rows[0]
    elif fault == "extra":
        rows.append(rows[-1])
    elif fault == "none":
        load_corpus(client, docs, markdown=True)
        assert client.query.call_args.kwargs["limit"] == 36
        assert len(client.insert.call_args.kwargs["data"]) == 35
        return
    with pytest.raises(ValueError):
        load_corpus(client, docs, markdown=1 if fault == "flag" else True, distractors=fault == "both")
    if fault in ("flag", "both", "corrupt"):
        client.create_collection.assert_not_called()


# TEST-367 / SC-367 同一检索与排序分别取证。故障不允许由总数抵消。
@pytest.fixture
def ranked(encoded, monkeypatch):
    from knowledge.tools import reranker_utils
    from knowledge.test.query.bge_markdown import verify_manifest
    from knowledge.test.query.test_bge_distractors import Client

    model = SimpleNamespace(compute_score=Mock(side_effect=lambda pairs: [1. - .06*i for i in range(len(pairs))]))
    monkeypatch.setattr(reranker_utils, "get_reranker_model", lambda: model)
    rows, queries = verify_manifest(encoded)
    return rows, queries, Client(rows), model


@pytest.mark.parametrize("name,outcome,n", [
    ("D1", "no", 4), ("D2", "yes", 4), ("D3", "unknown", 3), ("D5", "conflict", 5),
    ("D1-60", "yes", 4), ("D2-60", "yes", 4), ("D3-60", "yes", 4), ("D5-60", "yes", 4),
])
def test_shared_search(ranked, name, outcome, n, monkeypatch):
    from knowledge.test.query import bge_markdown as lab
    from knowledge.processor.query_process.agent import grading

    rows, queries, client, model = ranked
    audit = Mock(wraps=grading.grade)
    monkeypatch.setattr(grading, "grade", audit)
    row = lab.pair(name, mode_cases()[name], rows, queries, client)
    assert len(client.calls) == model.compute_score.call_count == 4
    assert all(len(call.args[0]) == 5 for call in model.compute_score.call_args_list)
    off, on = audit.call_args_list
    assert all(a is b for a, b in zip(off.args, on.args, strict=True))
    assert off.kwargs["read_mode_paragraphs"] is False and on.kwargs["read_mode_paragraphs"] is True
    assert row["baseline"] == dict(ok=True, outcome="unknown", citations=0)
    assert row["candidate"] == dict(ok=True, outcome=outcome, citations=n)
    assert row["searches"] == 4 and row["hits"] == 20


@pytest.mark.parametrize("fault", [
    "goal", "key", "start", "end", "digest", "text", "polarity", "chunk_id", "semantic",
    "missing", "duplicate", "unavailable", "baseline", "off_target", "outcome", "unselected",
])
def test_evidence_needs_exact_witness(ranked, fault, monkeypatch):
    from knowledge.test.query import bge_markdown as lab
    from knowledge.processor.query_process.agent import grading

    rows, queries, client, model = ranked
    original = grading.grade

    def corrupt(*args, **kwargs):
        grades = list(original(*args, **kwargs))
        if not kwargs["read_mode_paragraphs"]:
            if fault == "baseline":
                return original(*args, **{**kwargs, "read_mode_paragraphs": True})
            return grades
        grade = grades[1]
        a, b = grade.citations
        updates = {}
        if fault == "missing":
            updates["citations"] = (b,)
        elif fault == "duplicate":
            updates["citations"] = (a, a)
        elif fault == "unavailable":
            updates["unavailable"] = True
        elif fault == "off_target":
            updates["goal"] = grades[0].goal
        elif fault == "unselected":
            args[3][grade.goal.key]["selected"].remove(a.key)
        elif fault not in ("baseline", "outcome"):
            value = {"semantic": True, "start": a.start+1, "end": a.end-1,
                     "polarity": b.polarity}.get(fault, "different")
            updates["citations"] = (a.model_copy(update={fault: value}), b)
        grades[1] = grade.model_copy(update=updates)
        return grades

    monkeypatch.setattr(grading, "grade", corrupt)
    if fault == "outcome":
        monkeypatch.setattr(grading, "verdict", lambda grades: "yes")
    row = lab.pair("D5", mode_cases()["D5"], rows, queries, client)
    assert not row["baseline" if fault == "baseline" else "candidate"]["ok"]


# TEST-368 / SC-368 独立命令、故障保留与实机边界。
@pytest.mark.parametrize("fault", ["", "search", "open", "load", "close", "baseline", "candidate", "swap"])
def test_paired_report(encoded, ranked, monkeypatch, fault):
    from contextlib import contextmanager
    from knowledge.test.query import bge_markdown as lab, bge_milvus_store as store

    _, _, client, model = ranked

    @contextmanager
    def database():
        if fault == "open":
            raise RuntimeError("PRIVATE")
        yield client
        if fault == "close":
            raise RuntimeError("PRIVATE")

    insert = Mock(side_effect=RuntimeError("PRIVATE") if fault == "load" else None)
    monkeypatch.setattr(store, "load_corpus", insert)
    monkeypatch.setattr(store, "open_lite", database)
    original = lab.pair

    def inject(name, *args):
        if fault == "search" and name == "D3":
            raise RuntimeError("PRIVATE")
        row = original(name, *args)
        if fault in ("baseline", "candidate") and name == "D3":
            row[fault]["ok"] = False
        if fault == "swap" and name in ("D1", "D2"):
            row["candidate"]["citations"] += 1 if name == "D1" else -1
        return row

    monkeypatch.setattr(lab, "pair", inject)
    report = lab.compare(encoded)
    assert report["ok"] is (not fault)
    assert "PRIVATE" not in str(report)
    assert tuple(report["rows"]) == tuple(k for k in mode_cases() if k != "compare")
    if fault in ("open", "load"):
        assert report["searches"] == 0 and all("error" in row for row in report["rows"].values())
    else:
        assert insert.call_args.kwargs == {"markdown": True}
        assert report["hits"] == 5 * report["searches"]
        assert report["searches"] == len(client.calls) == model.compute_score.call_count
        if fault == "search":
            assert report["searches"] == 28 and report["citations"] == 29
            assert "error" in report["rows"]["D3"] and report["rows"]["D5"]["candidate"]["ok"]
        else:
            assert report["searches"] == 32 and report["citations"] == 32


@pytest.mark.parametrize("ok", [True, False])
def test_exclusive_cli(monkeypatch, tmp_path, capsys, ok):
    import sys
    from knowledge.test.query import bge_milvus_probe as probe, bge_live_preview

    run = Mock(return_value={"results": {"ok": ok}})
    monkeypatch.setattr(probe, "_run", run)
    monkeypatch.setattr(probe, "sys", SimpleNamespace(flags=SimpleNamespace(isolated=True), stderr=sys.stderr, path=[]))
    monkeypatch.setattr(probe, "os", SimpleNamespace(environ={}))
    monkeypatch.setattr(bge_live_preview, "offline_environment", lambda *_: {})
    args = ["probe", str(tmp_path), "--markdown"]
    monkeypatch.setattr(sys, "argv", args)
    assert probe.main() == int(not ok)
    assert run.call_args.kwargs == {"modes": False, "markdown": True}
    assert json.loads(capsys.readouterr().out)["results"]["ok"] is ok
    for flag in ("--modes", "--distractors", "--scoped-distractors", "--scoped-delivery"):
        monkeypatch.setattr(sys, "argv", args + [flag])
        with pytest.raises(SystemExit) as error:
            probe.main()
        assert error.value.code == 2 and run.call_count == 1


@pytest.mark.parametrize("extra", [{"modes": True}, {"distractors": True}, {"scoped": True},
                                   {"scoped_delivery": True}, {"markdown": 1}])
def test_invalid_options_before_model(extra):
    from knowledge.test.query.bge_milvus_probe import _run

    with pytest.raises(ValueError, match="invalid_lite_mode"):
        _run(None, None, **({"markdown": True} | extra))
