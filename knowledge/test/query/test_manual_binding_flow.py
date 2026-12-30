"""TEST-242 / SC-242 通过真实决策图和原片反查，验证每个目标的手册版本绑定。"""
import json

import pytest

from knowledge.processor.query_process.agent.graph import RerankNode
from knowledge.processor.query_process.agent.service import DecisionService
from knowledge.processor.query_process.config import get_config
from knowledge.test.query.agent_samples import SamplePlanner
from knowledge.test.query.decision_samples import DecisionLab, chain, chapters, resolve_decision
from knowledge.test.query.memory_samples import preview_chapters, resolve_preview
from knowledge.test.query.test_agent_tools import run


ONE, TWO = "edition-1", "edition-2"
SINGLE = "A1 有哪些接口？"
DUAL = "H1 通过 D2 同时连接 S5 和 S6，1080p 75Hz 可行吗？"


def _doc(item, text, version="", *, cid=None, snapshot="v3"):
    doc = DecisionLab.entry(item, text)
    return dict(doc, version=version, snapshot=snapshot, chunk_id=doc["chunk_id"] if cid is None else cid)


@pytest.fixture
def books(isolated, monkeypatch):
    """用合成手册替换客户端，仍经由执行器、节点、证据池、重排和控制器。"""
    table, seen = {}, []
    lab = DecisionLab(lambda item, channel: table.get((item, channel), []))
    lab.install(monkeypatch)
    monkeypatch.setattr(lab, "entry", lambda item, doc: doc.copy())
    rank = RerankNode.rank_task

    def observe(self, query, rows):
        seen.extend((row["item_name"], row["snapshot"], row.get("version", ""), row["chunk_id"])
                    for row in rows)
        return rank(self, query, rows)

    monkeypatch.setattr(RerankNode, "rank_task", observe)
    return table, seen


@pytest.mark.parametrize("binding,expected", [
    (None, ""), ({}, ""), ({"B2": TWO}, ""), ({"A1": ONE}, ONE), ({"A1": TWO}, TWO),
])
@pytest.mark.parametrize("origins", [True, False])
def test_manual_binding_flow_same_number(books, monkeypatch, binding, expected, origins):
    table, seen = books
    monkeypatch.setattr(get_config(), "rrf_max_results", 1)
    texts = {"": "A1 有一个 USB-A 接口。", ONE: "A1 有两个 HDMI 接口。", TWO: "A1 有三个 DP 接口。"}
    records = [_doc("A1", text, version, cid=101) for version, text in texts.items()]
    records.insert(0, _doc("A1", "A1 有五个 VGA 接口。", expected, cid=101, snapshot="older"))
    table["A1", "embedding"] = records
    svc = DecisionService(run(manual_versions=binding), SamplePlanner(), collect_origins=origins)
    out = svc.respond(resolve_decision(SINGLE))
    assert seen == [("A1", "v3", expected, "101")]
    assert (out.code, out.eligible, out.attempts, out.rounds) == ("facts", True, 1, 0)
    clip, = out.citations
    assert json.loads(clip.key)[2:] == ["v3", expected, "101"]
    assert clip.text == texts[expected] and clip.text in out.text
    assert all(v not in out.text for v in (ONE, TWO, "older", "五个 VGA"))
    assert [o.model_dump(mode="json") for o in out.citation_origins] == ([
        {"item": "A1", "chunk_id": "101", "hits": [{"channel": "embedding", "round": 1}]}
    ] if origins else [])


@pytest.mark.parametrize("version,snapshot", [("", "v3"), (TWO, "v3"), (ONE.upper(), "v3"), (ONE, "v2")])
def test_manual_binding_flow_no_fallback(books, version, snapshot):
    table, seen = books
    for channel in ("embedding", "hyde"):
        table["A1", channel] = [_doc("A1", "A1 有两个 USB-A 接口。", version, snapshot=snapshot)]
    service = DecisionService(run(manual_versions={"A1": ONE}), SamplePlanner(), collect_origins=True)
    out = service.respond(resolve_decision(SINGLE))
    assert not seen and not out.citations and not out.citation_origins
    assert (out.code, out.eligible, out.attempts, out.rounds) == ("unknown", False, 2, 1)


@pytest.mark.parametrize("outcome", ["yes", "no", "conflict", "failed"])
def test_manual_binding_flow_current_conflict(books, outcome):
    table, seen = books
    for item in ("H1", "S1", "S2"):
        table[item, "embedding"] = [_doc(item, chapters(item, "embedding")[0])]
    yes = chapters("D2", "embedding")[0]
    no = yes.replace("支持", "不支持")
    current = {"yes": [yes], "no": [no], "conflict": [yes, no], "failed": [yes, no]}[outcome]
    table["D2", "embedding"] = [
        _doc("D2", no if outcome == "yes" else yes, TWO, cid=10),
        *[_doc("D2", text, ONE, cid=10 if outcome == "failed" else 10 + i)
          for i, text in enumerate(current)],
    ]
    svc = DecisionService(run(manual_versions={"D2": ONE}), SamplePlanner(), collect_origins=True)
    out = svc.respond(chain("D2"))
    assert (out.code, out.attempts, out.rounds) == (outcome, 4, 0)
    assert out.eligible == (outcome in ("yes", "no"))
    assert all(version == (ONE if item == "D2" else "") for item, _, version, _ in seen)
    if outcome == "failed":
        assert not out.citations and not out.citation_origins
        assert not any(item == "D2" for item, *_ in seen)
    else:
        assert {c.text for c in out.citations if c.goal == "g2"} == set(current)
        assert {o.chunk_id for o in out.citation_origins if o.item == "D2"} == {
            str(10 + i) for i in range(len(current))}


@pytest.mark.parametrize("later", [ONE, TWO, ""])
def test_manual_binding_flow_replan(books, later):
    table, seen = books
    versions = {"S5": TWO, "S6": ONE}
    for item, channel in [("H1", "embedding"), ("D2", "embedding"), ("S5", "hyde"), ("S6", "kg")]:
        text, = preview_chapters(item, channel)
        table[item, channel] = [_doc(item, text, later if item == "S6" else versions.get(item, ""))]
    # 首轮抛出同号、不同版本的明确反证，不能从补查的合法命中反推首轮同样适用。
    for item, valid_channel in [("S5", "hyde"), ("S6", "kg")]:
        correct, = table[item, valid_channel]
        table[item, "embedding"] = [dict(correct, version="old",
                                        content=correct["content"].replace("支持", "不支持"))]
    steps = []

    def progress(label):
        steps.append(label)
        if label == "定向补查 1":
            versions["S6"] = TWO

    service = DecisionService(run(manual_versions=versions), SamplePlanner(),
                              progress=progress, collect_origins=True)
    out = service.respond(resolve_preview(DUAL))
    assert (out.rounds, out.attempts) == (2, 7)
    assert "重排剩余任务" in steps and "定向补查 2" in steps
    assert out.code == ("yes" if later == ONE else "unknown")
    assert out.eligible == (later == ONE)
    expected = {"H1": ("embedding", 1), "D2": ("embedding", 1), "S5": ("hyde", 2)}
    if later == ONE:
        expected["S6"] = ("kg", 3)
    actual = {o.item: [(h.channel, h.round) for h in o.hits] for o in out.citation_origins}
    assert actual == {item: [hit] for item, hit in expected.items()}
    assert {o.chunk_id for o in out.citation_origins} == {c.chunk_id for c in out.citations}
    assert {(item, version) for item, _, version, _ in seen} == {
        (item, {"S5": TWO, "S6": ONE}.get(item, "")) for item in expected}
    assert not any(tag in out.text for tag in ("不支持", ONE, TWO, "old"))


@pytest.mark.parametrize("snapshot,version", [("older", ONE), ("v3", TWO)])
def test_manual_binding_flow_other_edition_corrupt(books, snapshot, version):
    """TEST-242 / SC-242 保留 SC-140 对同一目标的完整性故障保护，另版本身同键异文也不放行。"""
    table, seen = books
    table["A1", "embedding"] = [
        _doc("A1", "A1 有一个 VGA 接口。", ONE, cid=1),
        _doc("A1", "A1 有两个 DP 接口。", version, cid=2, snapshot=snapshot),
        _doc("A1", "A1 有三个 DP 接口。", version, cid=2, snapshot=snapshot),
    ]
    svc = DecisionService(run(manual_versions={"A1": ONE}), SamplePlanner(), collect_origins=True)
    out = svc.respond(resolve_decision(SINGLE))
    assert seen == [("A1", "v3", ONE, "1")]
    assert (out.code, out.eligible) == ("failed", False)
    assert not out.citations and not out.citation_origins and "DP" not in out.text
