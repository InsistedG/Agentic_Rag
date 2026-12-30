"""TEST-252 / SC-252 在临时目录验证同秒报告隔离和成功批次的可追溯性。"""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
from threading import Barrier
from types import SimpleNamespace
from uuid import UUID

import pytest

from knowledge.evaluation import recall_optimizer as optimizer
from knowledge.evaluation.retrieval_evaluator import RetrievalEvaluator


NOW = datetime(2026, 12, 27, 8, 30, 12)


@pytest.fixture
def runner(isolated, monkeypatch, tmp_path):
    # 只冻结调参器的时钟，测试线程和 pytest 仍使用真实时钟。
    monkeypatch.setattr(optimizer, "datetime", SimpleNamespace(now=lambda: NOW))
    return optimizer.RecallOptimizer(SimpleNamespace(
        eval_reports_dir=str(tmp_path / "reports"), eval_optimization_method="grid",
        eval_target_metric="faithfulness",
    ))


def test_trial_report_concurrent(runner, tmp_path):
    """TEST-252 / SC-252 同一秒开始的并发保存返回独立路径，且内容逐个对应。"""
    rows = [{"批次": i, "best_score": i / 10} for i in range(6)]
    ready = Barrier(len(rows), timeout=10)

    def save(row):
        ready.wait()
        return Path(runner._save_report(row))

    with ThreadPoolExecutor(max_workers=len(rows)) as executor:
        files = list(executor.map(save, rows))
    assert len(set(files)) == len(rows)
    assert set(files) == set((tmp_path / "reports").glob("optimize_*.json"))
    assert [json.loads(path.read_text(encoding="utf-8")) for path in files] == rows


def test_trial_report_collision(runner, monkeypatch, tmp_path):
    """TEST-252 / SC-252 时间和随机标识同时碰撞时原文件逐字节保留。"""
    fixed = UUID("bbae014e-00a8-490d-8bf5-64356366a686")
    monkeypatch.setattr(optimizer, "uuid", SimpleNamespace(uuid4=lambda: fixed), raising=False)
    path = Path(runner._save_report({"批次": "先到"}))
    before = path.read_bytes()
    assert json.loads(before) == {"批次": "先到"}
    with pytest.raises(FileExistsError):
        runner._save_report({"批次": "后到"})
    assert path.read_bytes() == before
    assert list((tmp_path / "reports").iterdir()) == [path]


def test_trial_report_batch(runner, monkeypatch, tmp_path):
    """TEST-252 / SC-252 用实际 evaluate 和 optimize 核对磁盘报告与返回值，替换检索和裁判。"""
    dataset = tmp_path / "设备.json"
    dataset.write_text(json.dumps([{"query_id": i, "query": f"SYNTH-INPUT-{i}"}
                                   for i in (1, 2)]), encoding="utf-8")
    monkeypatch.setenv("EVAL_ISOLATED", "1")
    monkeypatch.setenv("EVAL_INDEX_SNAPSHOT", "synthetic-2026")
    monkeypatch.setattr(optimizer, "SEARCH_SPACE", {"rrf_k": [30, 60]})

    def pipeline(self, items):
        assert self.group == "trial"
        self.run = UUID(int=self.overrides["rrf_k"]).hex
        return [{"query_id": item["query_id"], "action": "answer", "error": None,
                 "user_input": item["query"], "response": "SYNTH-ANSWER",
                 "retrieved_contexts": ["SYNTH-CONTEXT"]} for item in items]

    def judge(self, records):
        score = 0.92 if self.overrides["rrf_k"] == 60 else 0.0
        return [{"faithfulness": score, "context_precision": 1.0, "context_recall": 1.0}
                for _ in records]

    monkeypatch.setattr(RetrievalEvaluator, "_run_pipeline", pipeline)
    monkeypatch.setattr(RetrievalEvaluator, "_run_ragas_evaluate", judge)
    output = runner.optimize(str(dataset))
    path, = (tmp_path / "reports").glob("optimize_*.json")
    saved = path.read_text(encoding="utf-8")
    assert json.loads(saved) == output
    assert "SYNTH-" not in saved and str(tmp_path) not in saved
    assert output["timestamp"] == NOW.isoformat() and output["testset"] == dataset.name
    assert output["method"] == "grid" and output["target_metric"] == "faithfulness"
    assert output["best_params"] == {"rrf_k": 60} and output["best_score"] == 0.92
    trials = output["all_trials"]
    assert output["num_trials"] == len(trials) == 2
    assert [(row["trial"], row["params"], row["score"]) for row in trials] == [
        (2, {"rrf_k": 60}, 0.92), (1, {"rrf_k": 30}, 0.0),
    ]
    assert all(row["elapsed_s"] >= 0 for row in trials)
    assert output["dataset_sha256"] == sha256(dataset.read_bytes()).hexdigest()
    assert output["snapshot"] == "synthetic-2026"
