"""仅限已冻结的开发题和断网夹具，模型客户端全部使用本地替身。"""
from pathlib import Path
import json

import pytest

from knowledge.evaluation.agent_benchmark import Execution, benchmark, freeze

DATA = Path(__file__).parents[2] / "evaluation/data"


def test_benchmark_freeze_inventory(isolated):
    """TEST-125 / SC-125 样本、会话与精确重复分列，不返回原始问题。"""
    info = freeze()
    assert info["split"] == "development"
    assert (info["mixed"], info["routes"], info["decisions"], info["scripts"]) == (25, 32, 12, 16)
    assert (info["turns"], info["positions"], info["unique"]) == (45, 89, 54)
    assert info["overlap"] == {"routes_decisions": 2, "routes_memory": 2, "decisions_memory": 8}
    assert info["groups"] == {"B1": 8, "control": 4}
    assert len(info["fingerprints"]) == 4 and all(len(v) == 64 for v in info["fingerprints"].values())
    assert "question" not in json.dumps(info)


@pytest.mark.parametrize("name", ["agent_routes", "testset_mixed", "decision_cases", "memory_cases"])
def test_benchmark_freeze_modified(isolated, monkeypatch, name):
    """TEST-125 / SC-125 保持记录数不变的重复或换标也会拒绝，不修改原题。"""
    read = Path.read_bytes
    path = DATA / (name + ".json")
    rows = json.loads(read(path))
    rows[1] = rows[0]
    modified = json.dumps(rows).encode()
    monkeypatch.setattr(Path, "read_bytes", lambda p: modified if p == path else read(p))
    with pytest.raises(ValueError, match="fingerprint"):
        freeze()


@pytest.mark.parametrize("split", ["holdout", "test", None, True])
def test_benchmark_freeze_development(isolated, split):
    """TEST-125 / SC-125 不能通过换标签把使用过的开发题声明为保留集。"""
    with pytest.raises(ValueError, match="development"):
        freeze(split=split)


def _executor(monkeypatch):
    from knowledge.processor.query_process.agent.service import DecisionService
    from knowledge.test.query.agent_samples import SamplePlanner
    from knowledge.test.query.decision_samples import DecisionLab, resolve_decision
    from knowledge.test.query.test_agent_tools import run

    class Capture(DecisionLab):
        def entry(self, name, text):
            entry = super().entry(name, text)
            with self.lock:
                self.retrieved.add((entry["item_name"], str(entry["chunk_id"]), entry["content"]))
            return entry

    class Planner(SamplePlanner):
        def __init__(self, lab):
            self.lab = lab

        def invoke(self, messages):
            self.lab.count("planner")
            return super().invoke(messages)

    def execute(question, limit):
        with monkeypatch.context() as patch:
            lab = Capture()
            lab.retrieved = set()
            lab.install(patch)
            service = DecisionService(run(), Planner(lab), rounds=limit)
            result = service.respond(resolve_decision(question))
            return Execution(result, service.run.request.run_ref, lab.retrieved, lab.calls,
                             service.budget.calls, service.budget.used)

    # 在计时之外完成依赖的首次导入，不预跑任何评测题。
    with monkeypatch.context() as patch:
        DecisionLab().install(patch)
    return execute


def replay(monkeypatch):
    return benchmark(_executor(monkeypatch))


def test_benchmark_pairs_matrix(isolated, monkeypatch):
    """TEST-126 / SC-126 三档轮换，预期故障也进入分母，按最终标签和有效证据分别检查。"""
    from knowledge.evaluation.agent_benchmark import expected_usage

    rows = replay(monkeypatch)
    assert len(rows) == len({(r["case"], r["limit"]) for r in rows}) == 36
    cases = json.loads((DATA / "decision_cases.json").read_bytes())
    for index, case in enumerate(cases):
        group = [r for r in rows if r["case"] == case["id"]]
        assert [r["limit"] for r in group] == [(index + i) % 3 for i in range(3)]
        for r in group:
            assert r["group"] == ("control" if r["case"] in {"I01", "E01", "E02", "S01"} else "B1")
            assert r["expected"] == case["expected"]
            assert r["action"] == case["expected" if r["limit"] else "once"]
            assert r["matched"] is (r["action"] == case["expected"])
            assert r["verified"] is True
            assert r["eligible"] is (r["action"] in {"yes", "no", "facts"})
            assert r["missing"] == ("service_failure" if r["case"] == "E01" else None)
            assert 0 <= r["rounds"] <= r["limit"]
            assert r["tools"] == r["embedding"] + r["hyde"] <= 12
            assert 0 <= r["calls"] <= 16 and r["elapsed_ms"] >= 0
            assert r["tokens"] is None and r["cost"] is None
            for name, value in expected_usage(r["case"], r["limit"]).items():
                assert r[name] == value
    for limit in range(3):
        part = [r for r in rows if r["limit"] == limit]
        assert sum(r["tools"] for r in part) == (36 if limit else 29)
        assert sum(r["calls"] for r in part) == 7
        assert sum(len(r["sources"]) for r in part) == (23 if limit else 22)
    raw = json.dumps(rows, ensure_ascii=False)
    assert not any(s in raw for s in ("原片", "1080p", "SYNTHETIC_PRIVATE", "接口", "question"))
    assert not any(c.isdigit() for r in rows for c in r["sources"])
    print("AGENT_PAIRS", raw)


def test_benchmark_freeze_gate(isolated):
    """TEST-125 / SC-125 门槛独立载入单轮和最终标签，给出排序稳定的原片别名。"""
    from knowledge.evaluation import agent_benchmark as api

    assert api.expected_actions(0)["D04"] == "unknown"
    assert api.expected_actions(1)["D04"] == api.expected_actions()["D04"] == "no"
    assert api.expected_sources("D04", 0) == ["slot1_supports", "slot3_supports", "slot4_supports"]
    assert api.expected_sources("D04", 1) == api.expected_sources("D01", 2)
    assert api.expected_sources("V01", 2) == []
    assert len(api.expected_sources("D05", 2)) == 5
    for invalid in (True, -1, 3, 0.0):
        with pytest.raises(ValueError):
            api.expected_actions(invalid)
        with pytest.raises(ValueError):
            api.expected_sources("D04", invalid)
        with pytest.raises(ValueError):
            api.expected_usage("D04", invalid)
    with pytest.raises(ValueError):
        api.expected_sources("OTHER", 0)
    with pytest.raises(ValueError):
        api.expected_usage("OTHER", 1)
    assert api.expected_usage("D04", 0)["stop"] == "round_limit"
    assert api.expected_usage("D04", 2)["stop"] == "no"
    assert api.expected_usage("V01", 2)["stop"] == "no_progress"


def test_benchmark_pairs_errors(isolated):
    """TEST-126 / SC-126 整批发生异常也不能删题、报零次工具或带出异常内容。"""
    def unavailable(question, limit):
        raise TimeoutError("PRIVATE_BACKEND")

    rows = benchmark(unavailable)
    assert len(rows) == 36
    assert all(r["missing"] == "execution_error" and r["tools"] is None and
               r["calls"] is None and not r["verified"] and not r["matched"] for r in rows)
    assert "PRIVATE_BACKEND" not in json.dumps(rows)


def test_benchmark_pairs_tamper(isolated, monkeypatch):
    """TEST-126 / SC-126 交换归属、极性、条件、可见原片或尝试次数，即便标签相符也要拒绝。"""
    from dataclasses import replace

    real = _executor(monkeypatch)
    changes = [
        {"chunk_id": "9007199254740992"}, {"digest": "0" * 64}, {"goal": "other"},
        {"start": 1}, {"key": "[]"}, {"text": "PRIVATE_SOURCE"}, {"polarity": "refutes"},
    ]
    seen = 0

    def alter(question, limit):
        nonlocal seen
        observed = real(question, limit)
        result = observed.outcome
        if not result.citations:
            return observed
        seen += 1
        clips = result.citations
        if changes:
            clips = (clips[0].model_copy(update=changes.pop()), *clips[1:])
            result = replace(result, citations=clips)
        elif seen == 8:
            result = replace(result, text=result.text + "\n\nPRIVATE_DRAFT")
        elif seen == 9:
            result = replace(result, citations=(*clips, clips[0]))
        elif seen == 10:
            return replace(observed, retrieved=set())
        elif seen == 11:
            result = replace(result, attempts=0)
        elif seen == 12:
            result = replace(result, rounds=3)
        elif seen == 13:
            result = replace(result, code="PRIVATE_LABEL")
        elif seen == 14:
            result = replace(result, eligible=True)
        elif seen == 15:
            observed.clients["rerank"] = "PRIVATE_COUNTER"
        elif seen == 16:
            observed.clients["web"] = 1
        elif seen in (17, 18):
            patch = {"semantic": True} if seen == 17 else {"start": False}
            result = replace(result, citations=(clips[0].model_copy(update=patch), *clips[1:]))
        elif seen == 19:
            observed.clients["hyde_model"] += 1
        elif seen == 20:
            result = replace(result, rounds=1)
        else:
            return observed
        return replace(observed, outcome=result)

    rows = benchmark(alter)
    assert len(rows) == 36
    failed = [r for r in rows if not r["verified"]]
    assert len(failed) == 20 and all(r["missing"] == "invalid_result" for r in failed)
    assert "PRIVATE" not in json.dumps(rows)


def test_benchmark_pairs_rejected_stops(isolated, monkeypatch):
    """TEST-126 / SC-126 缺失调用且全部误报计划拒绝时，每一个位置都应被拦截。"""
    from dataclasses import replace
    real = _executor(monkeypatch)

    def corrupt(question, limit):
        observed = real(question, limit)
        observed.clients.pop("encode", None)
        observed.clients.pop("rerank", None)
        return replace(observed, outcome=replace(observed.outcome, reason="plan_rejected"))

    rows = benchmark(corrupt)
    assert len(rows) == 36 and sum(r["verified"] for r in rows) == 0
    assert all(r["missing"] == "invalid_result" for r in rows)


def test_benchmark_pairs_bad_receipts(isolated):
    """TEST-126 / SC-126 读取单条回执属性出现异常时保留全批，并屏蔽错误明细。"""
    class Broken:
        @property
        def outcome(self):
            raise RuntimeError("PRIVATE_RECEIPT")

    rows = benchmark(lambda question, limit: Broken())
    assert len(rows) == 36
    assert all(r["missing"] == "invalid_result" and not r["verified"] for r in rows)
    assert "PRIVATE" not in json.dumps(rows)


def test_benchmark_pairs_accounting(isolated, monkeypatch):
    """TEST-126 / SC-126 每次仅篡改单个计数，覆盖首轮、补查、编码、重排、规划及停止原因。"""
    from dataclasses import replace
    real = _executor(monkeypatch)
    clients = ["embedding", "hyde", "hyde_model", "rerank", "encode", "planner"]
    seen = 0

    def corrupt(question, limit):
        nonlocal seen
        observed = real(question, limit)
        seen += 1
        if seen <= len(clients):
            observed.clients[clients[seen - 1]] += 1
        elif seen == 7:
            return replace(observed, calls=0)
        elif seen == 8:
            return replace(observed, units=0)
        elif seen == 9:
            return replace(observed, outcome=replace(observed.outcome, reason="PRIVATE_STOP"))
        elif seen == 10:
            return replace(observed, outcome=replace(observed.outcome, reason="failed"))
        elif seen == 11:
            observed.clients["embedding"] -= 1
            return replace(observed, outcome=replace(observed.outcome, attempts=observed.outcome.attempts - 1))
        return observed

    rows = benchmark(corrupt)
    assert [i for i, row in enumerate(rows) if not row["verified"]] == list(range(11))
    assert "PRIVATE" not in json.dumps(rows)
    assert rows[8]["stop"] is None
