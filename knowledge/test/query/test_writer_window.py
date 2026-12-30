"""使用真实规划、窗口和核验，写作替身只能看到实际发送的消息。"""
import json
from itertools import count
from types import SimpleNamespace

import pytest

from knowledge.processor.query_process.agent.context import Budget
from knowledge.processor.query_process.agent.service import DecisionService
from knowledge.test.query.agent_samples import SamplePlanner
from knowledge.test.query.decision_samples import DecisionLab, chain, chapters, resolve_decision
from knowledge.test.query.test_agent_tools import run


class Writer:
    def __init__(self):
        self.payloads, self.costs = [], []

    def invoke(self, messages):
        self.costs.append(128 + 2048 + sum(len(m.content.encode("utf-8")) for m in messages))
        data = json.loads(messages[-1].content)
        self.payloads.append(data)
        claims = []
        for g in data["goals"]:
            clips = [c for c in data["evidence"] if c["goal"] == g["key"]]
            directions = {c["polarity"] for c in clips}
            status = "conflict" if len(directions) == 2 else next(iter(directions), "omitted")
            claims.append(dict(target=g, status=status, refs=[c["ref"] for c in clips]))
        states = {c["status"] for c in claims}
        code = ("no" if "refutes" in states else "conflict" if "conflict" in states else
                "facts" if len(claims) == 1 else "yes")
        return SimpleNamespace(content=json.dumps(dict(conclusion=code, claims=claims),
                                                  ensure_ascii=False),
                               response_metadata={"finish_reason": "stop"})


@pytest.fixture
def lab(isolated, monkeypatch):
    instance = DecisionLab()
    instance.install(monkeypatch)
    # 不同原片陈述同一事实。固定 ID 位数，便于从实际写作消息构造边界。
    ids = count(9100000000000000)
    original = instance.entry

    def entry(item, text):
        return dict(original(item, text), chunk_id=next(ids))

    monkeypatch.setattr(instance, "entry", entry)
    return instance


def ask(intent, **kwargs):
    writer, budget = Writer(), Budget(**kwargs)
    outcome = DecisionService(run(), SamplePlanner(), writer=writer, budget=budget).respond(intent)
    return outcome, writer, budget


@pytest.mark.parametrize("field", ["window", "total"])
@pytest.mark.parametrize("limit", [4500, 5500])
def test_writer_window_dense(lab, field, limit):
    """TEST-165 / SC-165 完整请求放不下全部同向来源时保留可装入的最大子集。"""
    lab.catalog = lambda name, channel: chapters(name, channel) * 8
    out, writer, budget = ask(resolve_decision("A1 有哪些接口？"), **{field: limit})
    assert out.code == "facts" and out.eligible
    assert len(writer.costs) == budget.total_calls == 1
    sent = writer.payloads[0]["evidence"]
    assert 0 < len(sent) < 7 and {c["ref"] for c in sent} == {c.ref for c in out.citations}
    assert out.text.count("原片") == len(sent)
    per_clip = len(json.dumps(sent[0], ensure_ascii=False).encode()) + 2
    assert budget.total_used == writer.costs[0] <= limit < writer.costs[0] + per_clip


@pytest.mark.parametrize("field", ["window", "total"])
@pytest.mark.parametrize("delta", [-1, 0, 1])
def test_writer_window_byte(lab, field, delta):
    """TEST-165 / SC-165 单个原片装入的精确字节边界，不能借用窗口以外的来源。"""
    intent = resolve_decision("A1 有哪些接口？")
    base, first, _ = ask(intent)
    assert base.code == "facts" and len(first.costs) == 1
    limit = first.costs[0] + delta
    lab.catalog = lambda name, channel: chapters(name, channel) * 8
    out, writer, budget = ask(intent, **{field: limit})
    assert sum(writer.costs) == budget.total_used <= limit
    if delta < 0:
        assert out.code == "unknown" and not out.eligible and not out.citations
        assert not writer.payloads and not budget.total_calls
    else:
        assert out.code == "facts" and out.eligible and len(out.citations) == 1
        assert writer.costs == first.costs and budget.total_calls == 1


@pytest.mark.parametrize("field", ["window", "total"])
@pytest.mark.parametrize("dock", ["D1", "D2", "D5"])
def test_writer_window_dock(lab, field, dock):
    """TEST-165 / SC-165 实际扣除规划开销，唯一独立反证可否决，残缺的肯定和半侧冲突不得发布。"""
    intent = chain(dock)
    full, first, original = ask(intent)
    assert full.code == {"D1": "no", "D2": "yes", "D5": "conflict"}[dock]
    cost, = first.costs
    payload = first.payloads[0]["evidence"]
    full_size = len(json.dumps(payload, ensure_ascii=False).encode())
    one = max(len(json.dumps([c], ensure_ascii=False).encode()) for c in payload)
    initial = original.total_used - cost
    limit = cost - full_size + one + (initial if field == "total" else 0)
    out, writer, budget = ask(intent, **{field: limit})
    assert budget.total_used == initial + sum(writer.costs)
    assert (budget.total_used if field == "total" else max(writer.costs, default=0)) <= limit
    if dock == "D1":
        assert out.code == "no" and out.eligible
        clip, = out.citations
        assert clip.goal == "g2" and clip.polarity == "refutes" and "省略" in out.text
        assert out.text.count("原片") == 1 and writer.payloads[0]["evidence"] == [clip.public()]
    else:
        assert out.code == "unknown" and not out.eligible and not out.citations
        assert "原片" not in out.text and "不可行" not in out.text
        assert not writer.payloads and budget.total_calls == 1
