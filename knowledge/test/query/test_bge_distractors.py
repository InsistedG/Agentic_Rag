"""TEST-345 至 TEST-347 同型号干扰下的配对。只用合成向量与模型替身。"""
from collections import Counter
import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from knowledge.processor.query_process.agent.planning import search_text
from knowledge.test.query import bge_probe
from knowledge.test.query.bge_cases import corpus
from knowledge.test.query.bge_modes import mode_cases
from knowledge.test.query.test_bge_live_index import _unit


TEXTS = tuple(dict.fromkeys(search_text(g) for case in mode_cases().values() for g in case.goals))


@pytest.fixture
def encoded(isolated, monkeypatch):
    from knowledge.processor.import_process.nodes.bge_embedding import BgeEmbeddingNode
    from knowledge.tools import embedding_utils

    def documents(self, state):
        return {"chunks": [dict(doc, dense_vector=_unit(i), sparse_vector={i: 1.})
                           for i, doc in enumerate(state["chunks"])]}

    def encode(texts):
        i = TEXTS.index(texts[0])
        return {"dense": [_unit(i)], "sparse": [{i: 1.}]}

    monkeypatch.setattr(BgeEmbeddingNode, "process", documents)
    monkeypatch.setattr(embedding_utils, "generate_hybrid_embeddings", encode)
    monkeypatch.setattr(embedding_utils, "get_bge_m3_model", lambda: SimpleNamespace(model="fake"))
    monkeypatch.setattr(bge_probe, "check_runtime", lambda model: None)
    with monkeypatch.context() as patch:
        patch.setattr(bge_probe, "restore", lambda *a: pytest.fail("应编码干扰语料，未进入预编码分支"))
        data = bge_probe._measure("encode-distractors", None)
    return json.loads(json.dumps(data))


def test_frozen_corpus(encoded):
    """TEST-345 / SC-345 旧原片与附加干扰逐项分区，原有金标和数量不变。"""
    rows = encoded["documents"]
    assert len(rows) == len({d["chunk_id"] for d in rows}) == len({d["content"] for d in rows}) == 135
    assert [{k: d[k] for k in corpus()[0]} for d in rows[:45]] == corpus()
    assert Counter(d["item_name"] for d in rows[45:]) == {d["item_name"]: 10 for d in corpus()}
    assert all(type(d["chunk_id"]) is str and d["chunk_id"].isdigit()
               and 2**53 < int(d["chunk_id"]) < 2**63 and d["item_name"] in d["content"] for d in rows)
    assert tuple(encoded["queries"]) == TEXTS and len(TEXTS) == 16
    for item in {d["item_name"] for d in rows} - {"A1", "B2"}:
        notes = [d["content"] for d in rows[45:] if d["item_name"] == item]
        assert all("1080p 75Hz" not in text and "1080p 60Hz" not in text for text in notes)
        assert any("1080p" in text for text in notes) and any("75Hz" in text for text in notes)


def test_duplicate_payload_before_restore(monkeypatch, tmp_path):
    fake = SimpleNamespace(returncode=0, stdout='{"queries":{},"queries":{}}')
    monkeypatch.setattr(bge_probe.subprocess, "run", lambda *a, **kw: fake)
    with pytest.raises(RuntimeError, match="duplicate_field"):
        bge_probe.worker("encode-distractors", tmp_path, tmp_path)


@pytest.mark.parametrize("fault", ["none", "missing", "wrong_id", "wrong_text", "wrong_item", "order",
                                   "extra_field", "sparse", "query", "query_order", "vector", "dimension"])
def test_verify_manifest(encoded, fault):
    from knowledge.test.query import bge_distractors as experiment

    docs, queries = encoded["documents"], encoded["queries"]
    if fault == "none":
        assert hasattr(experiment, "verify_manifest"), "未核验独立的 135 片清单"
        rows, vectors = experiment.verify_manifest(encoded)
        assert len(rows) == 135 and tuple(vectors) == TEXTS
        assert rows[-1]["sparse_vector"] == {134: 1.} and docs[-1]["sparse_vector"] == {"134": 1.}
        return
    if fault == "missing":
        docs.pop()
    elif fault == "wrong_id":
        docs[-1]["chunk_id"] = docs[0]["chunk_id"]
    elif fault == "wrong_text":
        docs[-1]["content"] = "wrong"
    elif fault == "wrong_item":
        docs[-1]["item_name"] = "S1"
    elif fault == "order":
        docs[45], docs[46] = docs[46], docs[45]
    elif fault == "extra_field":
        docs[22]["gold"] = True
    elif fault == "sparse":
        docs[-1]["sparse_vector"] = {"01": 1.}
    elif fault == "query":
        queries["wrong"] = queries.pop(TEXTS[-1])
    elif fault == "query_order":
        queries[TEXTS[0]] = queries.pop(TEXTS[0])
    elif fault == "vector":
        queries[TEXTS[1]]["dense"] = [1.]
    else:
        queries[TEXTS[2]]["sparse"] = {str(2**32): 1.}
    with pytest.raises(ValueError):
        experiment.verify_manifest(encoded)


@pytest.mark.parametrize("fault", ["none", "mismatch", "missing", "duplicate", "extra", "flag"])
def test_extended_collection(encoded, fault):
    """TEST-346 / SC-346 有界写入和回读核对。"""
    from pymilvus import MilvusClient
    from knowledge.test.query.bge_distractors import expanded, verify_manifest
    from knowledge.test.query.bge_milvus_store import load_corpus

    client = Mock()
    client.create_schema = MilvusClient.create_schema
    client.prepare_index_params = MilvusClient.prepare_index_params
    docs, _ = verify_manifest(encoded)
    readback = [dict(row, chunk_id=int(row["chunk_id"])) for row in expanded()]
    client.insert.return_value = {"insert_count": 135, "ids": [row["chunk_id"] for row in readback]}
    client.query.return_value = readback
    if fault == "mismatch":
        docs[-1]["content"] = "wrong"
    elif fault == "missing":
        readback.pop()
    elif fault == "duplicate":
        readback[-1] = readback[0]
    elif fault == "extra":
        readback.append(readback[-1])
    elif fault == "none":
        load_corpus(client, docs, distractors=True)
        assert client.query.call_args.kwargs["limit"] == 136
        assert len(client.insert.call_args.kwargs["data"]) == 135
        return
    with pytest.raises(ValueError):
        load_corpus(client, docs, distractors=1 if fault == "flag" else True)
    if fault in ("flag", "mismatch"):
        client.create_collection.assert_not_called()


class Client:
    def __init__(self, rows, fault=""):
        self.rows, self.fault, self.calls = rows, fault, []

    def hybrid_search(self, **kwargs):
        self.calls.append(kwargs)
        item = kwargs["reqs"][0].expr.split('"')[1]
        group = [doc for doc in self.rows if doc["item_name"] == item][:10]
        hits = []
        for i, row in enumerate(group):
            key = int(row["chunk_id"])
            body = {k: row[k] for k in ("item_name", "title", "content")}
            hits.append(dict(chunk_id=key, entity=dict(body, chunk_id=key), distance=1. - i * .05))
        if self.fault == "missing":
            hits.pop()
        elif self.fault == "duplicate":
            hits[-1] = hits[0]
        elif self.fault == "foreign":
            hits[-1]["entity"]["item_name"] = "C1"
        elif self.fault == "content":
            hits[-1]["entity"]["content"] = "wrong"
        elif self.fault == "increasing":
            hits[-1]["distance"] = 2.
        elif self.fault == "nan":
            hits[-1]["distance"] = float("nan")
        elif self.fault == "id":
            hits[-1]["chunk_id"] = float(hits[-1]["chunk_id"])
        return [hits]


@pytest.fixture
def ranked(encoded, monkeypatch):
    from knowledge.test.query.bge_distractors import verify_manifest
    from knowledge.tools import reranker_utils

    def scores(pairs):
        return [1. - .06 * i for i in range(len(pairs))]

    model = SimpleNamespace(compute_score=Mock(side_effect=scores))
    monkeypatch.setattr(reranker_utils, "get_reranker_model", lambda: model)
    return (*verify_manifest(encoded), model)


@pytest.mark.parametrize("expanded", [False, True])
def test_lite_receipts_and_rank(ranked, expanded):
    from knowledge.test.query.bge_replay import _one

    docs, queries, model = ranked
    rows = docs if expanded else docs[:45]
    client = Client(rows)
    result = _one(mode_cases()["D5"], rows, queries, lite=client)
    assert result["verdict"] == "conflict"
    assert len(client.calls) == model.compute_score.call_count == 4
    for call, batch in zip(client.calls, model.compute_score.call_args_list, strict=True):
        assert call["limit"] == 10 and 0 < call["timeout"] <= 60
        assert len(batch.args[0]) == (10 if expanded else 5)
    assert len(result["targets"]["D5"]["citations"]) == 2


@pytest.mark.parametrize("fault", ["missing", "duplicate", "foreign", "content", "increasing", "nan", "id"])
def test_bad_sdk_response_never_ranked(ranked, fault):
    from knowledge.test.query.bge_replay import _one

    docs, queries, model = ranked
    with pytest.raises(ValueError, match="incomplete_retrieval"):
        _one(mode_cases()["D5"], docs, queries, lite=Client(docs, fault))
    model.compute_score.assert_not_called()


def _reference():
    from knowledge.test.query.bge_cases import gold, EXPECTED
    from knowledge.test.query.bge_distractors import expanded
    from knowledge.test.query.bge_terminal import _GOLD_60

    result = {}
    for name, intent in mode_cases().items():
        targets = {}
        for item in intent.items:
            keys = [d["chunk_id"] for d in expanded() if d["item_name"] == item]
            refs = [_GOLD_60[item]] if name.endswith("-60") else gold()[item]
            targets[item] = dict(fused=keys[:10], selected=keys[:5], citations=refs)
        result[name] = dict(targets=targets, verdict=EXPECTED.get(name, "yes"))
    return result


@pytest.mark.parametrize("fault", ["none", "fused", "selected", "citations", "extra", "wrong", "failed",
                                   "wrong_owner", "int_id", "short", "duplicate", "unselected", "no_target"])
def test_frozen_denominators(fault):
    """TEST-347 / SC-347 漏证只记首次发生阶段，冲突要保留正反原片，失败不缩小分母。"""
    from knowledge.test.query import bge_distractors as experiment

    rows = _reference()
    target = rows["D5"]["targets"]["D5"]
    if fault in ("fused", "selected", "citations"):
        target["citations"].pop()
        if fault in ("fused", "selected"):
            target["selected"].pop()
        if fault == "fused":
            target["fused"][4] = "9200000000000070"  # D5 同型号、第十条干扰。
    elif fault == "extra":
        rows["D3"]["targets"]["D3"]["citations"].append("9100000000000052")
    elif fault == "wrong":
        rows["D5"]["verdict"] = "yes"
    elif fault == "failed":
        del rows["D5"]
    elif fault == "wrong_owner":
        target["fused"][-1] = "9100000000000032"
    elif fault == "int_id":
        target["fused"][-1] = int(target["fused"][-1])
    elif fault == "short":
        target["fused"].pop()
    elif fault == "duplicate":
        target["fused"][-1] = target["fused"][0]
    elif fault == "unselected":
        target["citations"].append(target["fused"][-1])
    elif fault == "no_target":
        del rows["D5"]["targets"]["D5"]
    assert hasattr(experiment, "summarize"), "未区分首轮召回、重排及引用损失"
    report = experiment.summarize(rows, wide=True)
    assert report["ok"] is (fault == "none")
    assert len(report["rows"]) == 9 and report["required"] == 34 and report["targets"] == 34
    if fault in ("none", "fused", "selected", "citations", "extra", "wrong"):
        assert report["complete"] and report["correct"] == (8 if fault == "wrong" else 9)
        assert report["extra"] == int(fault == "extra")
        assert [report[k] for k in ("fused", "selected", "citations")] == {
            "fused": [33, 33, 33], "selected": [34, 33, 33], "citations": [34, 34, 33],
        }.get(fault, [34, 34, 34])
        if fault in ("fused", "selected", "citations"):
            assert report["rows"]["D5"]["missing"] == {fault: ["9100000000000065"]}
    else:
        assert not report["complete"] and report["rows"]["D5"]["error"] == "invalid_or_failed"


def test_distractor_cli_no_silent_success(isolated, tmp_path, monkeypatch, capsys):
    import sys
    from contextlib import nullcontext
    from knowledge.test.query import bge_milvus_probe as probe

    call = Mock(return_value=dict(results={"ok": False}))
    monkeypatch.setattr(probe, "_run", call)
    monkeypatch.setattr(probe, "sys", SimpleNamespace(flags=SimpleNamespace(isolated=True),
                                                     path=[], stderr=sys.stderr))
    monkeypatch.setattr(probe, "TemporaryDirectory", lambda **kw: nullcontext(tmp_path))
    with monkeypatch.context() as patch:
        patch.setattr(probe.os, "environ", {})
        patch.setattr(sys, "argv", ["probe", str(tmp_path), "--distractors"])
        assert probe.main() == 1
        call.assert_called_once_with(tmp_path, tmp_path, modes=False, distractors=True)
        assert json.loads(capsys.readouterr().out) == {"results": {"ok": False}}
        patch.setattr(sys, "argv", ["probe", str(tmp_path), "--distractors", "--modes"])
        with pytest.raises(SystemExit) as error:
            probe.main()
        assert error.value.code == 2 and call.call_count == 1


@pytest.mark.parametrize("fault", ["", "failed"])
def test_paired_execution(encoded, monkeypatch, fault):
    from contextlib import contextmanager
    from knowledge.test.query import bge_distractors as exp, bge_milvus_store as store, bge_replay

    observed, active = [], []

    @contextmanager
    def database():
        assert not active
        active.append(object())
        try:
            yield active[0]
        finally:
            active.clear()

    def run(intent, docs, queries, *, lite):
        assert lite is active[0] and tuple(queries) == TEXTS
        name = next(key for key, ref in mode_cases().items() if ref == intent)
        wide = len(docs) == 135
        observed.append((name, len(docs), docs[0]["dense_vector"][0]))
        if wide and fault and name == "D2":
            raise RuntimeError("PRIVATE")
        row = _reference()[name]
        if not wide:
            for target in row["targets"].values():
                target["fused"] = target["fused"][:5]
        return row

    insert = Mock()
    monkeypatch.setattr(store, "open_lite", database)
    monkeypatch.setattr(store, "load_corpus", insert)
    monkeypatch.setattr(bge_replay, "_one", run)
    assert hasattr(exp, "compare"), "缺少配对执行"
    report = exp.compare(encoded)
    assert observed == [(name, n, 1.) for n in (45, 135) for name in mode_cases()]
    assert report["ok"] is (not fault)
    assert report["base"]["ok"] and report["expanded"]["complete"] is (not fault)
    assert "PRIVATE" not in str(report) and not active
    assert [call.kwargs for call in insert.call_args_list] == [{"distractors": False}, {"distractors": True}]
    assert insert.call_args_list[0].args[1] == insert.call_args_list[1].args[1][:45]


def test_first_stage_is_actual_sdk_order(ranked, monkeypatch):
    """不能用重写后的 RRF 顺序代表向量库实测名次。"""
    from knowledge.test.query.bge_replay import AgentGraph, _one

    original = AgentGraph.rank

    def swapped(self, *args):
        state = original(self, *args)
        state["rankings"]["g1"]["fused"].reverse()
        return state

    monkeypatch.setattr(AgentGraph, "rank", swapped)
    docs, queries, _ = ranked
    with pytest.raises(ValueError, match="lite_ranking_mismatch"):
        _one(mode_cases()["D2"], docs, queries, lite=Client(docs))


def test_worker_diagnoses_correct_group(monkeypatch, tmp_path):
    fake = SimpleNamespace(returncode=0, stdout='{"queries":{},"queries":{}}')
    monkeypatch.setattr(bge_probe.subprocess, "run", lambda *a, **kw: fake)
    for stage in ("encode-distractors", "encode-modes"):
        with pytest.raises(RuntimeError, match="^" + stage + ": duplicate_field$"):
            bge_probe.worker(stage, tmp_path, tmp_path)


@pytest.mark.parametrize("fault", ["open", "load", "close"])
def test_database_fault_preserves_both_groups(encoded, monkeypatch, fault):
    """TEST-347 基础组实例失败不能跳过下一组，释放失败也不得计为正常实测。"""
    from contextlib import contextmanager
    from knowledge.test.query import bge_distractors as exp, bge_milvus_store as store, bge_replay

    clients = []

    @contextmanager
    def database():
        index = len(clients)
        clients.append(index)
        if index == 0 and fault == "open":
            raise RuntimeError("PRIVATE")
        yield index
        if index == 0 and fault == "close":
            raise RuntimeError("PRIVATE")

    def insert(client, rows, **kwargs):
        if client == 0 and fault == "load":
            raise ValueError("PRIVATE")

    def run(intent, *args, **kwargs):
        name = next(key for key, ref in mode_cases().items() if ref == intent)
        return _reference()[name]

    monkeypatch.setattr(store, "open_lite", database)
    monkeypatch.setattr(store, "load_corpus", insert)
    monkeypatch.setattr(bge_replay, "_one", run)
    result = exp.compare(encoded)
    assert not result["ok"] and not result["base"]["complete"] and result["expanded"]["ok"]
    assert result["base"]["error"] == "database_failure" and "PRIVATE" not in str(result)
    assert len(result["base"]["rows"]) == 9 and result["base"]["required"] == 34
