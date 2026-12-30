"""SPEC-144 · 接口矛盾的完整候选图和可见回执。"""
import json
from types import SimpleNamespace

import pytest

from knowledge.processor.query_process.agent.catalog import B1Catalog
from knowledge.processor.query_process.agent.service import DecisionService
from knowledge.processor.query_process.memory.contracts import Target, qualifies
from knowledge.test.query.agent_samples import SamplePlanner
from knowledge.test.query.decision_samples import DecisionLab
from knowledge.test.query.test_agent_tools import run
from knowledge.test.query.test_context_byte_coverage import encoded


class Writer:
    def __init__(self):
        self.payloads = []

    def invoke(self, messages):
        data = json.loads(messages[-1].content)
        self.payloads.append(data)
        draft = {"conclusion": "conflict", "claims": []}
        for goal in data["goals"]:
            refs = [c["ref"] for c in data["evidence"] if c["goal"] == goal["key"]]
            status = "conflict" if goal["item"] == "A1" else "supports"
            draft["claims"].append(dict(target=goal, status=status, refs=refs))
        return SimpleNamespace(content=json.dumps(draft), response_metadata={"finish_reason": "stop"})


@pytest.mark.parametrize("reverse", [True, False])
@pytest.mark.parametrize("use_writer", [True, False])
@pytest.mark.parametrize("pair", [True, False])
@pytest.mark.parametrize("extra", ["A1 有两个 HDMI 接口。", "A1 有一个 USB-A 接口。"])
def test_conflict_when_both_fit(isolated, monkeypatch, reverse, use_writer, pair, extra):
    """SC-464 / TEST-464 · 只有两条不同清单都可见才发布冲突，不能带出被省略的来源。"""
    one = "A1 有1个 HDMI 接口。"
    second = "B2 有两个 DP 接口。"
    texts = {"A1": [one, one + "\n附录。", extra], "B2": [second]}
    lab = DecisionLab(lambda name, channel: texts[name][::-1] if reverse else texts[name])
    lab.install(monkeypatch)
    book = B1Catalog(interfaces=("A1", "B2"))
    intent = book.resolve("对比 A1 和 B2 的接口" if pair else "A1 有哪些接口？")
    writer = Writer() if use_writer else None

    def request(allowance, client=None):
        service = DecisionService(run(), SamplePlanner(), writer=client, collect_origins=True, allowance=allowance)
        out = service.respond(intent)
        assert not out.eligible and out.attempts == (2 if pair else 1)
        assert not qualifies(Target(kind="single", item="A1"), out, explicit=True)
        return out

    all_rows = request(8192)
    assert all_rows.code == "conflict" and len(all_rows.citations) == 3 + int(pair)
    expected = {one, extra} | ({second} if pair else set())
    assert {c.text for c in all_rows.citations} == expected
    limit = sum(min(len(encoded([c.public()])) for c in all_rows.citations if c.text == text) for text in expected)
    if not pair and extra == "A1 有两个 HDMI 接口。":
        assert limit == 572
    out = request(limit, writer)
    assert out.code == "conflict" and "资料冲突" in out.text
    assert len(out.citations) == len(out.citation_origins) == out.text.count(" · 原片 ") == len(expected)
    assert {c.text for c in out.citations} == expected
    ids = {c.chunk_id for c in out.citations}
    assert {o.chunk_id for o in out.citation_origins} == ids
    for c in all_rows.citations:
        assert (c.chunk_id in out.text) == (c.chunk_id in ids)

    short = request(limit - 1, writer)
    assert short.code == "unknown" and not short.citations and not short.citation_origins
    assert "原片" not in short.text
    if writer:
        data, = writer.payloads
        assert data["revision"] == 0 and data["evidence"] == [c.public() for c in out.citations]
        assert len(encoded(data["evidence"])) == limit
    assert lab.calls["embedding"] == 3 * (1 + int(pair))
