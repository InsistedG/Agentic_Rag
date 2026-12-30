"""TEST-297 / SC-297 表格手册的五个合成假设，使用真实 SDK 请求和独立查询向量。"""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest

from knowledge.processor.query_process.agent.planning import search_text
from knowledge.processor.query_process.prompt import HYDE_PROMPT_TEMPLATE
from knowledge.test.query.bge_bindings import Bindings, hyde_text
from knowledge.test.query.bge_cases import cases
from knowledge.test.query.bge_tables import table_corpus
from knowledge.test.query.test_bge_bindings import search


_BASE = {g.item: search_text(g) for intent in cases().values() for g in intent.goals}
_ANSWERS = {
    "D1": "D1 配有 HDMI 和 VGA 接口。",
    "D2": "D2 配有 HDMI 和 VGA 接口。",
    "D3": "D3 配有 HDMI 和 VGA 接口。",
    "A1": "A1 提供接口说明。",
    "B2": "B2 提供接口说明。",
}
_COMBINED = {item: _BASE[item] + " " + answer for item, answer in _ANSWERS.items()}
_PROMPT = {item: HYDE_PROMPT_TEMPLATE.format(query=text) for item, text in _BASE.items()}


@pytest.fixture
def inputs(isolated):
    docs = [dict(row, dense_vector=[1.], sparse_vector={4: .5}) for row in table_corpus()]
    queries = {text: {"dense": [float(i)], "sparse": {4: i / 20}}
               for i, text in enumerate((*_BASE.values(), *_COMBINED.values()), 1)}
    assert len(queries) == 14
    return docs, queries


def _first(client, intent):
    return {(item, "embedding"): search(client, item, client.embed([_BASE[item]]))
            for item in intent.items}


@pytest.mark.parametrize("case", cases())
def test_table_hyde_requests(inputs, case):
    intent = cases()[case]
    client = Bindings(intent, *inputs, tables=True)
    rows = _first(client, intent)
    items = [item for item in intent.items if item in _ANSWERS]
    if items:
        barrier = Barrier(len(items))

        def retrieve(item):
            answer = client.invoke(_PROMPT[item])
            assert answer.content == _ANSWERS[item]
            barrier.wait(timeout=3)
            vectors = client.embed([_BASE[item] + " " + answer.content])
            assert vectors["dense"] == [inputs[1][_COMBINED[item]]["dense"]]
            barrier.wait(timeout=3)
            return (item, "hyde"), search(client, item, vectors)

        with ThreadPoolExecutor(len(items)) as pool:
            rows.update(pool.map(retrieve, items))
    assert client.check() == {key: [(str(h["entity"]["chunk_id"]), h["entity"]["content"],
                                     h["entity"]["title"], h["distance"]) for h in hits]
                              for key, hits in rows.items()}


def test_table_hyde_frozen_texts():
    from knowledge.test.query.bge_bindings import table_hyde_texts

    texts = table_hyde_texts()
    assert texts == list(_COMBINED.values()) and texts[2] == hyde_text()
    texts.pop()
    assert table_hyde_texts() == list(_COMBINED.values())



@pytest.mark.parametrize("fault", [
    "early", "wrong_prompt", "wrong_case", "wrong_type", "no_prompt", "repeat_prompt",
    "other_text", "second_prompt", "inflight_prompt", "wrong_thread", "wrong_item", "stale_prompt",
    "empty_search", "missing_goal", "missing_hyde", "repeat_embed", "repeat_search", "after_success",
])
def test_table_hyde_wrong_target(inputs, fault):
    intent = cases()["compare"]
    # 若两目标拿到相同向量，仍须按本次提示和线程绑定，不能仅凭向量值或先后顺序认领。
    inputs[1][_COMBINED["B2"]] = inputs[1][_COMBINED["A1"]]
    client = Bindings(intent, *inputs, tables=True)
    if fault == "early":
        search(client, "A1", client.embed([_BASE["A1"]]))
        with pytest.raises(ValueError):
            client.invoke(_PROMPT["A1"])
        return
    _first(client, intent)
    if fault in ("wrong_prompt", "wrong_case", "wrong_type"):
        with pytest.raises(ValueError):
            client.invoke({"wrong_prompt": _PROMPT["A1"] + " ", "wrong_case": _PROMPT["D3"],
                           "wrong_type": [_PROMPT["A1"]]}[fault])
        return
    if fault == "no_prompt":
        with pytest.raises(ValueError):
            client.embed([_COMBINED["A1"]])
        return
    if fault == "missing_hyde":
        with pytest.raises(ValueError):
            client.check()
        return
    client.invoke(_PROMPT["A1"])
    if fault in ("repeat_prompt", "second_prompt"):
        with pytest.raises(ValueError):
            client.invoke(_PROMPT["A1" if fault == "repeat_prompt" else "B2"])
        return
    if fault == "other_text":
        with pytest.raises(ValueError):
            client.embed([_COMBINED["B2"]])
        return
    if fault == "wrong_thread":
        with ThreadPoolExecutor(1) as pool, pytest.raises(ValueError):
            pool.submit(client.embed, [_COMBINED["A1"]]).result()
        return
    vectors = client.embed([_COMBINED["A1"]])
    if fault == "inflight_prompt":
        with pytest.raises(ValueError):
            client.invoke(_PROMPT["B2"])
        return
    if fault == "wrong_item":
        with pytest.raises(ValueError):
            search(client, "B2", vectors)
        return
    if fault == "empty_search":
        with pytest.raises(ValueError):
            client.check()
        return
    search(client, "A1", vectors)
    if fault in ("stale_prompt", "repeat_embed"):
        with pytest.raises(ValueError):
            client.embed([_COMBINED["A1" if fault == "repeat_embed" else "B2"]])
        return
    if fault == "repeat_search":
        with pytest.raises(ValueError):
            search(client, "A1", vectors)
        return
    if fault == "after_success":
        client.invoke(_PROMPT["B2"])
        search(client, "B2", client.embed([_COMBINED["B2"]]))
        assert len(client.check()) == 4
        with pytest.raises(ValueError):
            client.invoke(_PROMPT["B2"])
    with pytest.raises(ValueError):
        client.check()


@pytest.mark.parametrize("swap", [True, False])
def test_table_hyde_parallel_mixup(inputs, swap):
    intent = cases()["compare"]
    client = Bindings(intent, *inputs, tables=True)
    _first(client, intent)
    barrier = Barrier(2)

    def submit(item):
        other = "B2" if item == "A1" else "A1"
        barrier.wait(timeout=3)
        try:
            client.invoke(_PROMPT[item if swap else "A1"])
            if swap:
                barrier.wait(timeout=3)
                client.embed([_COMBINED[other]])
        except ValueError:
            return False
        return True

    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(submit, intent.items))
    assert sum(results) == (0 if swap else 1)
    with pytest.raises(ValueError):
        client.check()


@pytest.mark.parametrize("field,value", [
    ("file_title", "改名"), ("parent_title", None), ("part", False), ("part", 0.0),
    ("title", "其他标题"), ("content", "错误数据"), ("chunk_id", 9100000000000002), ("item_name", "B2"),
])
def test_table_binding_fields(inputs, field, value):
    docs, queries = inputs
    docs[1][field] = value
    with pytest.raises(ValueError):
        Bindings(cases()["compare"], docs, queries, tables=True)


@pytest.mark.parametrize("fault", [
    "extra", "missing", "base", "old", "mistyped", "malformed", "old_docs", "old_mode",
])
def test_table_binding_manifest(inputs, fault):
    from knowledge.test.query.bge_cases import corpus

    docs, queries = inputs
    mode = True
    if fault == "extra":
        queries["D5 补查"] = queries[_BASE["D5"]]
    elif fault == "missing":
        del queries[_COMBINED["D2"]]
    elif fault == "base":
        del queries[_BASE["D1"]]
    elif fault == "old":
        queries = {t: q for t, q in queries.items() if t in _BASE.values() or t == hyde_text()}
    elif fault == "mistyped":
        mode = 1
    elif fault == "malformed":
        queries[_COMBINED["D1"] + " "] = queries.pop(_COMBINED["D1"])
    elif fault == "old_docs":
        docs = corpus()
    else:
        mode = False
    with pytest.raises(ValueError):
        Bindings(cases()["compare"], docs, queries, tables=mode)
