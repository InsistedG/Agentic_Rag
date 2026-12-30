"""TEST-249 / SC-249 先验证完整题集，金标与评分使用同一份输入。"""
from hashlib import sha256
import json
from pathlib import Path

import pytest

from knowledge.evaluation.retrieval_evaluator import RetrievalEvaluator


@pytest.fixture
def trial(isolated, monkeypatch, tmp_path):
    monkeypatch.setenv("EVAL_ISOLATED", "1")
    runner = RetrievalEvaluator(snapshot="index-a")
    calls = []

    def run(items):
        calls.append(items)
        return [dict(query_id=item.get("query_id", i), retrieved_contexts=[],
                     ranking=runner._ranking_status(item, runner.snapshot))
                for i, item in enumerate(items)]

    monkeypatch.setattr(runner, "_run_pipeline", run)
    monkeypatch.setattr(runner, "_run_ragas_evaluate", lambda rows: calls.append("judge") or [])
    monkeypatch.setattr(runner, "_snapshot_config", lambda: {})
    return runner, tmp_path / "cases.json", calls


@pytest.mark.parametrize("bad", [
    "12345", {"123": 1}, {}, 123, False, None, [None], [False], [-1], [1.0], [1.1e18],
    ["１"], ["1 "], [""], [2**63], ["9223372036854775808"], [{}], [["123"]], ["123", True],
])
def test_trial_gold_rejects_invalid_ids(trial, bad):
    runner, path, calls = trial
    path.write_text(json.dumps([{"query": "A"}, {"query": "B", "expected_chunk_ids": bad}]),
                    encoding="utf-8")
    with pytest.raises(ValueError):
        runner.evaluate(str(path))
    assert not calls


@pytest.mark.parametrize("data", [
    None, {}, [], "abc", [None], ["query"], [{}], [{"query": None}], [{"query": " "}],
    [{"query": "A", "query_id": 1}, {"query": "B", "query_id": "1"}],
    [{"query": "A"}, {"query": "B", "query_id": "0"}],
])
def test_trial_gold_invalid_dataset(trial, data):
    runner, path, calls = trial
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError):
        runner.evaluate(str(path))
    assert not calls


@pytest.mark.parametrize("query_id", [None, "", " ", "A\nB", " 1", "1 ", False, 1.0, -1, {}, []])
def test_trial_gold_invalid_query_id(trial, query_id):
    runner, path, calls = trial
    path.write_text(json.dumps([{"query": "D", "query_id": query_id}]), encoding="utf-8")
    with pytest.raises(ValueError):
        runner.evaluate(str(path))
    assert not calls


def test_trial_gold_one_input_snapshot(trial, monkeypatch):
    """读完后替换临时文件，指纹、题号与实际题集仍须一致。"""
    runner, path, calls = trial
    blob = json.dumps([{"query": "A", "query_id": 0, "expected_chunk_ids": [
        9007199254740993, 2**63 - 1, "0041", "41", 0,
    ]}]).encode()
    path.write_bytes(blob)
    read = Path.read_bytes
    opened = []

    def replace_after_read(file):
        raw = read(file)
        if file == path:
            opened.append(file)
            file.write_bytes(b'[{"query":"B","query_id":1}]')
        return raw

    monkeypatch.setattr(Path, "read_bytes", replace_after_read)
    report = runner.evaluate(str(path))
    assert opened == [path]
    assert report["dataset_sha256"] == sha256(blob).hexdigest()
    assert calls == [[{"query": "A", "query_id": 0, "expected_chunk_ids": [
        "9007199254740993", "9223372036854775807", "0041", "41", "0",
    ]}], "judge"]


def test_trial_gold_manifest_requires_explicit_query_id(trial):
    runner, path, calls = trial
    blob = json.dumps([
        {"query": "D", "expected_chunk_ids": [1]},
        {"query": "E", "query_id": 1, "expected_chunk_ids": ["0041", "41"]},
        {"query": "F", "query_id": "问三"},
        {"query": "G", "query_id": "q4", "expected_chunk_ids": []},
    ]).encode()
    path.write_bytes(blob)
    runner.manifest = {
        "snapshot": runner.snapshot, "dataset": sha256(blob).hexdigest(),
        "verified_ids": {"None": ["1"], "0": ["1"], "1": ["0041", "41"], "问三": [], "q4": []},
    }
    rows = runner.evaluate(str(path))["per_query"]
    assert [row["query_id"] for row in rows] == [0, 1, "问三", "q4"]
    assert [row["ranking"] for row in rows] == ["unverified", "verified", "unverified", "unverified"]
    assert calls[-1] == "judge"


@pytest.mark.parametrize("change", [
    {"dataset": "b"}, {"snapshot": "v2"}, {"verified_ids": None}, {"verified_ids": []},
    {"verified_ids": {"0": [1, 2]}}, {"verified_ids": {"0": ["2", "1"]}},
    {"verified_ids": {"0": "12"}}, {"verified_ids": {"0": ["1"]}},
])
def test_trial_gold_wrong_manifest(trial, change):
    runner, _, _ = trial
    runner.dataset = "a"
    runner.manifest = dict(dataset="a", snapshot="v1", verified_ids={"0": ["1", "2"]})
    item = {"query_id": 0, "expected_chunk_ids": ["1", "2"]}
    assert runner._ranking_status(item, "v1") == "verified"
    runner.manifest.update(change)
    assert runner._ranking_status(item, "v1") == "unverified"


@pytest.mark.parametrize("ids", ["12", [1], ["１"], ["-1"], ["9223372036854775808"]])
def test_trial_gold_unparsed_item_never_verifies(trial, ids):
    runner, _, _ = trial
    runner.dataset = "a"
    runner.manifest = dict(dataset="a", snapshot="v1", verified_ids={"0": ids})
    assert runner._ranking_status({"query_id": 0, "expected_chunk_ids": ids}, "v1") == "unverified"


@pytest.mark.parametrize("snapshot", [None, False, True, 0, 1, [], {}, " ", "\n", "v1\nv2",
                                       "v1\x00", "v1\u200b", " v1", "v1 "])
def test_trial_gold_invalid_snapshot(trial, monkeypatch, snapshot):
    """调用者显式给错快照，环境变量也不能替换它再运行。"""
    runner, path, calls = trial
    monkeypatch.setenv("EVAL_INDEX_SNAPSHOT", "valid")
    runner.snapshot = RetrievalEvaluator(snapshot=snapshot).snapshot
    path.write_bytes(b'[{"query":"D"}]')
    with pytest.raises(RuntimeError, match="隔离"):
        runner.evaluate(str(path))
    assert not calls
    runner.dataset = "a"
    runner.manifest = dict(dataset="a", snapshot=snapshot, verified_ids={"0": ["1"]})
    assert runner._ranking_status({"query_id": 0, "expected_chunk_ids": ["1"]}, snapshot) == "unverified"


def test_trial_gold_default_snapshot(trial, monkeypatch):
    runner, path, calls = trial
    monkeypatch.setenv("EVAL_INDEX_SNAPSHOT", "快照-1")
    runner.snapshot = RetrievalEvaluator().snapshot
    path.write_bytes(b'[{"query":"D"}]')
    assert runner.evaluate(str(path))["snapshot"] == "快照-1"
    assert len(calls) == 2
