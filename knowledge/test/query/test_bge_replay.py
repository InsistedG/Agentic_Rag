"""TEST-275 / SC-275 两路请求走真实 SDK，分数替身仅用于本组测试。"""
import json
from types import SimpleNamespace

import pytest

from knowledge.processor.query_process.agent.planning import search_text
from knowledge.test.query.bge_cases import EXPECTED, cases, corpus, gold


@pytest.fixture
def inputs(isolated, monkeypatch):
    from knowledge.tools import reranker_utils

    documents, scores = corpus(), {}
    for n, row in enumerate(documents):
        i = n % 5
        row.update(dense_vector=[[.4, .1, .5, 0., .2][i], 0.],
                   sparse_vector={3: [.3, .7, .01, .2, .1][i], 4: 1.})
        scores[row["content"]] = [.01, .96, 0., .94, .97][i]
    queries = {search_text(g): {"dense": [1., 0.], "sparse": {3: 1.}}
               for intent in cases().values() for g in intent.goals}
    model = SimpleNamespace(compute_score=lambda pairs: [scores[p[1]] for p in pairs])
    monkeypatch.setattr(reranker_utils, "get_reranker_model", lambda: model)
    return documents, queries, model


def test_bge_replay_orders(inputs):
    """TEST-275 / SC-275 真实工具、任务融合、断崖截断和判定，保留大整数原片。"""
    from knowledge.test.query.bge_replay import replay
    from knowledge.tools import embedding_utils, milvus_utils

    docs, queries, _ = inputs
    before = embedding_utils.generate_hybrid_embeddings, milvus_utils.get_milvus_client
    result = replay(docs, queries)
    assert before == (embedding_utils.generate_hybrid_embeddings, milvus_utils.get_milvus_client)
    assert result == json.loads(json.dumps(result, allow_nan=False))
    assert {key: row["verdict"] for key, row in result.items()} == EXPECTED
    for case, row in result.items():
        assert set(row["targets"]) == set(cases()[case].items)
        for name, target in row["targets"].items():
            ids = [d["chunk_id"] for d in docs if d["item_name"] == name]
            assert target == {"fused": [ids[i] for i in [1, 0, 2, 4, 3]],
                              "selected": [ids[i] for i in [4, 1, 3]],
                              "citations": gold()[name]}


@pytest.mark.parametrize("error", ["dense", "sparse", "field", "item", "limit", "metric",
                                   "weights", "collection", "projection", "count"])
def test_bge_replay_request(inputs, monkeypatch, error):
    """TEST-275 / SC-275 任一路的查询、范围、检索设置和投影都不能漂移。"""
    from pymilvus import AnnSearchRequest
    from knowledge.test.query.bge_replay import replay
    from knowledge.tools import milvus_utils

    original = milvus_utils.execute_hybrid_search

    def mutate(**opts):
        reqs = opts["search_requests"]
        if error == "weights":
            opts["ranker_weights"] = (.6, .4)
        elif error == "collection":
            opts["collection_name"] = "other"
        elif error == "projection":
            opts["output_fields"] = opts["output_fields"][:-1]
        elif error == "count":
            reqs.pop()
        else:
            idx = int(error != "dense")
            r = reqs[idx]
            reqs[idx] = AnnSearchRequest(
                data={"dense": [[0., 1.]], "sparse": [{4: 1.}]}.get(error, r.data),
                anns_field="other" if error == "field" else r.anns_field,
                expr='item_name in ["A1"]' if error == "item" else r.expr,
                param={"metric_type": "L2"} if error == "metric" else r.param,
                limit=3 if error == "limit" else r.limit)
        return original(**opts)

    monkeypatch.setattr(milvus_utils, "execute_hybrid_search", mutate)
    with pytest.raises(ValueError, match="retrieval"):
        replay(*inputs[:2])


@pytest.mark.parametrize("error", ["query", "extra", "scope", "duplicate", "shape", "overflow",
                                   "nonfinite", "incomplete", "failed"])
def test_bge_replay_incomplete(inputs, error):
    """TEST-275 / SC-275 缺测与降级不得当作零分或有效排名。"""
    from knowledge.test.query.bge_replay import replay

    docs, queries, model = inputs
    if error == "query":
        queries.popitem()
    elif error == "extra":
        queries["unexpected"] = next(iter(queries.values()))
    elif error == "scope":
        docs[0]["item_name"] = "D1"
    elif error == "duplicate":
        docs[0]["chunk_id"] = docs[1]["chunk_id"]
    elif error == "shape":
        docs[0]["dense_vector"].pop()
    elif error == "overflow":
        docs[0]["sparse_vector"][3] = float("inf")
    elif error == "nonfinite":
        model.compute_score = lambda pairs: [float("nan")] * len(pairs)
    elif error == "incomplete":
        model.compute_score = lambda pairs: [1.]
    else:
        def failed(pairs):
            raise RuntimeError
        model.compute_score = failed
    with pytest.raises(ValueError):
        replay(docs, queries)


@pytest.mark.parametrize("field", ["chunk_id", "title", "content"])
def test_bge_replay_identity(inputs, monkeypatch, field):
    """TEST-275 / SC-275 即使五条都属于目标型号，原片的 ID、标题与正文也不能漂移。"""
    from knowledge.test.query.bge_replay import replay
    from knowledge.tools import milvus_utils

    original = milvus_utils.execute_hybrid_search

    def corrupt(**opts):
        hits = original(**opts)
        hits[0][0]["entity"][field] = 9007199254740993 if field == "chunk_id" else "其他合成资料"
        return hits

    monkeypatch.setattr(milvus_utils, "execute_hybrid_search", corrupt)
    with pytest.raises(ValueError, match="retrieval"):
        replay(*inputs[:2])


def test_bge_replay_hidden_dissent(inputs):
    """TEST-275 / SC-275 反证在断崖截断后可以阻止单侧判断，但没有引用资格。"""
    from knowledge.test.query.bge_replay import replay

    docs, queries, model = inputs
    model.compute_score = lambda pairs: [.97, .96, .94, .01, .0]
    item = replay(docs, queries)["D5"]
    target = item["targets"]["D5"]
    assert item["verdict"] == "unknown" and target["citations"] == []
    assert target["selected"] == target["fused"][:3]
    assert set(gold()["D5"]) - set(target["selected"]) == {gold()["D5"][1]}
