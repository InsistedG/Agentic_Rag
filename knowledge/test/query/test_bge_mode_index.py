"""TEST-339 / SC-339 合成预编码向量与真实 SDK 请求，模型和 Lite 服务均用替身。"""
from concurrent.futures import ThreadPoolExecutor
import json
from threading import Barrier
from types import SimpleNamespace
from time import monotonic

import pytest

from knowledge.test.query import bge_probe
from knowledge.test.query.bge_cases import corpus
from knowledge.test.query.bge_live_index import LiveIndex, query_texts
from knowledge.test.query.bge_milvus_index import LiteIndex
from knowledge.test.query.test_bge_bindings import COMBINED, D3, PROMPT, search
from knowledge.test.query.test_bge_live_index import _TEXTS, _fetch, _unit
from knowledge.test.query.test_bge_milvus_index import Client
from knowledge.tools.milvus_utils import query_deadline


ADDED = tuple(text.replace("75Hz", "60Hz") for text in _TEXTS[:7])
ALL = _TEXTS + ADDED


def _manifest(texts=ALL):
    return dict(
        documents=[dict(row, dense_vector=_unit(i % 5), sparse_vector={str(i % 5): 1.})
                   for i, row in enumerate(corpus())],
        queries={text: {"dense": _unit(i), "sparse": {str(i): 1.}} for i, text in enumerate(texts)},
    )


def test_modes_keep_original_ten_first():
    assert query_texts() == query_texts(modes=False) == _TEXTS
    assert query_texts(modes=True) == ALL
    assert len(set(ALL)) == 17


@pytest.mark.parametrize("bad", [None, "", "1", 0, 1, 1.0, (), []])
def test_modes_require_explicit_boolean(bad):
    payload = _manifest(ALL if bad else _TEXTS)
    with pytest.raises(ValueError):
        query_texts(modes=bad)
    with pytest.raises(ValueError):
        LiveIndex(payload, modes=bad)
    with pytest.raises(ValueError):
        LiteIndex(payload, Client(), modes=bad)


@pytest.fixture
def deadline(isolated):
    token = query_deadline.set(monotonic() + 15)
    try:
        yield
    finally:
        query_deadline.reset(token)


def test_modes_roundtrip_and_sdk_targets(deadline):
    payload = _manifest()
    client = Client()
    memory = LiveIndex(payload, modes=True)
    lite = LiteIndex(payload, client, modes=True)
    assert payload == _manifest()
    payload["queries"].clear()
    for i, text in enumerate(ALL):
        item = text.split()[0]
        for index in (memory, lite):
            rows = _fetch(index, text)
            assert len(rows) == 5 and all(hit["entity"]["item_name"] == item for hit in rows)
        (schema, _), (method, opts) = client.calls[-2:]
        assert (schema, method) == ("schema", "hybrid")
        dense, sparse = opts["reqs"]
        assert dense.data == [_unit(i)] and sparse.data == [{i: 1.}]
        assert dense.expr == sparse.expr == f'item_name in ["{item}"]'
    assert tuple(lite.search_log) == ALL and len(client.calls) == 34


@pytest.mark.parametrize("stage,expected", [("encode-delivery", _TEXTS), ("encode-modes", ALL)])
def test_modes_preencode_in_order(isolated, monkeypatch, stage, expected):
    from knowledge.processor.import_process.nodes.bge_embedding import BgeEmbeddingNode
    from knowledge.tools import embedding_utils, reranker_utils

    encoded, checked = [], []
    model = SimpleNamespace(model=object())

    def documents(self, state):
        assert state["chunks"] == corpus()
        return dict(chunks=[dict(row, dense_vector=_unit(i), sparse_vector={i: 1.})
                            for i, row in enumerate(state["chunks"])])

    def encode(values):
        text, = values
        i = len(encoded)
        encoded.append(text)
        return dict(dense=[_unit(i)], sparse=[{i: 1.}])

    monkeypatch.setattr(BgeEmbeddingNode, "process", documents)
    monkeypatch.setattr(embedding_utils, "get_bge_m3_model", lambda: model)
    monkeypatch.setattr(embedding_utils, "generate_hybrid_embeddings", encode)
    monkeypatch.setattr(reranker_utils, "get_reranker_model", lambda: pytest.fail("不应启动重排"))
    monkeypatch.setattr(bge_probe, "check_runtime", checked.append)
    payload = bge_probe._measure(stage, None)
    assert checked == [model.model] and tuple(encoded) == tuple(payload["queries"]) == expected
    assert len(payload["documents"]) == 45
    for i, text in enumerate(expected):
        assert payload["queries"][text] == {"dense": _unit(i), "sparse": {i: 1.}}


def test_modes_worker_command(isolated, monkeypatch, tmp_path, capsys):
    """验证父进程的参数和子进程解析，禁止实际创建进程和加载模型。"""
    from io import StringIO
    import sys

    seen = []

    def capture(args, **options):
        assert args[-3:] == ["--worker", "encode-modes", str(tmp_path)]
        assert "-I" in args and options["env"]["PYTHON_DOTENV_DISABLED"] == "1"
        assert options["env"]["HF_HUB_OFFLINE"] == "1" and options["input"] == "null"
        return SimpleNamespace(returncode=0, stdout='{"encoded": 17}')

    monkeypatch.setattr(bge_probe.subprocess, "run", capture)
    assert bge_probe.worker("encode-modes", tmp_path, tmp_path) == {"encoded": 17}
    monkeypatch.setattr(bge_probe, "check_models", lambda root: seen.append(root))
    monkeypatch.setattr(bge_probe, "_measure", lambda stage, data: seen.append((stage, data)) or {"encoded": 17})
    monkeypatch.setattr(bge_probe, "sys", SimpleNamespace(
        flags=SimpleNamespace(isolated=True), path=[], addaudithook=seen.append,
        stdin=StringIO("null"), stderr=sys.stderr))
    monkeypatch.setattr(sys, "argv", ["probe", "--worker", "encode-modes", str(tmp_path)])
    assert bge_probe.main() == 0
    assert json.loads(capsys.readouterr().out) == {"encoded": 17}
    assert seen == [tmp_path, bge_probe._offline, ("encode-modes", None)]


@pytest.mark.parametrize("fault", ["missing", "extra", "wrong_rate", "wrong_item", "wrong_order",
                                   "no_hyde", "bad_sparse", "document", "old_only"])
def test_modes_reject_modified_manifest(isolated, fault):
    payload = _manifest()
    queries = payload["queries"]
    if fault == "missing":
        del queries[ADDED[-1]]
    elif fault == "extra":
        queries[ADDED[0] + " "] = queries[ADDED[0]]
    elif fault == "wrong_rate":
        queries[ADDED[-1].replace("60Hz", "80Hz")] = queries.pop(ADDED[-1])
    elif fault == "wrong_item":
        queries[ADDED[-1].replace("D5", "D4")] = queries.pop(ADDED[-1])
    elif fault == "wrong_order":
        queries[ADDED[0]] = queries.pop(ADDED[0])
    elif fault == "no_hyde":
        del queries[COMBINED]
    elif fault == "bad_sparse":
        queries[ADDED[-1]]["sparse"] = {"01": 1.}
    elif fault == "document":
        payload["documents"][0]["content"] += "异版"
    elif fault == "old_only":
        payload = _manifest(_TEXTS)
    with pytest.raises(ValueError, match="invalid_live_index"):
        LiveIndex(payload, modes=True)
    with pytest.raises(ValueError, match="invalid_live_index"):
        LiteIndex(payload, Client(), modes=True)


@pytest.mark.parametrize("fault", ["missing", "duplicate", "wrong_rate", "wrong_item"])
def test_modes_catalog_drift_before_encoding(isolated, monkeypatch, fault):
    from knowledge.test.query import bge_modes
    from knowledge.test.query.decision_samples import chain

    cases = bge_modes.mode_cases()
    if fault == "missing":
        del cases["D5-60"]
    elif fault == "duplicate":
        cases["D5-60"] = cases["D3-60"]
    elif fault == "wrong_rate":
        cases["D5-60"] = chain("D5", "1080p 50Hz")
    else:
        cases["D5-60"] = chain("D4", "1080p 60Hz")
    monkeypatch.setattr(bge_modes, "mode_cases", lambda: cases)
    assert query_texts() == _TEXTS
    with pytest.raises(ValueError):
        query_texts(modes=True)


def test_modes_duplicate_target_in_json(isolated, monkeypatch, tmp_path):
    # json.loads 默认保留最后一个同名键。即使覆盖后仍有全部十七个目标，也必须拒绝。
    wire = json.dumps(_manifest()).replace('"queries": {', '"queries": {' + json.dumps(ADDED[-1]) + ': {},')
    assert json.loads(wire) == _manifest()
    monkeypatch.setattr(bge_probe.subprocess, "run", lambda *a, **kw: SimpleNamespace(returncode=0, stdout=wire))
    with pytest.raises(RuntimeError):
        bge_probe.worker("encode-modes", tmp_path, tmp_path)


@pytest.mark.parametrize("lite", [False, True], ids=["memory", "lite"])
@pytest.mark.parametrize("same_values", [False, True], ids=["different", "equal"])
@pytest.mark.parametrize("field", ["dense", "sparse"])
def test_modes_must_consume_this_embedding(deadline, lite, same_values, field):
    """D3 两种频率的过滤式一样，即使向量数值相同也不能重放旧请求。"""
    payload, client = _manifest(), Client()
    current = D3.replace("75Hz", "60Hz")
    if same_values:
        payload["queries"][current] = payload["queries"][D3].copy()
    index = LiteIndex(payload, client, modes=True) if lite else LiveIndex(payload, modes=True)
    previous = index.embed([D3])
    assert len(search(index, "D3", previous)) == 5
    now = index.embed([current])
    legitimate = {kind: rows[:] for kind, rows in now.items()}
    now[field][0] = previous[field][0]
    with pytest.raises(ValueError):
        search(index, "D3", now)
    with pytest.raises(ValueError):
        search(index, "D3", legitimate)
    assert len(_fetch(index, current)) == 5
    if lite:
        assert index.search_log == [D3, current]
        assert [name for name, _ in client.calls].count("hybrid") == 2


def test_old_mode_and_hyde_stay_closed(deadline):
    client = Client()
    for factory in (LiveIndex, lambda data, **options: LiteIndex(data, client, **options)):
        with pytest.raises(ValueError):
            factory(_manifest())
        old = factory(_manifest(_TEXTS))
        for text in ADDED:
            with pytest.raises(ValueError):
                old.embed([text])
        index = factory(_manifest(), modes=True)
        with pytest.raises(ValueError):
            index.invoke(PROMPT.replace("75Hz", "60Hz"))
        with pytest.raises(ValueError):
            index.embed([COMBINED.replace("75Hz", "60Hz")])
        assert len(_fetch(index, COMBINED)) == 5


def test_modes_simultaneous_rates_same_item(isolated):
    """既要区分同时在途的目标，也要保证取证回执记录原条件。"""
    client = Client()
    index = LiteIndex(_manifest(), client, modes=True)
    barrier = Barrier(2)

    def fetch(text):
        token = query_deadline.set(monotonic() + 15)
        try:
            return len(_fetch(index, text, barrier))
        finally:
            query_deadline.reset(token)

    texts = [D3, D3.replace("75Hz", "60Hz")] * 4
    with ThreadPoolExecutor(2) as pool:
        assert list(pool.map(fetch, texts)) == [5] * len(texts)
    assert sorted(index.search_log) == sorted(texts)
    assert sorted(req["reqs"][0].data[0].index(1.) for name, req in client.calls if name == "hybrid") == sorted(
        ALL.index(text) for text in texts)


@pytest.mark.parametrize("fault", ["timeout", "filter", "dense", "sparse", "empty", "rate", "hyde"])
def test_modes_bad_request_consumed_and_recoverable(deadline, fault):
    client = Client()
    index = LiteIndex(_manifest(), client, modes=True)
    current = D3.replace("75Hz", "60Hz")
    vectors = index.embed([current])
    if fault == "dense":
        vectors["dense"][0][:] = _unit(ALL.index(D3))
    elif fault == "sparse":
        vectors["sparse"][0].clear()
        vectors["sparse"][0][ALL.index(D3)] = 1.
    with pytest.raises(ValueError):
        if fault == "timeout":
            token = query_deadline.set(monotonic() + 5)
            try:
                search(index, "D3", vectors)
            finally:
                query_deadline.reset(token)
        elif fault == "empty":
            index.hybrid_search()
        elif fault == "rate":
            index.embed([D3])
        elif fault == "hyde":
            index.invoke(PROMPT)
        else:
            search(index, "D1" if fault == "filter" else "D3", vectors)
    with pytest.raises(ValueError):
        search(index, "D3", vectors)
    assert not index.search_log and all(name != "hybrid" for name, _ in client.calls)
    assert len(_fetch(index, D3)) == 5 and index.search_log == [D3]
