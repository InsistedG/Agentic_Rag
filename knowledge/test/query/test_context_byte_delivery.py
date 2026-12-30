"""SC-386 / TEST-386 通过真实候选图核对四项目标的写作输入和最终出处。"""
import json
from types import SimpleNamespace

import pytest

from knowledge.processor.query_process.agent.context import Budget
from knowledge.processor.query_process.agent.service import DecisionService
from knowledge.test.query.agent_samples import SamplePlanner
from knowledge.test.query.decision_samples import DecisionLab, chain, chapters
from knowledge.test.query.test_agent_tools import run
from knowledge.test.query.test_context_byte_coverage import encoded


class Writer:
    def __init__(self):
        self.messages = []

    def invoke(self, messages):
        self.messages.append(messages)
        payload = json.loads(messages[-1].content)
        answer = {"conclusion": "yes", "claims": [
            dict(target=goal, status="supports",
                 refs=[e["ref"] for e in payload["evidence"] if e["goal"] == goal["key"]])
            for goal in payload["goals"]]}
        return SimpleNamespace(content=json.dumps(answer, ensure_ascii=False), response_metadata={"finish_reason": "stop"})


def scenario(monkeypatch, reverse, prefix):
    def duplicated(name, channel):
        lines = chapters(name, channel)
        if name == "D2":
            lines.append("附录。" * prefix + lines[0])
        return lines[::-1] if reverse else lines

    lab = DecisionLab(duplicated)
    lab.install(monkeypatch)
    return lab


@pytest.mark.parametrize("prefix", [6, 73, 127])
@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("use_writer", [False, True])
def test_required_coverage_and_delivery(isolated, monkeypatch, prefix, reverse, use_writer):
    lab = scenario(monkeypatch, reverse, prefix)
    writer = Writer() if use_writer else None
    full = DecisionService(run(), SamplePlanner(), collect_origins=True).respond(chain("D2"))
    assert len(full.citations) == 5 and full.code == "yes"
    limit = sum(min(len(encoded([c.public()])) for c in full.citations if c.goal == g.key)
                for g in chain("D2").goals)
    service = DecisionService(run(), SamplePlanner(), writer=writer, collect_origins=True, allowance=limit)
    result = service.respond(chain("D2"))
    assert result.code == "yes" and result.eligible and result.attempts == 4
    assert {c.goal for c in result.citations} == {"g1", "g2", "g3", "g4"}
    assert all(c.start == 0 and c.chunk_id in result.text for c in result.citations)
    assert len(result.citations) == len(result.citation_origins) == 4
    assert {c.chunk_id for c in result.citations} == {o.chunk_id for o in result.citation_origins}
    assert "附录" not in result.text and result.text.count(" · 原片 ") == 4
    if writer:
        messages, = writer.messages
        payload = json.loads(messages[-1].content)
        assert payload["evidence"] == [c.public() for c in result.citations]
        assert len(encoded(payload["evidence"])) == limit
        assert payload["revision"] == 0 and service.budget.calls == 2
    short = DecisionService(run(), SamplePlanner(), writer=writer, collect_origins=True, allowance=limit-1)
    denied = short.respond(chain("D2"))
    assert denied.code == "unknown" and not denied.eligible
    assert not denied.citations and not denied.citation_origins and "原片" not in denied.text
    if writer:
        assert len(writer.messages) == 1 and short.budget.calls == 1
    assert lab.calls["embedding"] == 12 and not lab.calls["hyde"]


def test_writer_budget_includes_schema_and_response(isolated, monkeypatch):
    scenario(monkeypatch, True, 73)
    reference = Writer()
    sample = DecisionService(run(), SamplePlanner(), writer=reference, allowance=1222).respond(chain("D2"))
    assert sample.code == "yes"
    messages, = reference.messages
    limit = sum(len(m.content.encode("utf8")) for m in messages) + 128 + 2048
    for window in (limit, limit - 1):
        writer = Writer()
        budget = Budget(window=window)
        service = DecisionService(run(), SamplePlanner(), writer=writer, budget=budget)
        result = service.respond(chain("D2"))
        if window == limit:
            assert result.code == "yes" and len(writer.messages) == 1
            assert sum(len(m.content.encode("utf8")) for m in writer.messages[0]) + 128 + 2048 == window
        else:
            assert result.code == "unknown" and not writer.messages and not result.citations
