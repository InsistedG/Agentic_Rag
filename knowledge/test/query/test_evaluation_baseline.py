"""逐题评测和隔离契约。"""
import json
from pathlib import Path

import pytest

from knowledge.evaluation.retrieval_evaluator import RetrievalEvaluator


def test_isolated_runs(replay, monkeypatch):
    """TEST-011 / SC-011 同号跨组，不读写会话。"""
    from knowledge.processor.query_process.main_graph import query_app
    from knowledge.processor.query_process.nodes.item_name_confirm import ItemNameConfirmNode
    reads = []
    monkeypatch.setattr(ItemNameConfirmNode, "_get_history", lambda *a: reads.append(1) or [])
    seen = []
    invoke = query_app.invoke

    def observe(state):
        seen.append(state["session_id"])
        return invoke(state)

    monkeypatch.setattr(query_app, "invoke", observe)
    evaluator = RetrievalEvaluator()
    for group in ["old", "new", "new"]:
        evaluator.group = group
        evaluator._run_pipeline([{"query": "D", "query_id": "same"}])
    assert len(set(seen)) == 3
    assert reads == [] and replay.writes == []


def test_snapshot_ids(isolated, tmp_path):
    """TEST-012 / SC-012 原件精确读取，错误映射隔离。"""
    source = Path("knowledge/evaluation/data/testset_mixed.json")
    rows = RetrievalEvaluator._load_testset(str(source))
    ids = [x for row in rows for x in row["expected_chunk_ids"]]
    assert all(isinstance(x, str) for x in ids)
    assert len(ids) == 35 and len(set(json.loads(json.dumps(ids)))) == 32
    assert sum(len(set(r["expected_chunk_ids"])) == 2 for r in rows) == 10
    bad = tmp_path / "loss.json"
    bad.write_text(json.dumps([{"query": "D", "expected_chunk_ids": [1.1e18]}]))
    with pytest.raises(ValueError):
        RetrievalEvaluator._load_testset(str(bad))
    evaluator = RetrievalEvaluator()
    assert evaluator._ranking_status(rows[0], "wrong") == "unverified"
    with pytest.raises(RuntimeError, match="隔离"):
        evaluator.evaluate(str(source))


def test_actual_input(replay, monkeypatch):
    """TEST-013 / SC-013 裁判只看到实际入模材料。"""
    from knowledge.processor.query_process.config import get_config
    monkeypatch.setattr(get_config(), "max_context_chars", 48)
    rec = RetrievalEvaluator()._run_pipeline([{"query": "D"}])[0]
    sent = replay.prompts[0]
    assert rec["retrieved_contexts"] == [s for s in ("SYNTH-A", "SYNTH-W") if s in sent]
    assert len(rec["retrieved_contexts"]) == 1
    assert len(rec["reranked_ids"]) > len(rec["visible_ids"]) == 1
    assert rec["omitted"]["documents"] > 0


@pytest.mark.parametrize("valid", [25, 5, 0])
def test_judge_rows(isolated, tmp_path, monkeypatch, valid):
    """TEST-014 / SC-014 均值相同、缺失数不同及裁判失败。"""
    monkeypatch.setenv("EVAL_ISOLATED", "1")
    data = tmp_path / "fixture.json"
    data.write_text(json.dumps([{"query_id": i, "query": "secret-input"} for i in range(25)]))
    runner = RetrievalEvaluator()
    runner.snapshot = "synthetic"
    monkeypatch.setattr(runner, "_run_pipeline", lambda items: [
        dict(query_id=i, elapsed_s=0.1, retrieved_contexts=["A"], response="ok",
             action="answer", error=None) for i in range(len(items))])
    monkeypatch.setattr(runner, "_run_ragas_evaluate", lambda records: [
        {"faithfulness": 0.8 if i < valid else float("nan")} for i in range(len(records))])
    report = runner.evaluate(str(data))
    assert {"timestamp", "testset", "num_queries", "summary", "per_query", "config_snapshot"} <= report.keys()
    assert report["coverage"]["faithfulness"] == {"valid": valid, "expected": 25}
    assert report["summary"]["faithfulness"] == (0.8 if valid else None)
    assert sum(r["scores"]["faithfulness"] is not None for r in report["per_query"]) == valid
    assert sum("faithfulness" in r["missing"] for r in report["per_query"]) == 25 - valid
    assert "secret-input" not in json.dumps(report, allow_nan=False)


def test_trial_never_changes_service(isolated, monkeypatch):
    """TEST-015 / SC-015 在试验运行期间观察服务配置。"""
    from knowledge.evaluation.recall_optimizer import RecallOptimizer
    from knowledge.processor.query_process.config import get_config
    initial = get_config().rrf_k
    observed = []

    def fail(self, path):
        observed.append(get_config().rrf_k)
        raise RuntimeError("trial")

    monkeypatch.setattr(RetrievalEvaluator, "evaluate", fail)
    with pytest.raises(RuntimeError, match="trial"):
        RecallOptimizer()._evaluate_params({"rrf_k": initial + 1}, "unused")
    assert observed == [initial] and get_config().rrf_k == initial


def test_real_aggregation_path(isolated, monkeypatch, tmp_path):
    """TEST-014 / SC-014 覆盖旧版提前聚合丢失行，替换裁判 SDK。"""
    import sys
    from types import SimpleNamespace
    import pandas as pd

    class Frame:
        def to_pandas(self):
            return pd.DataFrame({"faithfulness": [0.8, float("nan")]})

    monkeypatch.setenv("EVAL_ISOLATED", "1")
    modules = {
        "ragas": SimpleNamespace(evaluate=lambda **kw: Frame(),
                                 EvaluationDataset=SimpleNamespace(from_list=lambda x: x)),
        "ragas.metrics": SimpleNamespace(faithfulness=1, context_precision=2, context_recall=3),
        "ragas.llms": SimpleNamespace(llm_factory=lambda *a, **kw: None),
        "openai": SimpleNamespace(OpenAI=lambda **kw: None),
    }
    for name, mod in modules.items():
        monkeypatch.setitem(sys.modules, name, mod)
    records = [{"query_id": i, "response": "ok", "user_input": "D", "reference": "ok",
                "retrieved_contexts": ["A"], "elapsed_s": 1} for i in range(2)]
    runner = RetrievalEvaluator()
    runner.snapshot = "fixture"
    monkeypatch.setattr(runner, "_run_pipeline", lambda items: records)
    data = tmp_path / "fixture.json"
    data.write_text(json.dumps([{"query": "D"}, {"query": "E"}]))
    report = runner.evaluate(str(data))
    assert report.get("coverage", {}).get("faithfulness") == {"valid": 1, "expected": 2}
    assert report["per_query"][0]["scores"]["faithfulness"] == 0.8


def test_no_visible_body(replay, monkeypatch):
    """TEST-013 / SC-013 没有一片能装入时，不允许仅靠记忆或图关系生成事实。"""
    from knowledge.processor.query_process.config import get_config
    from knowledge.processor.query_process.nodes.answer_output import AnswerOutputNode
    monkeypatch.setattr(get_config(), "max_context_chars", 8)
    data = AnswerOutputNode().process(dict(
        original_query="D", evaluation=True, embedding_status={"status": "ok"},
        reranked_docs=[{"chunk_id": "1", "text": "SYNTH-A-long"}], kg_triples=["X"]))
    assert not replay.prompts and data["outcome"] == "insufficient"
    assert data["visible_evidence"] == [] and data["omitted"]["relations"] == 1
    assert data["omitted"]["reason"] == "context_budget"


def test_tracing_off(controls, replay, monkeypatch):
    """TEST-011、TEST-038 / SC-011、SC-038 在图和分支的调用点复核关闭自动追踪。"""
    from langsmith.run_helpers import get_tracing_context
    from knowledge.api import query_router as router
    from knowledge.processor.query_process.nodes.search_embedding import SearchEmbeddingNode
    from fastapi.testclient import TestClient

    seen = []
    def observe(*args):
        seen.append(get_tracing_context()["enabled"])
        return {}

    monkeypatch.setattr(router.query_app, "invoke", observe)
    monkeypatch.setattr(router.query_app, "stream", observe)
    monkeypatch.setattr(SearchEmbeddingNode, "process", observe)
    RetrievalEvaluator()._run_pipeline([{"query": "D"}])
    SearchEmbeddingNode()({"original_query": "D"})
    with TestClient(router.app, base_url="https://testserver",
                    headers={"Origin": "https://testserver"}) as c:
        assert c.post("/query", json={"query": "D"}).status_code == 200
    assert len(seen) == 3 and all(flag is False for flag in seen)


def test_parallel_trials(replay, monkeypatch):
    """TEST-015 / SC-015 两组同时执行，检查实际分支 K 和服务默认值。"""
    from threading import Barrier, Lock
    from concurrent.futures import ThreadPoolExecutor
    from knowledge.processor.query_process.config import get_config
    from knowledge.processor.query_process.nodes.search_embedding import SearchEmbeddingNode
    from knowledge.processor.query_process.nodes.search_embedding_hyde import SearchEmbeddingHydeNode
    meeting = Barrier(2)
    seen, lock = {}, Lock()

    def observe(self, state):
        name = "hyde" if self.name.endswith("hyde") else "embedding"
        if name == "embedding":
            meeting.wait(timeout=4)
        with lock:
            seen.setdefault(state["original_query"], {})[name] = self.config.search_limit(name)
        return {}

    monkeypatch.setattr(SearchEmbeddingNode, "process", observe)
    monkeypatch.setattr(SearchEmbeddingHydeNode, "process", observe)
    def run(k):
        evaluator = RetrievalEvaluator(group=str(k), overrides={
            "use_search_limits": True, "embedding_search_limit": k, "hyde_search_limit": k+6})
        return evaluator._run_pipeline([{"query_id": 1, "query": str(k)}])[0]

    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(run, [7, 9]))
    for k, row in zip((7, 9), results):
        assert seen[str(k)] == row["effective_k"] == {"embedding": k, "hyde": k+6}
        assert row["action"] == "answer"
    assert get_config().search_limit("hyde") == 10


def test_report_boundary(replay):
    """TEST-013、TEST-015 / SC-013、SC-015 逐题对照保留来源、调用和省略原因。"""
    record = RetrievalEvaluator()._run_pipeline([{"query": "D"}])[0]
    assert record.get("sources") == ["local", "web"]
    assert set(record["branches"]) == {"embedding", "hyde", "kg", "web"}
    assert record["branches"]["embedding"]["status"] == "ok"
    assert record["branches"]["kg"]["status"] == "empty"
    assert record["usage"]["tokens"] is None
    assert "SYNTH" not in json.dumps(RetrievalEvaluator._aggregate([record], [])[0])


@pytest.mark.parametrize("enabled, vector, hyde, expected", [
    (True, 0, 13, None),
    (True, 7, 0, None),
    (False, 7, 13, {"embedding": 10, "hyde": 10}),
    (True, 7, 13, {"embedding": 7, "hyde": 13}),
])
def test_limit_preflight(replay, monkeypatch, tmp_path, enabled, vector, hyde, expected):
    """TEST-016 / SC-016 整组 K 预检，任一路非法时图、检索、模型和裁判均不得执行。"""
    from knowledge.processor.query_process.main_graph import query_app

    monkeypatch.setenv("EVAL_ISOLATED", "1")
    data = tmp_path / "fixture.json"
    data.write_text(json.dumps([{"query": "D"}]), encoding="utf-8")
    runner = RetrievalEvaluator(snapshot="synthetic", overrides={
        "use_search_limits": enabled,
        "embedding_search_limit": vector,
        "hyde_search_limit": hyde,
    })
    calls = []
    invoke = query_app.invoke

    def observe(state):
        calls.append("graph")
        return invoke(state)

    monkeypatch.setattr(query_app, "invoke", observe)
    monkeypatch.setattr(runner, "_run_ragas_evaluate", lambda rows: calls.append("judge") or [])
    if expected is None:
        with pytest.raises(ValueError, match="检索上限"):
            runner.evaluate(str(data))
        assert not calls and not replay.count and not replay.prompts
    else:
        report = runner.evaluate(str(data))
        assert calls == ["graph", "judge"]
        assert replay.count["embedding_chunks"] == replay.count["hyde_embedding_chunks"] == 1
        assert len(replay.prompts) == 1
        assert report["config_snapshot"]["effective_k"] == report["per_query"][0]["effective_k"] == expected
