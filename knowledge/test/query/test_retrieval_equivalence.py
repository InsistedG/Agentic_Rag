"""固定 Phase 1 对照，保留真实图、检索节点与候选路径的独立观察。"""
import hashlib
import json
from collections import Counter
from copy import deepcopy
from pathlib import Path
from time import perf_counter

import pytest

from knowledge.test.query.phase2_fixtures import Lab, IDS, SOURCES

DATA = Path("knowledge/evaluation/data/testset_mixed.json")
EXPECTED = Counter(resolve_model=1, item_match=2, encode=4, embedding=1, hyde=1,
                   hyde_model=1, kg_model=1, entity_match=1, kg_seed=1, kg_hop=2,
                   kg_refs=1, kg_load=1, rerank=1, answer=1)


def questions():
    assert hashlib.sha256(DATA.read_bytes()).hexdigest() == (
        "5c8a209659d015f0387dfa6d61489947eeea70e1bc2b55c135389276c975d23b")
    return [x["query"] for x in json.loads(DATA.read_bytes())]


def observe(graph, lab, question, index, *, capture=None):
    start_counts = lab.calls.copy()
    state = dict(evaluation=True, original_query=question, session_id=f"offline-{index}",
                 is_stream=False)
    start = perf_counter()
    updates = [next(iter(event.items())) for event in graph.stream(state)]
    elapsed = (perf_counter() - start) * 1000
    events = dict(updates)
    if capture is not None:
        capture.update(events)
    out = events["answer_output"]
    names = [name for name, _ in updates]
    assert names[:2] == ["item_name_confirm", "multi_search"]
    assert sorted(names[2:6]) == ["query_kg", "search_embedding", "search_embedding_hyde", "web_search_mcp"]
    assert names[6:] == ["join", "rrf", "rerank", "answer_output"]
    assert lab.calls - start_counts == EXPECTED
    assert [out[s + "_status"]["status"] for s in SOURCES] == ["ok", "ok", "ok", "skipped"]
    assert out["outcome"] == "answer"
    assert [r["chunk_id"] for r in out["visible_evidence"]] == [str(IDS[n]) for n in ("A1", "B2")]
    assert all(lab.prompts[-1].count(r["text"]) == 1 for r in out["visible_evidence"])
    assert "SYNTH-HYPOTHESIS" not in lab.prompts[-1]
    result = {key: out.get(key) for key in (
        "outcome", "answer", "item_names", "rewritten_query", "rrf_chunks", "reranked_docs",
        "kg_triples", "visible_evidence", "omitted", "error_code")}
    result.update(index=index, calls=dict(lab.calls - start_counts),
                  prompt=lab.prompts[-1], pairs=lab.pairs[-1], limits=sorted(lab.limits[-2:]))
    return result, elapsed


def compare(expected, actual):
    assert len(expected) == len(actual) == 25, "denominator"
    for index, (old, new) in enumerate(zip(expected, actual, strict=True), 1):
        assert old["index"] == new["index"] == index, "index"
        assert set(old) == set(new), "fields"
        for field, value in old.items():
            if value != new[field]:
                raise AssertionError(f"row {index} {field}")


def fingerprint(rows):
    data = json.dumps(rows, sort_keys=True, ensure_ascii=False, allow_nan=False)
    return hashlib.sha256(data.encode()).hexdigest()


def test_baseline_clients(isolated, monkeypatch):
    """SC-067 / TEST-067、SC-071 / TEST-071、SC-072 / TEST-072 真实图与受控外部边界。"""
    from knowledge.processor.query_process.main_graph import query_app
    lab = Lab(mixed=True)
    lab.install(monkeypatch)
    rows = [observe(query_app, lab, question, i)[0] for i, question in enumerate(questions(), 1)]
    compare(rows, deepcopy(rows))
    assert fingerprint(rows) == "a53b9ed9fc7134a8ff85855655c9c03c3524dfaecf2f6397384ef52bb79eb761"
    with pytest.raises(AssertionError, match="denominator"):
        compare(rows, rows[:-1])
    for key in ("visible_evidence", "calls", "rrf_chunks", "pairs"):
        changed = deepcopy(rows)
        if key == "calls":
            changed[6][key]["answer"] += 1
        else:
            changed[6][key].reverse()
        with pytest.raises(AssertionError, match="row 7 " + key):
            compare(rows, changed)


def test_baseline_clarification(isolated, monkeypatch):
    """SC-067 / TEST-067 直接追问不进入任何检索节点。"""
    from knowledge.processor.query_process.main_graph import query_app
    lab = Lab()
    lab.install(monkeypatch)
    events = list(query_app.stream(dict(original_query="A1 和 B 系列有哪些接口？", evaluation=True)))
    assert [next(iter(e)) for e in events] == ["item_name_confirm", "answer_output"]
    assert events[-1]["answer_output"]["outcome"] == "clarification"
    assert not any(lab.calls[k] for k in ("embedding", "hyde", "kg_model", "rerank", "answer"))


def comparable_output(out):
    """仅移除互不相依的时钟与运行时间，不丢弃旧业务字段。"""
    clean = deepcopy(out)
    clean.pop("retrieval_deadline", None)
    for channel in SOURCES:
        clean[channel + "_status"].pop("elapsed_ms")
    return clean


def measured_case(patch, question, index, candidate):
    import tracemalloc
    from knowledge.processor.query_process.main_graph import create_query_graph
    from knowledge.test.query.phase2_fixtures import Host
    lab = Lab(mixed=True)
    lab.install(patch)
    runs, steps = [], {}
    tracemalloc.start()
    try:
        before = perf_counter()
        if candidate:
            graph = Host(evaluation=True, on_run=runs.append).build({"evaluation": True})
        else:
            graph = create_query_graph()
        built = (perf_counter() - before) * 1000
        row, elapsed = observe(graph, lab, question, index, capture=steps)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    out = steps["answer_output"]
    state = deepcopy(out)
    if candidate:
        assert len(runs) == 1 and runs[0].accounting()["attempts"] == 3
        assert len(steps["join"]["evidence_pool"]["hits"]) == 6
        assert len(steps["rerank"]["task_rankings"]["root"]["selected"]) == 2
        for key, patch in steps.items():
            if key != "answer_output":
                state.update({k: v for k, v in patch.items() if k != "retrieval_events"})
        state["retrieval_events"] = {k: v for patch in steps.values()
                                     for k, v in patch.get("retrieval_events", {}).items()}
        assert len(state["retrieval_events"]) == 4
    else:
        assert not runs and not steps["join"]
    size = len(json.dumps(state, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode())
    assert row["calls"] == EXPECTED
    assert row["limits"][0][:4] == ("embedding", 10, 10, 10)
    assert row["limits"][1][:4] == ("hyde", 10, 10, 10)
    assert [d["item_name"] for d in out["reranked_docs"]] == ["A1", "B2"]
    for doc, terms in zip(out["rrf_chunks"], [(1, 2, 1), (2, 1, 2)], strict=True):
        expected = 1/(60 + terms[0]) + 1/(60 + terms[1]) + .7/(60 + terms[2])
        assert abs(doc["rrf_score"] - expected) <= 1e-12
        assert [doc["contributions"][s]["rank"] for s in SOURCES[:3]] == list(terms)
    metric = [round(built, 3), round(elapsed, 3), round(built + elapsed, 3), size, peak]
    return row, comparable_output(out), metric


def test_paired_replay(isolated, monkeypatch):
    """SC-043、SC-066、SC-068、SC-071、SC-072 / TEST-043、TEST-066、TEST-068、TEST-071、TEST-072。"""
    from knowledge.test.query.phase2_fixtures import McpProbe
    probe = McpProbe(monkeypatch)
    rows, complete, metrics = [[], []], [[], []], [[], []]
    for i, question in enumerate(questions(), 1):
        for mode in ((0, 1) if i % 2 else (1, 0)):
            with monkeypatch.context() as patch:
                row, fields, measurement = measured_case(patch, question, i, mode)
            rows[mode].append(row)
            complete[mode].append(dict(fields, index=i))
            metrics[mode].append(measurement)
    assert not probe.events
    assert fingerprint(rows[0]) == "a53b9ed9fc7134a8ff85855655c9c03c3524dfaecf2f6397384ef52bb79eb761"
    compare(*rows)
    compare(*complete)
    assert fingerprint(complete[0]) == fingerprint(complete[1])
    for field in ("embedding_chunks", "kg_chunks", "web_status", "answer"):
        negative = deepcopy(complete[1])
        negative[8][field] = None
        with pytest.raises(AssertionError, match="row 9 " + field):
            compare(complete[0], negative)
    # 只输出序号对应的时间、体积、峰值与整组校验摘要。
    print("METRICS_P2=" + json.dumps({"rows": metrics, "digest": fingerprint(complete[0])},
                                     separators=(",", ":")))


def test_paired_legacy_ids(isolated, monkeypatch):
    """SC-058、SC-068、SC-071 / TEST-058、TEST-068、TEST-071 旧列表按原类型，新证据一律字符串。"""
    from knowledge.processor.query_process.main_graph import query_app
    from knowledge.test.query.phase2_fixtures import Host

    lab = Lab()
    lab.install(monkeypatch)
    old = query_app.invoke({"evaluation": True, "original_query": "A1 接口"})
    new = Host(evaluation=True).invoke({"evaluation": True, "original_query": "A1 接口"})
    assert all(type(doc["chunk_id"]) is str for doc in new["evidence_pool"]["evidence"].values())
    assert all(type(doc["chunk_id"]) is str for doc in new["visible_evidence"])
    differences = set()
    for name in ("embedding_chunks", "hyde_embedding_chunks", "kg_chunks"):
        for a, b in zip(old[name], new[name], strict=True):
            lhs = a.get("entity", a)["chunk_id"]
            rhs = b.get("entity", b)["chunk_id"]
            assert str(lhs) == str(rhs) == str(IDS["A1"])
            if type(lhs) is not type(rhs):
                differences.add((name, type(lhs).__name__, type(rhs).__name__))
    assert not differences


@pytest.mark.parametrize("stream", [False, True])
def test_paired_authorization_io(isolated, monkeypatch, stream):
    """SC-049、SC-069、SC-071、SC-072 / TEST-049、TEST-069、TEST-071、TEST-072 分开统计授权读。"""
    from knowledge.test.query.phase2_fixtures import install_stores, Host
    from knowledge.test.query.test_query_delivery import browser, submit, events
    samples = []
    for mode in ("default", "candidate", "restored"):
        lab = Lab()
        with monkeypatch.context() as patch:
            lab.install(patch)
            install_stores(patch, lab)
            if mode == "candidate":
                Host().bind(patch)
            with browser() as client:
                row = submit(client, query="A1 和 B2 有哪些接口？", stream=stream).json()
                if stream:
                    response = client.get("/stream/" + row["task_id"])
                    row = events(response)[-1][1]
                assert row["outcome"] == "answer"
                assert lab.calls["write_assistant"] == lab.calls["write_user"] == 1
                assert lab.calls["forbidden_storage"] == 0
                samples.append((lab.calls.pop("auth_reads"), lab.calls.copy(), row["answer"]))
    assert samples[0][1:] == samples[1][1:] == samples[2][1:]
    assert samples[0][0] == samples[2][0] < samples[1][0]
    print("AUTH_P2", stream, [row[0] for row in samples], samples[0][1]["history_reads"])
