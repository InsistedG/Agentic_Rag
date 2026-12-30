"""TEST-352 / SC-352 和 TEST-353 / SC-353 真实请求、图与终态，模型及库用替身。"""
import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from knowledge.test.query import bge_probe, bge_milvus_probe as probe
from knowledge.test.query.bge_distractors import expanded, query_texts as first_turn
from knowledge.test.query.bge_live_index import query_texts
from knowledge.test.query.bge_milvus_index import LiteIndex
from knowledge.test.query.test_bge_distractors import Client
from knowledge.test.query.test_bge_live_index import _fetch, _unit
from knowledge.tools.milvus_utils import query_deadline


class Store(Client):
    def describe_collection(self, **kwargs):
        return {"fields": [{"name": k} for k in ("title", "chunk_id", "item_name", "content")]}


@pytest.fixture
def manifest(isolated):
    return dict(documents=[dict(doc, dense_vector=_unit(i), sparse_vector={str(i): 1.})
                           for i, doc in enumerate(expanded())],
                queries={text: {"dense": _unit(i), "sparse": {str(i): 1.}}
                         for i, text in enumerate(query_texts(modes=True))})


def test_scoped_encoding(manifest, monkeypatch):
    from knowledge.tools import embedding_utils
    from knowledge.processor.import_process.nodes.bge_embedding import BgeEmbeddingNode

    def documents(self, state):
        assert state["chunks"] == expanded()
        return {"chunks": [dict(doc, dense_vector=_unit(i), sparse_vector={i: 1.})
                           for i, doc in enumerate(state["chunks"])]}

    def encode(texts):
        i = query_texts(modes=True).index(texts[0])
        return {"dense": [_unit(i)], "sparse": [{i: 1.}]}

    monkeypatch.setattr(bge_probe, "restore", lambda *a: pytest.fail("缺少交付预编码分支"))
    monkeypatch.setattr(BgeEmbeddingNode, "process", documents)
    monkeypatch.setattr(embedding_utils, "get_bge_m3_model", lambda: SimpleNamespace(model="fake"))
    monkeypatch.setattr(embedding_utils, "generate_hybrid_embeddings", encode)
    monkeypatch.setattr(bge_probe, "check_runtime", lambda model: None)
    data = bge_probe._measure("encode-scoped-delivery", None)
    assert tuple(data["queries"]) == query_texts(modes=True) and len(data["queries"]) == 17
    assert json.loads(json.dumps(data)) == manifest


@pytest.mark.parametrize("fault", ["", "missing", "foreign", "content", "duplicate", "nan"])
def test_sdk_manifest(manifest, fault):
    from time import monotonic

    store = Store(expanded(), fault)
    index = LiteIndex(manifest, store, modes=True, scoped_delivery=True)
    token = query_deadline.set(monotonic() + 30)
    try:
        if fault:
            with pytest.raises(ValueError):
                _fetch(index, query_texts()[0])
            assert not index.search_log
        else:
            for text in query_texts(modes=True):
                assert len(_fetch(index, text)) == 10
            assert tuple(index.search_log) == query_texts(modes=True)
    finally:
        query_deadline.reset(token)


@pytest.mark.parametrize("fault", ["no_modes", "flag", "only45", "changed", "no_hyde", "order"])
def test_refuse_invalid_manifests(manifest, fault):
    if fault == "only45":
        del manifest["documents"][45:]
    elif fault == "changed":
        manifest["documents"][-1]["title"] = "OTHER"
    elif fault == "no_hyde":
        manifest["queries"] = {text: manifest["queries"][text] for text in first_turn()}
    elif fault == "order":
        queries = manifest["queries"]
        queries[query_texts()[0]] = queries.pop(query_texts()[0])
    with pytest.raises(ValueError):
        LiteIndex(manifest, Store(expanded()), modes=fault != "no_modes",
                  scoped_delivery=1 if fault == "flag" else True)


def _model():
    def scores(pairs):
        return [1. - .06 * i for i in range(len(pairs))]
    return SimpleNamespace(compute_score=Mock(side_effect=scores))


def test_full_scoped_delivery(manifest):
    store, model = Store(expanded()), _model()
    index = LiteIndex(manifest, store, modes=True, scoped_delivery=True)
    report = probe.verify(index, model, scoped_delivery=True)
    assert report["ok"], report
    assert len(store.calls) == len(index.search_log) == 82
    for name in ("sync", "sse"):
        row = report[name]
        assert (row["searches"], row["hits"], row["citations"]) == (35, 350, 34)
        assert [x["outcome"] for x in row["rows"]] == ["no", "yes", "unknown", "conflict", "facts"] + ["yes"] * 4
        assert row["rows"][2]["searches"] == 5
    assert report["switch"]["hits"] == 120 and report["switch"]["citations"] == 12
    assert [x["outcome"] for x in report["switch"]["rows"]] == ["no", "yes", "no"]
    for call in model.compute_score.call_args_list:
        for query, content in call.args[0]:
            if " 在 " in content:
                assert query.endswith(content.split(" 在 ")[1].split(" 下")[0])


@pytest.mark.parametrize("bad", [1, None, 0, "yes", {}, []])
def test_flag_rejected_before_io(isolated, bad):
    with pytest.raises(ValueError):
        probe._run(None, None, scoped_delivery=bad)
    with pytest.raises(ValueError):
        probe.verify(None, None, scoped_delivery=bad)


@pytest.mark.parametrize("fault", ["tool", "score", "sdk", "reverse"])
def test_broken_run_never_passes(manifest, monkeypatch, fault):
    from knowledge.processor.query_process.agent.graph import RerankNode
    from knowledge.processor.query_process.agent.tools import ToolRun

    model, store = _model(), Store(expanded())
    if fault == "tool":
        monkeypatch.setattr(ToolRun, "perform", Mock(side_effect=RuntimeError("PRIVATE")))
    elif fault == "score":
        model.compute_score.side_effect = lambda pairs: [float("nan")] * len(pairs)
    elif fault == "sdk":
        store.fault = "duplicate"
    else:
        original = RerankNode.rank_task
        monkeypatch.setattr(RerankNode, "rank_task", lambda self, q, docs: original(self, q, docs[::-1]))
    index = LiteIndex(manifest, store, modes=True, scoped_delivery=True)
    result = probe.verify(index, model, scoped_delivery=True)
    assert not result["ok"] and "PRIVATE" not in str(result)
    for group in ("sync", "sse", "switch"):
        assert all("error" in row for row in result[group]["rows"])


@pytest.mark.parametrize("ok", [True, False])
def test_cli_exclusive(monkeypatch, tmp_path, capsys, ok):
    import sys
    from knowledge.test.query import bge_live_preview

    call = Mock(return_value={"results": {"ok": ok}})
    monkeypatch.setattr(probe, "_run", call)
    monkeypatch.setattr(probe, "sys", SimpleNamespace(flags=SimpleNamespace(isolated=True), stderr=sys.stderr, path=[]))
    monkeypatch.setattr(probe, "os", SimpleNamespace(environ={}))
    monkeypatch.setattr(bge_live_preview, "offline_environment", lambda *_: {})
    args = ["probe", str(tmp_path), "--scoped-delivery"]
    monkeypatch.setattr(sys, "argv", args)
    assert probe.main() == int(not ok)
    assert call.call_args.kwargs == {"modes": False, "scoped_delivery": True}
    assert json.loads(capsys.readouterr().out)["results"]["ok"] is ok
    for incompatible in ("--modes", "--distractors", "--scoped-distractors"):
        monkeypatch.setattr(sys, "argv", args + [incompatible])
        with pytest.raises(SystemExit) as error:
            probe.main()
        assert error.value.code == 2 and call.call_count == 1


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("second", ["empty", "note", "single"])
def test_d3_empty_scope_then_supplement(manifest, monkeypatch, second, stream):
    """首次十片都不适用。第二轮仍为空或只带普通说明，都不能借用 60Hz 原片。"""
    from fastapi.testclient import TestClient
    from knowledge.test.query.bge_live_preview import ORIGIN, create_mode_preview
    from knowledge.test.query.bge_terminal import submit

    class Mixed(Store):
        lookups = 0

        def hybrid_search(self, **kwargs):
            if '["D3"]' not in kwargs["reqs"][0].expr:
                return super().hybrid_search(**kwargs)
            self.lookups += 1
            originals = self.rows
            try:
                base = [d for d in originals[:45] if d["item_name"] == "D3"]
                other = [d for d in originals[45:] if d["item_name"] == "D3"]
                self.rows = other
                if self.lookups == 2 and second == "note":
                    self.rows = base + other
                elif self.lookups == 2 and second == "single":
                    self.rows = [base[1], *other]
                return super().hybrid_search(**kwargs)
            finally:
                self.rows = originals

    store, model = Mixed(expanded()), _model()
    index = LiteIndex(manifest, store, modes=True, scoped_delivery=True)
    app = create_mode_preview(monkeypatch, ORIGIN, index, model, scoped_delivery=True)
    with TestClient(app, base_url=ORIGIN, headers={"Origin": ORIGIN}) as client:
        result = submit(client, "D3", stream, modes=True)
        assert result["outcome"] == "unknown" and store.lookups == 2
        assert len(result["citation_origins"]) == 3
        assert model.compute_score.call_count == (3 if second == "empty" else 4)


def test_no_incompatible_indices_or_overrides(manifest):
    from knowledge.test.query.agent_samples import SamplePlanner

    index = LiteIndex(manifest, Store(expanded()), modes=True, scoped_delivery=True)
    for options in ({"planner": SamplePlanner()}, {"modes": True}):
        with pytest.raises(ValueError):
            probe.verify(index, _model(), scoped_delivery=True, **options)
    with pytest.raises(ValueError):
        probe.verify(Mock(), _model(), scoped_delivery=True)
