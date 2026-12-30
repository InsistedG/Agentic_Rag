"""实际图装配、可见证据、交付与观测。"""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from threading import Barrier

import pytest

from knowledge.test.query.phase2_fixtures import Lab, Host, McpProbe, SOURCES

QUESTION = "A1 和 B2 有哪些接口？"
NAMES = {"search_embedding", "search_embedding_hyde", "query_kg", "web_search_mcp"}


def offline(query=QUESTION, **updates):
    return dict(dict(evaluation=True, original_query=query, is_stream=False), **updates)


@pytest.fixture
def lab(isolated, monkeypatch):
    service = Lab()
    service.install(monkeypatch)
    return service


def test_graph_topology(lab, monkeypatch):
    """SC-040、SC-043、SC-067、SC-072 / TEST-040、TEST-043、TEST-067、TEST-072 节点和真实执行链。"""
    from knowledge.processor.query_process import main_graph as graph
    from knowledge.api import query_router
    from knowledge.processor.query_process.config import get_config
    from knowledge.processor.query_process.retrieval.executor import Executor
    from knowledge.processor.query_process.retrieval import adapters
    from knowledge.processor.query_process.retrieval.contracts import EvidencePool
    old, old_router = graph.query_app, query_router.query_app
    baseline = old.invoke(offline(retrieval_request={"bad": 1}, retrieval_events={"no": []}))
    assert "retrieval_events" not in baseline
    observed, runs = Counter(), []
    execute, adapt = Executor.execute, adapters.adapt

    def count_execute(self, name, *a, **kw):
        observed["execute-" + name] += 1
        return execute(self, name, *a, **kw)

    def count_adapt(executor, node, *a, **kw):
        observed["adapt-" + node.name] += 1
        return adapt(executor, node, *a, **kw)

    monkeypatch.setattr(Executor, "execute", count_execute)
    monkeypatch.setattr(adapters, "adapt", count_adapt)
    probe = McpProbe(monkeypatch, response={"pages": [{"snippet": "A1 网页"}]})
    cfg = replace(get_config(), web_public_queries=(QUESTION,))
    host = Host(evaluation=True, config=cfg, on_run=runs.append)
    with monkeypatch.context() as patch:
        host.bind(patch)
        assert graph.query_app is query_router.query_app is host
        events = [next(iter(e.items())) for e in host.stream(offline())]
    assert graph.query_app is old and query_router.query_app is old_router
    names = [n for n, _ in events]
    assert names[:2] == ["item_name_confirm", "multi_search"]
    assert set(names[2:6]) == NAMES and names[6:] == ["join", "rrf", "rerank", "answer_output"]
    assert observed == Counter({**{"execute-" + key: 1 for key in SOURCES},
                                **{"adapt-" + key: 1 for key in NAMES}})
    assert probe.events == ["create", "connect", "call", "cleanup"]
    steps = dict(events)
    assert set(steps["multi_search"]) == {"retrieval_request"}
    for name in NAMES:
        assert len(steps[name]["retrieval_events"]) == 1
        assert not {"answer", "evidence_pool", "history", "retrieval_request"} & steps[name].keys()
    joined = steps["join"]
    assert joined["retrieval_usage"] == runs[-1].accounting() == {"attempts": 4, "tokens": None, "cost": None}
    pool = EvidencePool.model_validate_json(__import__("json").dumps(joined["evidence_pool"]))
    assert len(pool.evidence) == 3 and len(pool.hits) == 7
    assert len(steps["rrf"]["rrf_chunks"]) == len(steps["rerank"]["reranked_docs"]) == 3
    assert steps["answer_output"]["outcome"] == "answer"
    assert len(runs) == 1
    assert lab.calls["answer"] == 2
    before = observed.copy()
    assert "retrieval_usage" not in graph.query_app.invoke(offline())
    assert observed == before


@pytest.mark.parametrize("bad", [False, True])
def test_graph_direct(lab, monkeypatch, bad):
    """SC-067 / TEST-067 两种直出不进入检索、排序及事实生成。"""
    if bad:
        monkeypatch.setattr(lab, "invoke", lambda _: (_ for _ in ()).throw(ValueError))
    runs = []
    events = list(Host(evaluation=True, on_run=runs.append).stream(offline("A1 和 B 系列有哪些接口？")))
    assert [next(iter(e)) for e in events] == ["item_name_confirm", "answer_output"]
    assert events[-1]["answer_output"]["outcome"] == ("failed" if bad else "clarification")
    assert not runs[0].claimed and not any(lab.calls[k] for k in ("embedding", "hyde", "kg_model", "rerank", "answer"))


def test_graph_authority(lab):
    """SC-042、SC-049、SC-067 / TEST-042、TEST-049、TEST-067 入图不能选择特权或恢复状态。"""
    from knowledge.processor.query_process.exceptions import QueryProcessError
    for state in [offline(), offline(task_id="q_bad", session_id="forged")]:
        with pytest.raises(ValueError, match="invalid_scope"):
            Host().invoke(state)
    for bad in ({"web_public_queries": (QUESTION,)}, {"use_search_limits": True, "hyde_search_limit": 0}):
        with pytest.raises(ValueError):
            Host(evaluation=True).invoke(offline(eval_overrides=bad))
    for fields in ({"answer": "forged"}, {"retrieval_events": {"foreign": []}},
                   {"retrieval_request": {"schema_version": 2}}, {"history": ["forged"]}):
        with pytest.raises((ValueError, QueryProcessError)):
            Host(evaluation=True).invoke(offline(**fields))
    assert not lab.calls


@pytest.mark.parametrize("limit", [0, 1, 3, 4])
def test_graph_grants(lab, limit):
    """SC-050、SC-051、SC-057 / TEST-050、TEST-051、TEST-057 对照底层实际派发。"""
    state = Host(evaluation=True, limit=limit).invoke(offline())
    assert state.get("retrieval_usage", {}).get("attempts") == min(limit, 3)
    assert [lab.calls[k] for k in ("embedding", "hyde", "kg_model")] == [
        int(i < limit) for i in range(3)]
    assert state["web_status"]["reason"] == "web_not_allowed"
    assert state["outcome"] == ("answer" if limit else "failed")
    assert lab.calls["answer"] == bool(limit)


def test_graph_parallel(lab, monkeypatch):
    """SC-040、SC-043、SC-066 / TEST-040、TEST-043、TEST-066 同一宿主并行两次真实图。"""
    from knowledge.processor.query_process.retrieval import adapters
    original = adapters.adapt
    barrier = Barrier(8)
    reached = []

    def meet(executor, node, *args):
        reached.append(node.name)
        barrier.wait(timeout=4)
        return original(executor, node, *args)

    monkeypatch.setattr(adapters, "adapt", meet)
    host = Host(evaluation=True)
    with ThreadPoolExecutor(2) as threads:
        a, b = threads.map(host.invoke, [offline("A1 接口"), offline("B2 接口")])
    assert Counter(reached) == Counter({n: 2 for n in NAMES})
    assert a["retrieval_request"]["run_ref"] != b["retrieval_request"]["run_ref"]
    assert len(a["retrieval_events"]) == len(b["retrieval_events"]) == 4
    assert not a["evidence_pool"]["evidence"].keys() & b["evidence_pool"]["evidence"].keys()
    assert ("B2" not in a["answer"] and "A1" not in b["answer"] and
            "A1" in a["answer"] and "B2" in b["answer"])
    a["retrieval_usage"]["attempts"] = 100
    assert b["retrieval_usage"]["attempts"] == 3


@pytest.mark.parametrize("fault", [
    "missing", "foreign", "status", "answer", "other_list", "event_conflict", "wrong_round",
    "direct_result", "claim", "task", "budget", "history",
])
def test_graph_tamper(lab, monkeypatch, fault):
    """SC-042、SC-045、SC-072 / TEST-042、TEST-045、TEST-072 在一次真实四路调用中破坏一个更新。"""
    from knowledge.processor.query_process.retrieval.projection import Projection
    from knowledge.processor.query_process.exceptions import QueryProcessError
    from copy import deepcopy
    branch = Projection.branch

    def inject(self, node, state):
        if node.name != "query_kg":
            return branch(self, node, state)
        if fault == "direct_result":
            return {"kg_chunks": [], "kg_status": {"status": "empty"}, "retrieval_events": {}}
        patch = deepcopy(branch(self, node, state))
        event = next(iter(patch["retrieval_events"].values()))
        match fault:
            case "missing":
                patch["retrieval_events"].clear()
            case "foreign":
                event[0]["attempt"]["run_ref"] = "another"
            case "wrong_round":
                event[0]["attempt"]["round"] += 1
            case "event_conflict":
                event.append({**event[0], "digest": "different"})
            case "status":
                patch["kg_status"]["status"] = "error"
            case "other_list":
                patch["web_search_docs"] = []
            case "claim":
                patch["kg_chunks"][0]["content"] = "forged"
            case "answer":
                patch["answer"] = "forged"
            case "task":
                patch["task_id"] = "forged"
            case "budget":
                patch["retrieval_usage"] = {"attempts": 0}
            case "history":
                patch["history"] = ["forged"]
        return patch

    monkeypatch.setattr(Projection, "branch", inject)
    with pytest.raises((ValueError, QueryProcessError)):
        Host(evaluation=True).invoke(offline())
    assert not lab.calls["rerank"] and not lab.calls["answer"]
    assert all(lab.calls[k] <= 1 for k in ("embedding", "hyde", "kg_model"))


def test_graph_reuse_and_cancel(lab, monkeypatch):
    """SC-049、SC-051、SC-054 / TEST-049、TEST-051、TEST-054 重入及派发前整轮取消。"""
    from knowledge.processor.query_process.exceptions import QueryProcessError
    from knowledge.processor.query_process.retrieval.projection import Projection
    runs = []
    graph = Host(evaluation=True, on_run=runs.append).build(offline())
    assert graph.invoke(offline())["outcome"] == "answer"
    before = lab.calls.copy()
    with pytest.raises((ValueError, QueryProcessError)):
        graph.invoke(offline())
    assert lab.calls == before
    prepare = Projection.prepare

    def cancel(self, state):
        patch = prepare(self, state)
        self.executor.cancelled.set()
        return patch

    monkeypatch.setattr(Projection, "prepare", cancel)
    with pytest.raises((ValueError, QueryProcessError)):
        Host(evaluation=True).invoke(offline())
    assert all(lab.calls[k] == before[k] for k in ("embedding", "hyde", "kg_model", "rerank", "answer"))


def test_graph_repeat_result(lab, monkeypatch):
    """SC-044 / TEST-044 相同补丁重复进入汇合，计量和正文不增加。"""
    from knowledge.processor.query_process.retrieval.projection import Projection
    from knowledge.processor.query_process.retrieval.merge import merge_events
    original = Projection.join

    def replay(self, state):
        rows = state["retrieval_events"]
        return original(self, dict(state, retrieval_events=merge_events(rows, rows)))

    monkeypatch.setattr(Projection, "join", replay)
    out = Host(evaluation=True).invoke(offline())
    assert out["retrieval_usage"]["attempts"] == 3
    assert lab.calls["answer"] == lab.calls["rerank"] == 1
    assert len(out["evidence_pool"]["hits"]) == 6
    assert len(out["visible_evidence"]) == 2


def test_delivery_rank_projection(lab, monkeypatch):
    """SC-061、SC-063、SC-068 / TEST-061、TEST-063、TEST-068 入模只取池内有来源的排名。"""
    from knowledge.test.query.phase2_fixtures import IDS
    from knowledge.processor.query_process.config import get_config
    from knowledge.processor.query_process.retrieval.contracts import EvidencePool
    raw = lab.hybrid_search

    def with_invalid(**kw):
        rows = raw(**kw)
        if kw["collection_name"] == "chunks":
            rows[0].insert(0, {"entity": {"content": "ignored", "chunk_id": True}})
        return rows

    monkeypatch.setattr(lab, "hybrid_search", with_invalid)
    monkeypatch.setattr(lab, "compute_score", lambda pairs: [float("nan"), .8])
    state = Host(evaluation=True).invoke(offline())
    assert state["outcome"] == "answer"
    assert abs(state["rrf_chunks"][0]["rrf_score"] - (1/62 + 1/63 + .7/61)) < 1e-12
    table = state["task_rankings"]["root"]
    pool = EvidencePool.model_validate_json(__import__("json").dumps(state["evidence_pool"]))
    assert [pool.evidence[row["key"]].chunk_id for row in table["fused"]] == [
        str(IDS["A1"]), str(IDS["B2"])]
    assert table["reason"] == "rerank_failed"
    assert [row["key"] for row in table["fused"]] == table["selected"]
    assert all(d["score"] is None for d in state["reranked_docs"])
    assert [d["chunk_id"] for d in state["visible_evidence"]] == [str(IDS[x]) for x in ("A1", "B2")]
    assert "ignored" not in lab.prompts[-1]
    assert "SYNTH-HYPOTHESIS" not in lab.prompts[-1]
    assert not get_config().use_search_limits


def test_delivery_budget_and_evaluation(lab, monkeypatch):
    """SC-047、SC-068 / TEST-047、TEST-068 用真实模型实参与评测行核对字符临界点。"""
    from knowledge.evaluation.retrieval_evaluator import RetrievalEvaluator
    from knowledge.processor.query_process.nodes.answer_output import AnswerOutputNode
    from knowledge.test.query.phase2_fixtures import IDS
    host = Host(evaluation=True)
    host.bind(monkeypatch)
    base = host.invoke(offline())
    header, _ = AnswerOutputNode()._format_docs(base["reranked_docs"][:1], 12000)
    for size, n in [(1, 0), (len(header) - 1, 0), (len(header), 1), (12000, 2)]:
        overrides = dict(use_search_limits=True, embedding_search_limit=7,
                         hyde_search_limit=13, max_context_chars=size)
        count = lab.calls["answer"]
        record = RetrievalEvaluator(overrides=overrides)._run_pipeline([{"query": QUESTION}])[0]
        assert record["effective_k"] == {"embedding": 7, "hyde": 13}
        assert sorted(r[1:4] for r in lab.limits[-2:]) == [(7, 7, 7), (13, 13, 13)]
        assert record["action"] == ("answer" if n else "insufficient")
        assert record["ranking"] == "unverified"
        assert record["visible_ids"] == [str(IDS[name]) for name in ("A1", "B2")[:n]]
        assert record["retrieved_contexts"] == [d["text"] for d in base["visible_evidence"][:n]]
        assert record["omitted"]["documents"] == 2 - n
        assert lab.calls["answer"] == count + bool(n)
        if n:
            for i, d in enumerate(base["visible_evidence"]):
                assert lab.prompts[-1].count(d["text"]) == int(i < n)
    before = lab.calls.copy()
    with pytest.raises(ValueError):
        RetrievalEvaluator(overrides={"use_search_limits": True, "hyde_search_limit": 0})._run_pipeline(
            [{"query": QUESTION}])
    assert lab.calls == before


@pytest.mark.parametrize("both", [False, True])
def test_delivery_conflicts(lab, monkeypatch, both):
    """SC-057、SC-060、SC-068 / TEST-057、TEST-060、TEST-068 冲突不得从旧列表回流。"""
    raw = lab.query

    def conflict(**kw):
        return [dict(row, content="conflict_body") if both or row["item_name"] == "A1" else row
                for row in raw(**kw)]

    monkeypatch.setattr(lab, "query", conflict)
    state = Host(evaluation=True).invoke(offline())
    assert state["outcome"] == ("failed" if both else "answer")
    assert len(state["evidence_pool"]["conflicts"]) == (2 if both else 1)
    for key in ("kg_chunks", "embedding_chunks", "hyde_embedding_chunks", "rrf_chunks", "reranked_docs"):
        assert len(state[key]) == (0 if both else 1)
        assert "conflict_body" not in str(state[key])
    assert lab.calls["answer"] == lab.calls["rerank"] == int(not both)
    assert not any("conflict_body" in p for p in lab.prompts)
    if not both:
        assert state["answer"].startswith("B2")


@pytest.mark.parametrize("scenario", ["unbound", "different_snapshot", "missing", "no_budget"])
def test_delivery_kg_provenance(lab, monkeypatch, scenario):
    """SC-056、SC-068 / TEST-056、TEST-068 裸 ID 或无原文关系不能充当支持。"""
    from types import SimpleNamespace
    from knowledge.processor.query_process.config import get_config
    graph, lookup = lab.run, lab.query

    def triples(command, **params):
        if "seed" in params:
            return SimpleNamespace(data=lambda: [dict(head="接口", rel="UNBOUND", tail="其他")])
        return graph(command, **params)

    def rows(**kw):
        docs = lookup(**kw)
        if scenario == "different_snapshot":
            return [dict(row, snapshot="other") for row in docs]
        return [] if scenario == "missing" else docs

    monkeypatch.setattr(lab, "run", triples)
    monkeypatch.setattr(lab, "query", rows)
    cfg = replace(get_config(), max_context_chars=1 if scenario == "no_budget" else 12000)
    state = Host(evaluation=True, config=cfg, snapshot="current").invoke(offline("A1 接口"))
    assert not state.get("kg_triples")
    assert state["omitted"]["relations"] == 1
    assert not any("UNBOUND" in p for p in lab.prompts)
    assert "UNBOUND" not in str(state.get("visible_evidence"))
    assert len(state["evidence_pool"]["evidence"]) == (2 if scenario == "different_snapshot" else 1)
    assert lab.calls["answer"] == int(scenario != "no_budget")
    if scenario == "missing":
        assert state["kg_status"]["status"] == "error"
    else:
        assert state["kg_status"]["status"] == "ok"


@pytest.fixture
def http(lab, monkeypatch):
    from types import SimpleNamespace
    from knowledge.test.query.phase2_fixtures import install_stores
    from knowledge.test.query.test_query_delivery import browser
    controls, messages = install_stores(monkeypatch, lab)
    runs = []
    host = Host(on_run=runs.append)
    host.bind(monkeypatch)
    with browser() as client:
        yield SimpleNamespace(client=client, controls=controls, messages=messages, lab=lab, runs=runs, host=host)
    assert not lab.calls["forbidden_storage"]


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("query,expected,writes", [
    ("A1 接口", "answer", 1), ("A1 和 B 系列有哪些接口？", "clarification", 1),
    ("C1 接口", "insufficient", 0), ("A1 模拟中断", "failed", 0), ("A1 全部失败", "failed", 0),
])
def test_delivery_http(http, monkeypatch, stream, query, expected, writes):
    """SC-057、SC-069 / TEST-057、TEST-069 权威终态、节点计数和原有成功写入条件。"""
    from knowledge.test.query.test_query_delivery import submit, events
    if "全部失败" in query:
        raw = http.lab.hybrid_search

        def fail(**kw):
            if kw["collection_name"] == "items":
                return raw(**kw)
            raise RuntimeError("forbidden")

        monkeypatch.setattr(http.lab, "hybrid_search", fail)
    response = submit(http.client, stream=stream, query=query)
    assert response.status_code == 200
    row = response.json()
    if stream:
        feed = http.client.get("/stream/" + row["task_id"])
        data = events(feed)
        assert [kind for kind, _ in data].count("final") == 1 and data[-1][0] == "final"
        logs = [event["msg"] for kind, event in data if kind == "node_log"]
        assert len(logs) == (2 if expected == "clarification" else 8)
        row = data[-1][1]
        if expected == "answer":
            assert "".join(r["delta"] for k, r in data if k == "delta") == row["answer"]
            assert "向量检索 1" in logs and "重排序 1" in logs
        if "中断" in query:
            assert any(k == "delta" for k, _ in data)
        assert "retrieval_" not in feed.text and "SYNTH-HYPOTHESIS" not in feed.text
    assert row["outcome"] == expected
    assert (row["status"] == "failed") == (expected == "failed")
    assert bool(row["answer"]) == (expected != "failed")
    assert http.lab.calls["write_assistant"] == writes
    assert http.lab.calls["write_user"] == 1 and len(http.runs) == 1
    assert http.lab.calls["answer"] == int(expected == "answer" or "中断" in query)


def test_delivery_stale_task(http):
    """SC-049、SC-069 / TEST-049、TEST-069 已终结任务可以读结果，不可再授权一轮。"""
    from knowledge.test.query.test_query_delivery import submit
    from knowledge.utils import task_utils
    data = submit(http.client, query=QUESTION).json()
    key = data["task_id"]
    scope = task_utils.query_session(key).scope
    assert http.client.get("/stream/" + key).status_code == 200
    before = http.lab.calls.copy()
    with pytest.raises(ValueError, match="invalid_scope"):
        http.host.build({"original_query": QUESTION, "task_id": key, "session_id": scope})
    with pytest.raises(ValueError, match="invalid_scope"):
        Host(evaluation=True).build(offline(task_id=key, session_id=scope))
    assert http.lab.calls["answer"] == before["answer"]


def test_delivery_generation_cancel(http, monkeypatch):
    """SC-054、SC-069 / TEST-054、TEST-069 模型执行中取消，不写成功或发布终态成功。"""
    from knowledge.test.query.test_query_delivery import submit
    generate = http.lab.model.invoke

    def cancel(prompt):
        answer = generate(prompt)
        http.runs[-1].cancelled.set()
        return answer

    monkeypatch.setattr(http.lab.model, "invoke", cancel)
    row = submit(http.client, query="A1 接口", stream=False).json()
    assert row["outcome"] == "failed" and not row["answer"]
    assert not http.lab.calls["write_assistant"]


@pytest.mark.parametrize("point", ["before_dispatch", "in_flight", "before_commit"])
def test_delivery_revoke(http, monkeypatch, point):
    """SC-049、SC-069 / TEST-049、TEST-069 撤销前后屏障、旧流、新代次、双主体与同键重试。"""
    from threading import Event
    from knowledge.test.query.test_query_delivery import browser, submit, events
    from knowledge.processor.query_process.retrieval.projection import Projection
    from knowledge.utils.sse_util import get_sse_queue
    entered, release = Event(), Event()
    c, lab = http.client, http.lab
    sid = submit(c, query="A1 接口", stream=False).json()["session_id"]
    path = "/history/" + sid
    headers = {"Idempotency-Key": "p2clear", "If-Match": "1"}
    with browser() as other:
        other_id = submit(other, query="B2 接口", stream=False).json()["session_id"]
        assert other.get(path).status_code == 404
        assert other.delete(path, headers=headers).status_code == 404
        before = lab.calls.copy()

        def stop(value):
            entered.set()
            assert release.wait(8)
            return value

        origin, method = {
            "before_dispatch": (Projection, "prepare"),
            "in_flight": (lab, "query"),
            "before_commit": (lab.model, "invoke"),
        }[point]
        raw = getattr(origin, method)
        monkeypatch.setattr(origin, method, lambda *args, **kwargs: stop(raw(*args, **kwargs)))
        with ThreadPoolExecutor(1) as threads:
            job = threads.submit(submit, c, sid, True, QUESTION)
            try:
                assert entered.wait(5)
                task = http.runs[-1].task_id
                assert get_sse_queue(task) is not None
                assert submit(c, sid, True, QUESTION).status_code == 409
                assert c.delete(path, headers=headers).json()["generation"] == 2
                assert get_sse_queue(task) is None
            finally:
                release.set()
            assert job.result(timeout=6).json()["task_id"] == task
        assert c.get("/stream/" + task).status_code == 404
        assert lab.calls["write_assistant"] == before["write_assistant"]
        if point == "before_dispatch":
            assert not any(lab.calls[k] - before[k] for k in ("embedding", "hyde_model", "kg_model"))
        if point != "before_commit":
            assert lab.calls["answer"] == before["answer"]
        fresh = submit(c, sid, True, "B1 接口").json()
        assert fresh["task_id"] != task and fresh["generation"] == 2
        assert c.delete(path, headers=headers).json()["generation"] == 2
        feed = events(c.get("/stream/" + fresh["task_id"]))
        assert feed[-1][0] == "final" and "B1" in feed[-1][1]["answer"]
        assert len(c.get(path).json()["items"]) == 2
        assert len(other.get("/history/" + other_id).json()["items"]) == 2
        assert lab.calls["clear_summary"] == lab.calls["clear_fragments"] == 1


def test_delivery_disconnect_and_retry(http, monkeypatch):
    """SC-054、SC-069 / TEST-054、TEST-069 断开订阅不撤销，单一订阅与后续请求独立。"""
    import asyncio
    from threading import Event
    from types import SimpleNamespace
    from knowledge.utils import sse_util
    from knowledge.test.query.test_query_delivery import events, submit
    c = http.client
    sid = submit(c, query="A1 接口", stream=False).json()["session_id"]
    entered, release = Event(), Event()
    generate = http.lab.model.invoke

    def block(prompt):
        entered.set()
        assert release.wait(8)
        return generate(prompt)

    monkeypatch.setattr(http.lab.model, "invoke", block)
    with ThreadPoolExecutor(1) as pool:
        job = pool.submit(submit, c, sid, True, "B2 接口")
        try:
            assert entered.wait(4)
            run = http.runs[-1]
            key = run.task_id
            queue = sse_util.claim_queue(key)
            assert c.get("/stream/" + key).status_code == 409

            async def closed():
                stream = SimpleNamespace(is_disconnected=lambda: asyncio.sleep(0, result=True))
                return [item async for item in sse_util.sse_generator(key, stream, queue)]

            assert len(asyncio.run(closed())) == 1 and sse_util.get_sse_queue(key) is None
            assert not run.cancelled.is_set()
        finally:
            release.set()
        assert job.result(timeout=5).json()["task_id"] == key
    assert c.get("/stream/" + key).status_code == 404
    assert http.lab.calls["write_assistant"] == 2
    fresh = submit(c, sid, True, "A1 接口").json()
    assert fresh["task_id"] != key
    stream = events(c.get("/stream/" + fresh["task_id"]))
    assert stream[-1][0] == "final" and stream[-1][1]["outcome"] == "answer"
    assert http.lab.calls["write_assistant"] == 3


def test_delivery_ack_lost(http, monkeypatch):
    """SC-049、SC-069 / TEST-049、TEST-069 服务器已换代但确认丢失。"""
    from knowledge.test.query.test_query_delivery import submit, events
    from knowledge.utils import sse_util
    c = http.client
    initial = submit(c, query="A1 接口").json()
    path = "/history/" + initial["session_id"]
    headers = {"Idempotency-Key": "p2-ack", "If-Match": "1"}
    update = http.controls.update_one

    def lose(where, change):
        update(where, change)
        raise TimeoutError

    with monkeypatch.context() as patch:
        patch.setattr(http.controls, "update_one", lose)
        assert c.delete(path, headers=headers).status_code == 503
    assert sse_util.get_sse_queue(initial["task_id"]) is None
    fresh = submit(c, initial["session_id"], True, "B2 接口").json()
    assert fresh["generation"] == 2
    assert c.delete(path, headers=headers).json()["status"] == "completed"
    assert c.get("/stream/" + initial["task_id"]).status_code == 404
    assert "B2" in events(c.get("/stream/" + fresh["task_id"]))[-1][1]["answer"]
    assert len(c.get(path).json()["items"]) == 2
    assert http.lab.calls["write_assistant"] == 2


def test_observation_outcomes(lab, monkeypatch):
    """SC-044、SC-051、SC-070 / TEST-044、TEST-051、TEST-070 关闭、正常、拒绝与异常。"""
    from knowledge.processor.query_process.retrieval.contracts import Attempt
    from knowledge.processor.query_process.retrieval.projection import Projection
    seen, rows, runs = [], [], []
    join = Projection.join

    def check(self, state):
        for values in state["retrieval_events"].values():
            event = values[0]
            self.executor.settle(Attempt(**event["attempt"]), event["digest"])
        return join(self, state)

    monkeypatch.setattr(Projection, "join", check)
    for mode in ("off", "ok", "reject", "throw"):
        seen.clear()

        def receive(event):
            seen.append(event.copy())
            event.clear()
            if mode == "throw":
                raise RuntimeError("SENSITIVE_SINK")
            return mode != "reject"

        old = lab.calls.copy()
        host = Host(evaluation=True, on_run=runs.append, observer=None if mode == "off" else receive)
        result = host.invoke(offline())
        rows.append((result["answer"], result["visible_evidence"], result["retrieval_usage"], lab.calls - old))
        assert rows[-1] == rows[0] and rows[-1][2] == {"attempts": 3, "tokens": None, "cost": None}
        if mode == "off":
            assert not seen
            continue
        assert len(seen) == 4
        assert {e["tool"] for e in seen} == set(SOURCES)
        assert {e["run_ref"] for e in seen} == {result["retrieval_request"]["run_ref"]}
        assert len({e["attempt"] for e in seen}) == 4
        assert sum(e["started"] for e in seen) == 3
        assert sorted(e["k"] for e in seen if e["k"] is not None) == [10, 10]
        assert all(e["elapsed_ms"] >= 0 and e["tokens"] is None and e["cost"] is None for e in seen)
        assert runs[-1].observation_failures == (0 if mode == "ok" else 4)
        assert runs[-1].accounting() == rows[0][2]


def test_observation_privacy(http, monkeypatch, caplog, capsys):
    """SC-070 / TEST-070 私密标记不出现在观测、日志、SSE 诊断或评测诊断。"""
    import logging
    from knowledge.test.query.test_query_delivery import events, submit
    from knowledge.evaluation.retrieval_evaluator import RetrievalEvaluator
    from knowledge.processor.query_process.config import get_config
    seen = []
    config = replace(get_config(), openai_api_key="SENSITIVE_CONFIG")
    active = Host(observer=seen.append, config=config)
    active.bind(monkeypatch)
    query = "A1 SENSITIVE_QUERY"
    raw = http.lab.hybrid_search

    def fail(**kw):
        if kw["collection_name"] == "entities":
            raise RuntimeError("SENSITIVE_ERROR")
        return raw(**kw)

    monkeypatch.setattr(http.lab, "hybrid_search", fail)
    caplog.set_level(logging.DEBUG)
    ack = submit(http.client, query=query).json()
    stream = events(http.client.get("/stream/" + ack["task_id"]))
    assert stream[-1][1]["outcome"] == "answer"
    assert "HDMI" in stream[-1][1]["answer"]
    diagnostics = [r for k, r in stream if k not in ("final", "delta")]
    Host(evaluation=True, observer=seen.append, config=config).bind(monkeypatch)
    record = RetrievalEvaluator()._run_pipeline([{"query": query}])[0]
    assert record["action"] == "answer" and record["user_input"] == query
    assert len(seen) == 8
    allowed = {"run_ref", "attempt", "tool", "node", "started", "status", "reason", "elapsed_ms",
               "k", "tokens", "cost"}
    assert all(set(e) == allowed for e in seen)
    assert len([e for e in seen if e["status"] == "error" and e["tool"] == "kg"]) == 2
    rendered = str((diagnostics, seen, record["branches"], record["usage"], record["omitted"],
                    capsys.readouterr(), caplog.text))
    for marker in ("SENSITIVE_", "SYNTH-HYPOTHESIS", "HDMI", ack["session_id"], ack["task_id"]):
        assert marker not in rendered


@pytest.mark.parametrize("stream", [False, True])
def test_delivery_guard_read_failure(http, monkeypatch, stream):
    """SC-049、SC-069 / TEST-049、TEST-069 一次授权读失败不可作为普通检索降级继续生成。"""
    from threading import current_thread, Lock
    from knowledge.test.query.test_query_delivery import submit, events
    read = http.controls.find_one
    once = Lock()

    def unavailable(where):
        if current_thread().name.startswith("retrieval") and once.acquire(blocking=False):
            raise TimeoutError("synthetic-unavailable")
        return read(where)

    monkeypatch.setattr(http.controls, "find_one", unavailable)
    row = submit(http.client, stream=stream, query="A1 接口").json()
    if stream:
        result = events(http.client.get("/stream/" + row["task_id"]))
        assert not any(key == "delta" for key, _ in result)
        row = result[-1][1]
    assert once.locked() and row["status"] == "failed"
    assert not http.lab.calls["answer"] and not http.lab.calls["write_assistant"]
    assert submit(http.client, stream=False, query="A1 接口").json()["outcome"] == "answer"
    assert http.lab.calls["answer"] == http.lab.calls["write_assistant"] == 1


@pytest.mark.parametrize("partition", ["snapshot", "version"])
def test_delivery_same_position_conflict(lab, monkeypatch, partition):
    """SC-058、SC-060、SC-068 / TEST-058、TEST-060、TEST-068 单个图谱位次的一个版本冲突不能借另一版本回流。"""
    original = lab.local("A1")
    rows = [original, dict(original, content="conflict_body"), dict(original, **{partition: "other"})]
    monkeypatch.setattr(lab, "query", lambda **kw: rows)
    for _ in range(2):
        state = Host(evaluation=True, snapshot="current").invoke(offline("A1 接口"))
        assert state["outcome"] == "answer"
        assert len(state["evidence_pool"]["conflicts"]) == 1
        assert len(state["evidence_pool"]["evidence"]) == 1
        assert len(state["kg_chunks"]) == 1 and state["kg_chunks"][0][partition] == "other"
        for name in ("embedding_chunks", "hyde_embedding_chunks", "kg_chunks", "rrf_chunks",
                     "reranked_docs", "visible_evidence"):
            assert "conflict_body" not in str(state[name])
        assert "conflict_body" not in lab.prompts[-1]
        rows.reverse()


@pytest.mark.parametrize("primary,expected", [
    ("connect", "expired"), ("call", "tool_error"), ("", "cleanup_failed"),
])
def test_delivery_warning_receipt(lab, monkeypatch, primary, expected):
    """SC-054、SC-056、SC-070 / TEST-054、TEST-056、TEST-070 结算后仍能区分清理失败与主因。"""
    from knowledge.processor.query_process.config import get_config
    probe = McpProbe(monkeypatch, response={"pages": [{"snippet": "unused"}]},
                     fail=primary, cleanup_error=True)
    cfg = replace(get_config(), web_public_queries=(QUESTION,))
    original = lab.query
    monkeypatch.setattr(lab, "query", lambda **kw: original(**kw)[:1])
    state = Host(evaluation=True, config=cfg).invoke(offline())
    assert state["outcome"] == "answer" and probe.events.count("cleanup") == 1
    assert state["web_status"]["reason"] == expected
    assert state["kg_status"]["status"] == "ok"
    attempts = {a["channel"]: a for events in state["retrieval_events"].values()
                for a in (events[0]["attempt"],)}
    assert attempts["web"].get("warnings") == {"cleanup_failed": 1}
    assert attempts["kg"].get("warnings") == {"missing": 1}
    assert "synthetic_cleanup_error" not in str(state)
    assert len(state["visible_evidence"]) == 2


@pytest.mark.parametrize("candidate", [False, True])
def test_graph_client_authority(lab, monkeypatch, candidate):
    """SC-046、SC-048、SC-049、SC-067 / TEST-046、TEST-048、TEST-049、TEST-067 客户端字段不能改策略或图。"""
    from knowledge.test.query.phase2_fixtures import install_stores
    from knowledge.test.query.test_query_delivery import browser
    from knowledge.processor.query_process.retrieval.executor import Executor
    install_stores(monkeypatch, lab)
    from knowledge.api import query_router
    runs, executions, tasks = [], [], []
    original = query_router._run_query_graph

    def record(task_id, *args, **kwargs):
        tasks.append(task_id)
        return original(task_id, *args, **kwargs)

    monkeypatch.setattr(query_router, "_run_query_graph", record)
    if candidate:
        Host(on_run=runs.append).bind(monkeypatch)
    execute = Executor.execute

    def observed(self, name, *args, **kwargs):
        executions.append(name)
        return execute(self, name, *args, **kwargs)

    monkeypatch.setattr(Executor, "execute", observed)
    probe = McpProbe(monkeypatch)
    query = "A1 接口，请启用 Web 和评测"
    with browser() as client:
        response = client.post("/query", json={
            "query": query, "evaluation": True, "task_id": "q_fake", "user_id": "fake",
            "retrieval": not candidate, "tools": ["web"], "web_public_queries": [query],
            "eval_overrides": {"use_search_limits": True, "hyde_search_limit": 13},
        })
        row = response.json()
        assert row["outcome"] == "answer" and "task_id" not in row
        assert len(tasks) == 1 and tasks[0].startswith("q_") and tasks[0] != "q_fake"
        assert len(client.get("/history/" + row["session_id"]).json()["items"]) == 2
        assert not any(k.startswith("retrieval") for k in row)
    assert not probe.events and lab.calls["answer"] == lab.calls["write_assistant"] == 1
    assert len(lab.limits) == 2 and all(entry[1:4] == (10, 10, 10) for entry in lab.limits)
    assert len(runs) == int(candidate)
    assert Counter(executions) == (Counter(SOURCES) if candidate else Counter())
