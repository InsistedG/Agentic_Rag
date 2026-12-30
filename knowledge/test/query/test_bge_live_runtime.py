"""TEST-314 / SC-314 真实 AgentGraph 与受控分数替身，不会加载权重。"""
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from knowledge.processor.query_process.agent.graph import AgentGraph
from knowledge.processor.query_process.agent.planning import Step, search_text
from knowledge.processor.query_process.agent.tools import ToolRun
from knowledge.processor.query_process.nodes.rerank import RerankNode
from knowledge.processor.query_process.retrieval.contracts import Attempt, Candidate, ToolResult
from knowledge.processor.query_process.retrieval.registry import Registry
from knowledge.test.query.bge_cases import cases, corpus
from knowledge.test.query.bge_replay import replay_config


_SCORES = [.1, .96, .01, .94, .97]
_BAD = [None, [], [.5] * 4, [.1] * 6, [.1] * 5, .5,
        *([.1, .2, .4, .5, x] for x in [True, "0.1", None, float("nan"), float("inf")])]


@pytest.fixture
def runtime(isolated):
    from knowledge.test.query import bge_live_runtime
    return bge_live_runtime


@pytest.fixture
def model():
    weight = SimpleNamespace(device=SimpleNamespace(type="cpu"), dtype="torch.float32")
    return SimpleNamespace(target_devices=["cpu"], model=SimpleNamespace(parameters=lambda: iter([weight])),
                           compute_score=Mock(return_value=_SCORES.copy()))


def _row(graph, task, item, turn=1):
    channel = "embedding" if turn == 1 else "hyde"
    event = Attempt(run_ref=graph.run.request.run_ref, task=task, round=turn, channel=channel,
                    attempt=f"{channel}-{turn}", status="ok", started=True, elapsed_ms=1.)
    docs = [d for d in corpus() if d["item_name"] == item]
    candidates = tuple(Candidate(**d, rank=i, score=1./i, integer_id=True)
                       for i, d in enumerate(docs, 1))
    return ToolResult(attempt=event, candidates=candidates, counts={"valid": 5})


def _case(case="compare", *, single=False):
    graph = AgentGraph(ToolRun(Registry(replay_config()), isolated=True, snapshot="live"))
    targets = cases()[case].goals
    goals = {g.key: g for g in (targets[:1] if single else targets)}
    steps = {f"t{i}": Step(key=f"t{i}", goal=k) for i, k in enumerate(goals)}
    rows = [_row(graph, k, goals[s.goal].item) for k, s in steps.items()]
    return graph, rows, steps, goals


def test_live_warmup(runtime, model):
    runtime.warmup(model)
    model.compute_score.assert_called_once_with([["A1 接口", d["content"]] for d in corpus()[:5]])


@pytest.mark.parametrize("fault", ["gpu", "dtype", "target", "unloaded", "exception"])
def test_live_warmup_device(runtime, model, fault):
    weight = next(model.model.parameters())
    if fault == "gpu":
        weight.device.type = "cuda"
    elif fault == "dtype":
        weight.dtype = "torch.float16"
    elif fault == "target":
        model.target_devices = ["cpu", "cpu"]
    elif fault == "unloaded":
        model.model.parameters = lambda: iter([])
    else:
        model.compute_score.side_effect = RuntimeError("SYNTH_PRIVATE")
    with pytest.raises(RuntimeError) as exc:
        runtime.warmup(model)
    assert "SYNTH_PRIVATE" not in str(exc.value)


@pytest.mark.parametrize("values", _BAD)
@pytest.mark.parametrize("warm", [True, False])
def test_live_invalid_scores(runtime, model, monkeypatch, values, warm):
    model.compute_score.return_value = values
    if warm:
        with pytest.raises(RuntimeError):
            runtime.warmup(model)
    else:
        runtime.install_ranking(monkeypatch, model)
        graph, *args = _case()
        with pytest.raises(RuntimeError):
            graph.rank(*args)


@pytest.mark.parametrize("case", list(cases()))
def test_live_frozen_inputs(runtime, model, monkeypatch, case):
    from knowledge.tools import reranker_utils

    original = AgentGraph.rank, reranker_utils.get_reranker_model
    graph, rows, steps, goals = _case(case)
    with monkeypatch.context() as patch:
        runtime.install_ranking(patch, model)
        first = graph.rank(rows, steps, goals)
        assert len(model.compute_score.mock_calls) == len(goals)
        for task, invocation in zip(steps, model.compute_score.call_args_list, strict=True):
            target = goals[steps[task].goal]
            docs = [d for d in corpus() if d["item_name"] == target.item]
            assert invocation.args == ([[search_text(target), d["content"]] for d in docs],)
            table = first["rankings"][task]
            assert not table["reason"]
            assert table["selected"] == [table["fused"][i]["key"] for i in [4, 1, 3]]
        if case == "D3":
            rows.append(_row(graph, "t1", "D3", 2))
            second = graph.rank(rows, steps, goals, first["rankings"])
            assert len(model.compute_score.mock_calls) == 5
            assert model.compute_score.call_args == model.compute_score.call_args_list[1]
            assert second["rankings"]["t1"]["selected"] == first["rankings"]["t1"]["selected"]
    assert (AgentGraph.rank, reranker_utils.get_reranker_model) == original


@pytest.mark.parametrize("fault", [
    "empty", "wrong_scope", "error", "warning", "not_started", "wrong_tool", "wrong_attempt", "wrong_task",
    "missing_task", "repeat", "count", "short", "double", "modified", "rank", "foreign", "title", "other_id",
    "url", "version", "snapshot", "unsupported",
])
def test_live_reject_before_scoring(runtime, monkeypatch, model, fault):
    runtime.install_ranking(monkeypatch, model)
    graph, rows, steps, goals = _case()
    first = rows[0]
    docs = list(first.candidates)
    event = first.attempt
    changes = {
        "wrong_scope": {"run_ref": "foreign"}, "error": {"status": "error"},
        "warning": {"warnings": {"missing": 1}}, "not_started": {"started": False},
        "wrong_tool": {"channel": "hyde"}, "wrong_attempt": {"attempt": "swap"},
        "wrong_task": {"task": "wrong"},
    }
    damage = {
        "modified": {"content": "SYNTH_PRIVATE"}, "foreign": {"item_name": "B2"},
        "rank": {"rank": 2}, "title": {"title": "其他手册"}, "url": {"url": "unknown"},
        "other_id": {"chunk_id": "1"}, "version": {"version": "other"}, "snapshot": {"snapshot": "other"},
    }
    if fault in changes:
        event = event.model_copy(update=changes[fault])
    elif fault in damage:
        docs[0] = docs[0].model_copy(update=damage[fault])
    elif fault == "empty":
        docs.clear()
        event = event.model_copy(update={"status": "empty"})
    elif fault == "short":
        docs.pop()
    elif fault == "double":
        docs[-1] = docs[0].model_copy(update={"rank": 5})
    elif fault == "missing_task":
        rows.pop()
    elif fault == "repeat":
        rows.append(first)
    elif fault == "count":
        first = first.model_copy(update={"counts": {"valid": 4}})
    elif fault == "unsupported":
        key = next(iter(goals))
        goals[key] = goals[key].model_copy(update={"attribute": "自由输入"})
    rows[0] = first.model_copy(update={"attempt": event, "candidates": tuple(docs)})
    with pytest.raises(RuntimeError):
        graph.rank(rows, steps, goals)
    model.compute_score.assert_not_called()


@pytest.mark.parametrize("turn", [1, 2])
@pytest.mark.parametrize("fault", ["bypass", "wrong_query", "bad_pairs", "exception", "reason", "order", "cut"])
def test_live_degradation(runtime, model, monkeypatch, fault, turn):
    original = RerankNode.rank_task
    corrupted = []

    def rank(self, question, docs):
        if not question.startswith("D3 ") or len(corrupted) + 1 != turn:
            if question.startswith("D3 "):
                corrupted.append(False)
            return original(self, question, docs)
        corrupted.append(True)
        if fault == "bypass":
            return docs[:3], ""
        if fault == "wrong_query":
            question = "SYNTH_PRIVATE"
        if fault == "bad_pairs":
            docs = [*docs[:-1], dict(docs[-1], content="SYNTH_PRIVATE")]
        if fault == "exception":
            model.compute_score.side_effect = RuntimeError("SYNTH_PRIVATE")
        kept, reason = original(self, question, docs)
        if fault == "reason":
            reason = "rerank_failed"
        if fault == "order":
            kept.reverse()
        if fault == "cut":
            kept.pop()
        return kept, reason

    monkeypatch.setattr(RerankNode, "rank_task", rank)
    runtime.install_ranking(monkeypatch, model)
    graph, rows, steps, goals = _case("D3")
    previous = None
    if turn == 2:
        previous = graph.rank(rows, steps, goals)["rankings"]
        rows.append(_row(graph, "t1", "D3", 2))
    with pytest.raises(RuntimeError) as exc:
        graph.rank(rows, steps, goals, previous)
    assert "SYNTH_PRIVATE" not in str(exc.value) and corrupted[-1] is True
    assert all("SYNTH_PRIVATE" not in str(c) for c in model.compute_score.call_args_list)


def test_live_stalled_ranker(runtime, model, monkeypatch):
    """模拟超时后工作线程继续推理。另一运行不可排队或取得旧分数，结束后可重新调用。"""
    started, release, ended = Event(), Event(), Event()

    def compute(pairs):
        started.set()
        assert release.wait(5)
        ended.set()
        return _SCORES.copy()

    model.compute_score.side_effect = compute
    runtime.install_ranking(monkeypatch, model)
    old, *old_args = _case(single=True)
    next_graph, *next_args = _case(single=True)
    with ThreadPoolExecutor(2) as workers:
        future = workers.submit(old.rank, *old_args)
        try:
            assert started.wait(2)
            other = workers.submit(next_graph.rank, *next_args)
            with pytest.raises(RuntimeError):
                other.result(timeout=1)
            assert model.compute_score.call_count == 1
        finally:
            release.set()
        future.result(timeout=3)
    assert ended.is_set()
    model.compute_score.side_effect = None
    model.compute_score.return_value = [.99, .98, .97, .01, 0.]
    fresh, *args = _case(single=True)
    result = fresh.rank(*args)["rankings"]["t0"]
    assert result["selected"] == [d["key"] for d in result["fused"][:3]]
    assert model.compute_score.call_count == 2


@pytest.mark.parametrize("malformed", [bytes(range(5)), set(range(5)), dict.fromkeys(range(5))])
@pytest.mark.parametrize("warm", [False, True])
def test_live_score_positions(runtime, model, monkeypatch, malformed, warm):
    """键、集合元素和字节都可以迭代为五个不同数值，却不是模型逐位得分。"""
    model.compute_score.return_value = malformed
    runtime.install_ranking(monkeypatch, model)
    graph, *args = _case(single=True)
    with pytest.raises(RuntimeError):
        runtime.warmup(model) if warm else graph.rank(*args)


@pytest.mark.parametrize("damaged", ["wrong_tool", "duplicate", "missing", "damaged", "swapped"])
def test_live_hyde_receipt(runtime, model, monkeypatch, damaged):
    runtime.install_ranking(monkeypatch, model)
    graph, rows, steps, goals = _case("D3")
    first = graph.rank(rows, steps, goals)
    extra = _row(graph, "t1", "D3", 2)
    if damaged == "wrong_tool":
        extra = extra.model_copy(update={"attempt": extra.attempt.model_copy(update={"channel": "kg"})})
    elif damaged == "duplicate":
        rows.append(extra)
    elif damaged == "damaged":
        extra = extra.model_copy(update={"candidates": extra.candidates[:-1]})
    elif damaged == "swapped":
        extra = _row(graph, "t0", "H1", 2)
    if damaged != "missing":
        rows.append(extra)
    with pytest.raises(RuntimeError):
        graph.rank(rows, steps, goals, first["rankings"])
    assert model.compute_score.call_count == 4


def test_live_orphaned_worker(runtime, model, monkeypatch):
    """精确模拟 Future 超时，调用方退出，底层计算继续占用资源。"""
    started, release = Event(), Event()

    def compute(pairs):
        started.set()
        assert release.wait(5)
        return _SCORES.copy()

    runtime.install_ranking(monkeypatch, model)
    old, *args = _case(single=True)
    model.compute_score.side_effect = compute
    late = []
    with ThreadPoolExecutor(2) as workers:
        def expire(fn, *args):
            late.append(workers.submit(fn, *args))
            assert started.wait(2)
            raise TimeoutError("expired")

        monkeypatch.setattr(old.run, "call", expire)
        try:
            with pytest.raises(TimeoutError):
                old.rank(*args)
            assert not late[0].done()
            second, *current = _case(single=True)
            with pytest.raises(RuntimeError):
                workers.submit(second.rank, *current).result(timeout=1)
            assert model.compute_score.call_count == 1
        finally:
            release.set()
        late[0].result(timeout=2)
    model.compute_score.side_effect = None
    model.compute_score.return_value = [.99, .98, .97, .01, 0.]
    graph, *args = _case(single=True)
    table = graph.rank(*args)["rankings"]["t0"]
    assert table["selected"] == [row["key"] for row in table["fused"][:3]]
    assert model.compute_score.call_count == 2


def _corrupt_pool(monkeypatch, turn, fault):
    """保留打分和入选，单独破坏图返回给控制器的证据。"""
    original = AgentGraph.rank
    changed = []

    def corrupt(self, rows, steps, goals, previous=None):
        result = original(self, rows, steps, goals, previous)
        if turn != 1 + int(previous is not None):
            return result
        pool = result["pool"]
        hits = pool["hits"]
        hit = next(h for h in hits if h["round"] == turn and h["rank"] == 1)
        doc = next(d for d in pool["evidence"].values() if d["chunk_id"] == "9100000000000022")
        if fault in ("title", "snapshot", "item_name", "chunk_id", "version"):
            doc[fault] = "SYNTH_PRIVATE"
        elif fault == "run_ref":
            pool["run_ref"] = "other"
        elif fault == "missing":
            hits.remove(hit)
        elif fault == "reordered":
            hits.reverse()
        elif fault == "duplicate":
            hits.append(hit)
        elif fault == "rank_bool":
            hit["rank"] = True
        elif fault == "round_float":
            hit["round"] = float(turn)
        elif fault == "score_int":
            assert hit["score"] == 1.
            hit["score"] = 1
        elif fault == "pool_bool":
            pool["missing_snapshot"] = False
        elif fault == "tuple":
            pool["hits"] = tuple(hits)
        elif fault == "joint":
            # 事后才重建回执时，可能连入参被同步改写都发现不了。
            doc["title"] = "SYNTH_PRIVATE"
            source = next(r for r in rows if r.candidates[0].item_name == "H1")
            candidate = source.candidates[1].model_copy(update={"title": "SYNTH_PRIVATE"})
            rows[rows.index(source)] = source.model_copy(
                update={"candidates": (source.candidates[0], candidate, *source.candidates[2:])})
        else:
            hit[fault] = "other"
        changed.append(turn)
        return result

    monkeypatch.setattr(AgentGraph, "rank", corrupt)
    return changed


@pytest.mark.parametrize("turn", [1, 2])
@pytest.mark.parametrize("fault", [
    "title", "snapshot", "item_name", "chunk_id", "version", "run_ref", "missing", "reordered", "duplicate",
    "digest", "query_ref", "task", "channel", "rank_bool", "round_float", "score_int", "pool_bool", "tuple", "joint",
])
def test_live_pool_matches_verified_rows(runtime, model, monkeypatch, turn, fault):
    changed = _corrupt_pool(monkeypatch, turn, fault)
    runtime.install_ranking(monkeypatch, model)
    graph, rows, steps, goals = _case("D3")
    previous = None
    if turn == 2:
        previous = graph.rank(rows, steps, goals)["rankings"]
        rows.append(_row(graph, "t1", "D3", 2))
    with pytest.raises(RuntimeError, match="^live_ranking_failed$"):
        graph.rank(rows, steps, goals, previous)
    assert changed == [turn]


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("case,turn,fault", [("D2", 1, "title"), ("D3", 2, "missing")])
def test_live_pool_mismatch_stops_publication(isolated, monkeypatch, stream, case, turn, fault):
    """TEST-314 / SC-314 同步和 SSE 均不得发布缺失来源的正常结论。"""
    from fastapi.testclient import TestClient
    from knowledge.test.query.bge_live_index import LiveIndex
    from knowledge.test.query.bge_live_preview import ORIGIN, create_preview
    from knowledge.test.query.test_bge_live_preview import _data, _scores, _send

    changed = _corrupt_pool(monkeypatch, turn, fault)
    model = SimpleNamespace(compute_score=_scores)
    app = create_preview(monkeypatch, ORIGIN, LiveIndex(_data()), model)
    with TestClient(app, base_url=ORIGIN, headers={"Origin": ORIGIN}) as client:
        data = _send(client, cases()[case].question, stream)
    assert changed == [turn]
    assert data["status"] == "failed" and data["error"] and not data["answer"]
    assert not data.get("citation_origins") and "SYNTH_PRIVATE" not in str(data)
