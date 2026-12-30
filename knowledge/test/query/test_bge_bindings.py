"""TEST-277 / SC-277 并发检索与一次定向补查使用真实 SDK 请求和合成向量。"""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest

from knowledge.processor.query_process.agent.planning import search_text
from knowledge.processor.query_process.prompt import HYDE_PROMPT_TEMPLATE
from knowledge.test.query.bge_cases import cases, corpus
from knowledge.tools.milvus_utils import build_hybrid_search_requests, execute_hybrid_search

D3 = "D3 HDMI 与 VGA 同时输出 1080p 75Hz"
HYPOTHESIS = "D3 配有 HDMI 和 VGA 接口。"
COMBINED = D3 + " " + HYPOTHESIS
PROMPT = HYDE_PROMPT_TEMPLATE.format(query=D3)


@pytest.fixture
def inputs(isolated):
    docs = [dict(row, dense_vector=[1.], sparse_vector={4: .5}) for row in corpus()]
    texts = dict.fromkeys(search_text(g) for intent in cases().values() for g in intent.goals)
    queries = {t: {"dense": [float(i)], "sparse": {4: .3}} for i, t in enumerate((*texts, COMBINED), 1)}
    return docs, queries


def search(client, item, vectors):
    reqs = build_hybrid_search_requests(vectors["dense"][0], vectors["sparse"][0],
                                        filter_expr=f'item_name in ["{item}"]', top_k=10)
    return execute_hybrid_search(client, "bge_replay", reqs, top_k=10,
                                 output_fields=["chunk_id", "content", "item_name", "title"])[0]


@pytest.mark.parametrize("case", cases())
def test_bge_bindings_parallel(case, inputs):
    from knowledge.test.query.bge_bindings import Bindings, hyde_text
    intent = cases()[case]
    client = Bindings(intent, *inputs)
    barrier = Barrier(len(intent.goals))

    def submit(goal):
        vectors = client.embed([search_text(goal)])
        barrier.wait(timeout=3)
        return (goal.item, "embedding"), search(client, goal.item, vectors)

    with ThreadPoolExecutor(len(intent.goals)) as pool:
        rows = dict(pool.map(submit, intent.goals))
    if case == "D3":
        assert hyde_text() == COMBINED
        assert client.invoke(PROMPT).content == HYPOTHESIS
        rows["D3", "hyde"] = search(client, "D3", client.embed([COMBINED]))
        assert rows["D3", "hyde"][0]["distance"] != rows["D3", "embedding"][0]["distance"]
    expected = client.check()
    assert expected.keys() == rows.keys()
    for key, hits in rows.items():
        assert len(hits) == 5 and all(h["entity"]["item_name"] == key[0] for h in hits)
        assert expected[key] == [(str(h["entity"]["chunk_id"]), h["entity"]["content"],
                                  h["entity"]["title"], h["distance"]) for h in hits]


@pytest.mark.parametrize("fault", [
    "duplicate", "repeat_search", "before_embed", "other_goal", "other_case", "wrong_dense",
    "wrong_sparse", "twice_embed", "missing_search", "missing_goal", "wrong_thread", "retry",
])
def test_bge_bindings_consume_once(inputs, fault):
    from knowledge.test.query.bge_bindings import Bindings

    docs, queries = inputs
    # 向量相同也必须按本次输入区分目标，不能事后从过滤表达式反向认领。
    queries["B2 接口"] = queries["A1 接口"]
    client = Bindings(cases()["compare"], docs, queries)
    if fault == "before_embed":
        with pytest.raises(ValueError):
            search(client, "A1", {"dense": [[1.]], "sparse": [{4: .3}]})
        return
    vectors = client.embed(["A1 接口"])
    if fault == "wrong_thread":
        with ThreadPoolExecutor(1) as pool, pytest.raises(ValueError):
            pool.submit(search, client, "A1", vectors).result()
        return
    if fault == "twice_embed":
        with pytest.raises(ValueError):
            client.embed(["B2 接口"])
        return
    if fault in ("other_goal", "wrong_dense", "wrong_sparse", "retry"):
        if fault.startswith("wrong"):
            vectors[fault[6:]] = [[-1.]] if fault.endswith("dense") else [{4: 0.}]
        item = "B2" if fault in ("other_goal", "retry") else "A1"
        with pytest.raises(ValueError):
            search(client, item, vectors)
        if fault == "retry":
            with pytest.raises(ValueError):
                search(client, "A1", vectors)
        return
    search(client, "A1", vectors)
    if fault in ("duplicate", "repeat_search", "other_case"):
        with pytest.raises(ValueError):
            if fault == "repeat_search":
                search(client, "A1", vectors)
            else:
                client.embed([D3 if fault == "other_case" else "A1 接口"])
        return
    if fault == "missing_search":
        client.embed(["B2 接口"])
    with pytest.raises(ValueError):
        client.check()


@pytest.mark.parametrize("fault", ["wrong_prompt", "other_case", "early", "twice", "no_prompt",
                                   "missing_hyde", "prompt_without_search", "extra_after_success"])
def test_bge_bindings_hyde(inputs, fault):
    from knowledge.test.query.bge_bindings import Bindings
    intent = cases()["D1" if fault == "other_case" else "D3"]
    client = Bindings(intent, *inputs)
    if fault == "early":
        with pytest.raises(ValueError):
            client.invoke(PROMPT)
        return
    for goal in intent.goals:
        search(client, goal.item, client.embed([search_text(goal)]))
    if fault in ("wrong_prompt", "other_case"):
        with pytest.raises(ValueError):
            client.invoke(PROMPT + " " if fault == "wrong_prompt" else PROMPT)
        return
    if fault == "no_prompt":
        with pytest.raises(ValueError):
            client.embed([COMBINED])
        return
    if fault != "missing_hyde":
        client.invoke(PROMPT)
    if fault == "twice":
        with pytest.raises(ValueError):
            client.invoke(PROMPT)
        return
    if fault == "extra_after_success":
        search(client, "D3", client.embed([COMBINED]))
        with pytest.raises(ValueError):
            client.embed(["B2 接口"])
    with pytest.raises(ValueError):
        client.check()


@pytest.mark.parametrize("fault", ["missing", "extra", "no_hyde", "no_goal", "duplicate_id",
                                   "scope", "omission", "extra_doc", "title", "content"])
def test_bge_bindings_frozen_inputs(inputs, fault):
    from knowledge.test.query.bge_bindings import Bindings
    docs, queries = inputs
    if fault == "missing":
        del queries[D3]
    elif fault == "extra":
        queries["D9"] = queries[D3]
    elif fault == "no_hyde":
        del queries[COMBINED]
    elif fault == "no_goal":
        del queries["A1 接口"]
    elif fault == "duplicate_id":
        docs[1]["chunk_id"] = docs[0]["chunk_id"]
    elif fault == "scope":
        docs[1]["item_name"] = "B2"
    elif fault == "omission":
        docs.pop()
    elif fault == "extra_doc":
        docs.append(docs[0])
    else:
        docs[0][fault] = "其他资料"
    with pytest.raises(ValueError):
        Bindings(cases()["compare"], docs, queries)


def test_bge_bindings_duplicate_threads(inputs):
    from knowledge.test.query.bge_bindings import Bindings
    client = Bindings(cases()["compare"], *inputs)
    barrier = Barrier(2)

    def submit(_):
        barrier.wait(timeout=3)
        try:
            client.embed(["A1 接口"])
            return True
        except ValueError:
            return False

    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(submit, range(2))) == [False, True]
    with pytest.raises(ValueError):
        client.check()
