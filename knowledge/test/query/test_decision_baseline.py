"""相同问题、相同合成快照和同一批客户端的配对回放。"""
from hashlib import sha256
import json
from pathlib import Path

from knowledge.processor.query_process.agent.graph import AgentGraph
from knowledge.processor.query_process.agent.model import StructuredModel
from knowledge.test.query.agent_samples import SampleLab, SamplePlanner, resolve
from knowledge.test.query.test_agent_tools import run

DATA = Path(__file__).parents[2] / "evaluation/data"
CASES = json.loads((DATA / "decision_cases.json").read_text(encoding="utf-8"))


def test_decision_baseline(isolated, monkeypatch):
    """TEST-086 / SC-086 旧影子图无答案，原始题集未被改写。"""
    for name, digest in [
        ("testset_mixed.json", "5c8a209659d015f0387dfa6d61489947eeea70e1bc2b55c135389276c975d23b"),
        ("agent_routes.json", "154b705eb4de45239cdcedfc55674650a0ebbbaa008b2980fa6608435f81af0e"),
    ]:
        assert sha256((DATA / name).read_bytes()).hexdigest() == digest
    assert len(CASES) == len({row["id"] for row in CASES}) == 12
    assert {c["expected"] for c in CASES} == {
        "yes", "no", "unknown", "conflict", "clarify", "direct", "failed", "facts"}
    lab = SampleLab()
    lab.install(monkeypatch)
    for row in CASES:
        result = AgentGraph(run(), StructuredModel(SamplePlanner())).invoke(resolve(row["question"]))
        assert "answer" not in result and "verdict" not in result
        assert not lab.calls["answer"]


def test_decision_pairs(isolated, monkeypatch):
    """TEST-099 / SC-099 配对回放。允许用 -s 输出脱敏逐例观测，不采集问题和答案。"""
    from time import perf_counter
    from knowledge.processor.query_process.agent.service import DecisionService
    from knowledge.test.query.decision_samples import DecisionLab, resolve_decision
    assert sha256((DATA / "decision_cases.json").read_bytes()).hexdigest() == (
        "c46d2f766562f299b510411f5dd8f60f0abca9d85b00663801b32dde88980cc0")
    records = []
    for index, case in enumerate(CASES):
        row = {"id": case["id"]}
        for name, rounds in [("once", 0), ("expected", 2)][::1 if index % 2 == 0 else -1]:
            with monkeypatch.context() as patch:
                lab = DecisionLab()
                lab.install(patch)
                start = perf_counter()
                service = DecisionService(run(), SamplePlanner(), rounds=rounds)
                result = service.respond(resolve_decision(case["question"]))
                duration = round((perf_counter() - start) * 1000, 2)
                assert result.code == case[name], (case["id"], name, result.code)
                assert result.eligible == (result.code in ("facts", "yes", "no"))
                assert result.attempts == lab.calls["embedding"] + lab.calls["hyde"]
                assert not lab.calls["kg_model"] and not lab.calls["answer"]
                assert all(c.text in result.text and c.chunk_id in result.text for c in result.citations)
                assert (result.code == "no") == ("不可行" in result.text)
                assert (result.code == "yes") == ("条件下可行" in result.text)
                row[name] = [result.code, result.attempts, len(result.citations),
                             service.budget.calls, duration]
        records.append(row)
    assert [row["id"] for row in records if row["once"][0] != row["expected"][0]] == ["D04"]
    print("DECISION_PAIRS", json.dumps(records))
