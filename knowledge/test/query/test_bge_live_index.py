"""TEST-313 / SC-313 真实 SDK 请求与合成预编码向量，不启动模型或服务。"""
from concurrent.futures import ThreadPoolExecutor
import json
from threading import Barrier

import pytest

from knowledge.test.query.bge_cases import corpus
from knowledge.test.query.test_bge_bindings import COMBINED, D3, HYPOTHESIS, PROMPT, search


_TEXTS = (
    "H1 双路输出 1080p 75Hz", "D1 HDMI 与 VGA 同时输出 1080p 75Hz",
    "S1 VGA 输入 1080p 75Hz", "S2 HDMI 输入 1080p 75Hz", "D2 HDMI 与 VGA 同时输出 1080p 75Hz",
    D3, "D5 HDMI 与 VGA 同时输出 1080p 75Hz", "A1 接口", "B2 接口", COMBINED,
)


def _unit(index):
    return [0.] * index + [1.] + [0.] * (1023 - index)


@pytest.fixture
def data(isolated):
    documents = [dict(row, dense_vector=_unit(i % 5), sparse_vector={i % 5: 1.})
                 for i, row in enumerate(corpus())]
    queries = {text: {"dense": _unit(i % 5), "sparse": {(i + 1) % 5: 1.}}
               for i, text in enumerate(_TEXTS)}
    return json.loads(json.dumps({"documents": documents, "queries": queries}))


def _fetch(index, text, barrier=None):
    if text == COMBINED:
        assert index.invoke(PROMPT).content == HYPOTHESIS
    vectors = index.embed([text])
    if barrier is not None:
        barrier.wait(timeout=5)
    return search(index, text.split()[0], vectors)


def test_live_preencoded_ten_targets(data):
    from knowledge.test.query.bge_live_index import LiveIndex, query_texts

    assert query_texts() == _TEXTS
    original = json.dumps(data)
    index = LiveIndex(data)
    assert json.dumps(data) == original
    data["documents"].clear()
    data["queries"].clear()
    for i, text in enumerate(_TEXTS):
        source = [d for d in corpus() if d["item_name"] == text.split()[0]]
        expected = sorted([(d, .5 if j in (i % 5, (i + 1) % 5) else 0.) for j, d in enumerate(source)],
                          key=lambda pair: -pair[1])
        rows = _fetch(index, text)
        assert rows == [{"entity": dict(doc, chunk_id=int(doc["chunk_id"])), "distance": score}
                        for doc, score in expected]
        rows[0]["entity"]["content"] = "合成篡改"
        assert _fetch(index, text)[0]["entity"]["content"] == expected[0][0]["content"]


def test_live_concurrent_goals_and_repeated_queries(data):
    from knowledge.test.query.bge_live_index import LiveIndex

    index = LiveIndex(data)
    texts = (_TEXTS[0], _TEXTS[1], COMBINED, _TEXTS[3])
    expected = [_fetch(index, text) for text in texts]
    barrier = Barrier(len(texts))
    with ThreadPoolExecutor(len(texts)) as pool:
        rows = list(pool.map(lambda t: _fetch(index, t, barrier), texts * 4))
    assert rows == expected * 4


@pytest.mark.parametrize("fault", [
    "top", "extra", "absent", "queries", "docs", "missing_doc", "extra_doc", "reversed",
    "missing_query", "extra_query", "no_hyde", "drift", "wrong_scope", "unknown_field", "missing_field",
    "extra_feature", "numeric_key", "missing_query_field", "bad_query", "bad_document", "numeric_id",
])
def test_live_index_rejects_invalid_manifest(data, fault):
    from knowledge.test.query.bge_live_index import LiveIndex

    docs, queries = data["documents"], data["queries"]
    if fault == "top":
        data = []
    elif fault == "extra":
        data["rank_seconds"] = 0.
    elif fault == "absent":
        del data["documents"]
    elif fault == "queries":
        data["queries"] = list(queries)
    elif fault == "docs":
        data["documents"] = tuple(docs)
    elif fault == "missing_doc":
        docs.pop()
    elif fault == "extra_doc":
        docs.append(docs[0])
    elif fault == "reversed":
        docs.reverse()
    elif fault == "missing_query":
        del queries[D3]
    elif fault == "extra_query":
        queries["A1 未覆盖"] = queries[D3]
    elif fault == "no_hyde":
        del queries[COMBINED]
    elif fault == "drift":
        docs[0]["content"] = "合成篡改"
    elif fault == "wrong_scope":
        docs[0]["item_name"] = "B2"
    elif fault == "unknown_field":
        docs[0]["file_title"] = "未知"
    elif fault == "missing_field":
        del docs[0]["title"]
    elif fault == "extra_feature":
        queries[D3]["score"] = 1.
    elif fault == "numeric_key":
        queries[D3]["sparse"] = {1: 1.}
    elif fault == "missing_query_field":
        del queries[D3]["dense"]
    elif fault == "bad_query":
        queries[D3] = []
    elif fault == "bad_document":
        docs[0] = []
    elif fault == "numeric_id":
        docs[0]["chunk_id"] = int(docs[0]["chunk_id"])
    with pytest.raises(ValueError, match="^invalid_live_index$"):
        LiveIndex(data)


@pytest.mark.parametrize("fault", [
    "early_search", "no_prompt", "wrong_prompt", "prompt_list", "repeat_prompt", "wrong_hyde",
    "prompt_in_flight", "pending_prompt", "wrong_mode", "unknown", "empty", "multiple", "tuple",
    "no_text", "wrong_text_type", "second_embed", "bad_dense", "bad_sparse", "wrong_filter",
    "repeat_search", "reused_hyde", "invalid_request",
])
def test_live_rejects_wrong_binding_and_recovers(data, fault):
    from knowledge.test.query.bge_live_index import LiveIndex

    index = LiveIndex(data)
    invalid = {
        "wrong_mode": [D3.replace("75Hz", "60Hz")], "unknown": ["测试未登记输入"],
        "empty": [], "multiple": [D3, D3], "tuple": (D3,), "no_text": None,
        "wrong_text_type": [1], "no_prompt": [COMBINED],
    }
    if fault in invalid:
        with pytest.raises(ValueError):
            index.embed(invalid[fault])
    elif fault in ("wrong_prompt", "prompt_list"):
        with pytest.raises(ValueError):
            index.invoke(PROMPT + " " if fault == "wrong_prompt" else [PROMPT])
    elif fault in ("repeat_prompt", "wrong_hyde", "pending_prompt"):
        index.invoke(PROMPT)
        with pytest.raises(ValueError):
            if fault == "repeat_prompt":
                index.invoke(PROMPT)
            elif fault == "wrong_hyde":
                index.embed([D3])
            else:
                index.hybrid_search()
        with pytest.raises(ValueError):
            index.embed([COMBINED])
    elif fault == "early_search":
        with pytest.raises(ValueError):
            index.hybrid_search()
    elif fault == "reused_hyde":
        _fetch(index, COMBINED)
        with pytest.raises(ValueError):
            index.embed([COMBINED])
    else:
        vec = index.embed([D3])
        if fault == "repeat_search":
            search(index, "D3", vec)
        if fault == "bad_dense":
            vec["dense"][0][0] = .9
        if fault == "bad_sparse":
            vec["sparse"][0].clear()
        with pytest.raises(ValueError):
            if fault == "second_embed":
                index.embed([_TEXTS[0]])
            elif fault == "prompt_in_flight":
                index.invoke(PROMPT)
            elif fault == "invalid_request":
                index.hybrid_search()
            else:
                search(index, "D1" if fault == "wrong_filter" else "D3", vec)
        with pytest.raises(ValueError):
            search(index, "D3", vec)
    # 一个任务中断不能污染工作线程的下一道问题。
    assert len(_fetch(index, COMBINED)) == 5


def test_live_index_not_shared_across_threads_or_instances(data):
    from knowledge.test.query.bge_live_index import LiveIndex

    index, other = LiveIndex(data), LiveIndex(data)
    with ThreadPoolExecutor(1) as pool:
        index.invoke(PROMPT)
        with pytest.raises(ValueError):
            pool.submit(index.embed, [COMBINED]).result()
        with pytest.raises(ValueError):
            other.embed([COMBINED])
        vectors = index.embed([COMBINED])
        with pytest.raises(ValueError):
            pool.submit(search, index, "D3", vectors).result()
        with pytest.raises(ValueError):
            search(other, "D3", vectors)
        assert search(index, "D3", vectors) == pool.submit(_fetch, index, COMBINED).result()


@pytest.mark.parametrize("state", ["prompt", "vector", "search"])
def test_live_abandoned_scope_does_not_leak(data, state):
    from knowledge.test.query.bge_live_index import LiveIndex
    from knowledge.tools.milvus_utils import query_deadline

    index = LiveIndex(data)
    token = query_deadline.set(1.)
    try:
        if state == "prompt":
            index.invoke(PROMPT)
        else:
            vectors = index.embed([D3])
    finally:
        query_deadline.reset(token)
    if state == "prompt":
        with pytest.raises(ValueError):
            index.embed([COMBINED])
    elif state == "search":
        with pytest.raises(ValueError):
            search(index, "D3", vectors)
    assert len(_fetch(index, _TEXTS[0])) == 5


@pytest.mark.parametrize("fault", [
    "missing", "duplicate", "item", "content", "id", "score", "order", "scope", "extra_id",
])
def test_live_requires_all_five_original_hits(data, monkeypatch, fault):
    from knowledge.test.query.bge_live_index import LiveIndex
    from knowledge.test.query.bge_replay import _Memory

    original = _Memory.hybrid_search

    def corrupt(self, **kw):
        rows, = original(self, **kw)
        if fault == "missing":
            rows.pop()
        elif fault == "duplicate":
            rows[0] = rows[1]
        elif fault == "item":
            rows[0]["entity"]["item_name"] = "D2"
        elif fault == "content":
            rows[0]["entity"]["content"] = "合成篡改"
        elif fault == "id":
            rows[0]["entity"]["chunk_id"] = str(rows[0]["entity"]["chunk_id"])
        elif fault == "score":
            rows[-1]["distance"] = float("nan")
        elif fault == "order":
            rows.reverse()
        elif fault == "scope":
            rows[0]["entity"]["version"] = "合成异版"
        elif fault == "extra_id":
            rows[0]["chunk_id"] = 42
        return [rows]

    index = LiveIndex(data)
    with monkeypatch.context() as faulted:
        faulted.setattr(_Memory, "hybrid_search", corrupt)
        with pytest.raises(ValueError):
            _fetch(index, D3)
    assert len(_fetch(index, D3)) == 5


@pytest.mark.parametrize("fault", ["bool_dense", "bool_sparse", "bool_key"])
def test_live_rejects_numerically_equal_non_numeric_input(data, fault):
    from knowledge.test.query.bge_live_index import LiveIndex

    index = LiveIndex(data)
    # 标准 H1 向量稠密首位为 1，稀疏维号和值均为 1。布尔值直接比较也会相等。
    vectors = index.embed([_TEXTS[0]])
    if fault == "bool_dense":
        vectors["dense"][0][0] = True
    elif fault == "bool_sparse":
        vectors["sparse"][0] = {1: True}
    else:
        vectors["sparse"][0] = {True: 1.}
    with pytest.raises(ValueError):
        search(index, "H1", vectors)
    assert len(_fetch(index, _TEXTS[0])) == 5


@pytest.mark.parametrize("document", [True, False])
@pytest.mark.parametrize("fault", [
    "dim", "zero", "nan", "infinity", "boolean", "not_dense", "not_sparse",
    "empty", "negative", "not_canonical", "overflow", "non_ascii", "is_bool", "bad_norm",
])
def test_live_index_rejects_malformed_vectors(data, document, fault):
    from knowledge.test.query.bge_live_index import LiveIndex

    row = data["documents"][-1] if document else data["queries"][COMBINED]
    dense, sparse = ("dense_vector", "sparse_vector") if document else ("dense", "sparse")
    if fault == "dim":
        row[dense].pop()
    elif fault == "zero":
        row[dense] = [0.] * 1024
    elif fault == "nan":
        row[dense][0] = float("nan")
    elif fault == "infinity":
        row[dense][0] = float("inf")
    elif fault == "boolean":
        row[dense][0] = False
    elif fault == "not_dense":
        row[dense] = None
    else:
        row[sparse] = {"not_sparse": [], "empty": {}, "negative": {"1": -1.}, "not_canonical": {"01": 1.},
                       "overflow": {str(2**32 - 1): 1.}, "non_ascii": {"１": 1.}, "is_bool": {"1": True},
                       "bad_norm": {"1": .5}}[fault]
    with pytest.raises(ValueError, match="^invalid_live_index$"):
        LiveIndex(data)
