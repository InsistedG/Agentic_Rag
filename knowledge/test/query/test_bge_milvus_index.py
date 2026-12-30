"""TEST-326 / SC-326 请求必须到达临时库，并原样传递已核实的 SDK 结果。"""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
import time

import pytest

from knowledge.test.query.bge_cases import corpus
from knowledge.test.query.bge_live_index import query_texts
from knowledge.test.query.bge_milvus_index import LiteIndex
from knowledge.test.query.test_bge_live_index import _fetch, data
from knowledge.test.query.test_bge_bindings import D3
from knowledge.tools.milvus_utils import query_deadline


def _result(item):
    docs = [row for row in corpus() if row["item_name"] == item]
    return [[dict(chunk_id=int(doc["chunk_id"]), entity=dict(doc, chunk_id=int(doc["chunk_id"])),
                  distance=round(.91 - i * .1, 2)) for i, doc in enumerate(reversed(docs))]]


class Client:
    def __init__(self):
        self.calls = []
        self.result = _result

    def describe_collection(self, **kwargs):
        self.calls.append(("schema", kwargs))
        return {"fields": [{"name": k} for k in ("title", "chunk_id", "item_name", "content")]}

    def hybrid_search(self, **kwargs):
        self.calls.append(("hybrid", kwargs))
        return self.result(kwargs["reqs"][0].expr.split('"')[1])


@pytest.fixture
def pair(data):
    client = Client()
    index = LiteIndex(data, client)
    token = query_deadline.set(time.monotonic() + 10)
    try:
        yield index, client
    finally:
        query_deadline.reset(token)


@pytest.mark.parametrize("text", query_texts())
def test_hybrid_uses_backend(pair, text):
    index, client = pair
    result = _fetch(index, text)
    assert [k for k, _ in client.calls] == ["schema", "hybrid"]
    meta, search = [opts for _, opts in client.calls]
    assert meta["collection_name"] == search["collection_name"] == "bge_replay"
    assert 0 < search["timeout"] <= meta["timeout"] <= 10
    assert result == _result(text.split()[0])[0]
    assert index.search_log == [text]


@pytest.mark.parametrize("case", ["none", "group", "missing", "duplicate", "outer", "no_pk",
                                  "bool", "inner", "float", "content", "title", "item_name",
                                  "infinite", "nan", "ascending", "timeout"])
def test_failure_does_not_use_memory(pair, case):
    index, client = pair
    def broken(item):
        if case == "timeout":
            raise TimeoutError
        rows, = _result(item)
        hit = rows[0]
        if case == "none":
            return None
        if case == "group":
            return [rows, []]
        if case == "missing":
            rows.pop()
        elif case == "duplicate":
            rows[-1] = rows[0]
        elif case == "outer":
            hit["chunk_id"] += 1
        elif case == "no_pk":
            del hit["chunk_id"]
        elif case == "inner":
            hit["entity"]["chunk_id"] += 1
        elif case == "float":
            hit["entity"]["chunk_id"] = float(hit["chunk_id"])
        elif case in ("content", "title", "item_name"):
            hit["entity"][case] = "错位"
        else:
            hit["distance"] = {"infinite": float("inf"), "nan": float("nan"),
                               "ascending": .1, "bool": True}[case]
        return [rows]

    client.result = broken
    with pytest.raises(TimeoutError if case == "timeout" else ValueError):
        _fetch(index, D3)
    assert not index.search_log
    with pytest.raises(ValueError):
        index.hybrid_search()
    assert [k for k, _ in client.calls] == ["schema", "hybrid"]


def test_parallel_targets_are_distinct(pair):
    index, client = pair
    texts = query_texts()
    barrier = Barrier(len(texts))

    def retrieve(text):
        token = query_deadline.set(time.monotonic() + 10)
        try:
            return _fetch(index, text, barrier)
        finally:
            query_deadline.reset(token)

    with ThreadPoolExecutor(max_workers=len(texts)) as pool:
        results = list(pool.map(retrieve, texts))
    assert [k for k, _ in client.calls].count("hybrid") == len(texts)
    assert results == [_result(t.split()[0])[0] for t in texts]
    assert sorted(index.search_log) == sorted(texts)


@pytest.mark.parametrize("bad", ["timeout", "nan", "boolean", "limit", "collection", "filter", "fields",
                                 "weights", "order", "dense", "sparse", "no_budget", "wrong_metric"])
def test_illegal_request_stops_before_search(pair, bad):
    from pymilvus import WeightedRanker
    from knowledge.tools.milvus_utils import build_hybrid_search_requests

    index, client = pair
    if bad == "no_budget":
        query_deadline.set(None)
    vec = index.embed([D3])
    dense, sparse = vec["dense"][0], vec["sparse"][0]
    if bad == "dense":
        dense[0] = True
    elif bad == "sparse":
        sparse[next(iter(sparse))] = False
    reqs = build_hybrid_search_requests(
        dense, sparse, filter_expr='item_name in ["D1"]' if bad == "filter" else 'item_name in ["D3"]',
        top_k=10, dense_search_params={"metric_type": "L2"} if bad == "wrong_metric" else None)
    timeout = {"timeout": -1, "boolean": True, "nan": float("nan")}.get(bad, 1.)
    with pytest.raises(ValueError):
        index.hybrid_search(collection_name="other" if bad == "collection" else "bge_replay",
                            reqs=reqs[::-1] if bad == "order" else reqs,
                            ranker=WeightedRanker(.4, .6) if bad == "weights" else WeightedRanker(.5, .5),
                            limit=1 if bad == "limit" else 10, timeout=timeout,
                            output_fields=[] if bad == "fields" else ["chunk_id", "content", "item_name", "title"])
    assert not client.calls
    with pytest.raises(ValueError):
        index.hybrid_search()


@pytest.mark.parametrize("method", ["describe", "hybrid"])
def test_lite_caps_timeout_by_remaining_deadline(pair, method):
    index, client = pair
    if method == "describe":
        index.describe_collection(collection_name="bge_replay", timeout=60)
    else:
        from pymilvus import WeightedRanker
        from knowledge.tools.milvus_utils import build_hybrid_search_requests

        vec = index.embed([D3])
        reqs = build_hybrid_search_requests(vec["dense"][0], vec["sparse"][0],
                                            filter_expr='item_name in ["D3"]', top_k=10)
        index.hybrid_search(collection_name="bge_replay", reqs=reqs, ranker=WeightedRanker(.5, .5),
                            limit=10, timeout=60, output_fields=["chunk_id", "content", "item_name", "title"])
    assert 0 < client.calls[-1][1]["timeout"] <= 10
