"""SC-381 / TEST-381 只选择本轮、当前型号和已经批准的补查渠道。"""
import pytest

from knowledge.processor.query_process.agent.service import DecisionService
from knowledge.test.query.agent_samples import SamplePlanner
from knowledge.test.query.decision_samples import DecisionLab, chain
from knowledge.test.query.test_agent_tools import run


def first(intent):
    return frozenset((1, name, "embedding") for name in intent.items)


@pytest.mark.parametrize("name,code,n", [
    ("D1", "no", 4), ("D2", "yes", 4), ("D3", "unknown", 3), ("D4", "no", 4), ("D5", "conflict", 5),
])
@pytest.mark.parametrize("tools", [("hyde",), ("kg",), (), ("hyde", "kg")])
def test_allowed_fallback_pair(isolated, monkeypatch, name, code, n, tools):
    lab = DecisionLab()
    lab.install(monkeypatch)
    intent = chain(name)
    grants = first(intent) | frozenset((2, name, k) for k in tools)
    owner = run(allowed_actions=grants, budget=6)
    service = DecisionService(owner, SamplePlanner(), collect_origins=True)
    needed = name in {"D3", "D4"}
    if needed and not tools:
        with pytest.raises(ValueError, match="^unauthorized_action$"):
            service.respond(intent)
        assert owner.remaining == 2 and lab.calls["embedding"] == 4
        assert lab.calls["kg_load"] == lab.calls["hyde"] == 0
        return
    result = service.respond(intent)
    assert result.code == code and result.eligible == (code in ("yes", "no"))
    assert len(result.citations) == len(result.citation_origins) == n
    assert result.attempts == 6 - owner.remaining == 4 + needed
    assert result.rounds == int(needed)
    assert lab.calls["embedding"] == 4
    assert lab.calls["hyde"] == int(needed and "hyde" in tools)
    assert lab.calls["kg_load"] == int(needed and "hyde" not in tools)
    extra = [(o.item, h.round, h.channel) for o in result.citation_origins for h in o.hits if h.round != 1]
    assert extra == ([("D4", 2, tools[0])] if name == "D4" else [])
    if name == "D4":
        assert "D4 在 1080p 75Hz 下不支持 HDMI 与 VGA 同时输出。" in result.text


# SC-382 / TEST-382 多个目标共用一次额度，不能部分执行未经完整批准的一批。
def delayed(name, channel):
    from knowledge.test.query.decision_samples import chapters

    wanted = {"D2": "hyde", "S1": "kg", "S2": "kg"}
    return [] if name in wanted and channel != wanted[name] else chapters(name, channel)


_SECOND = frozenset({(2, "D2", "kg"), (2, "S1", "kg"), (2, "S2", "hyde")})
_THIRD = frozenset({(3, "D2", "hyde"), (3, "S2", "kg")})


def mixed(monkeypatch, permissions, budget=9, mode="chain"):
    from knowledge.test.query.test_agent_loop import Replanner

    client = Replanner(mode)
    lab = DecisionLab(delayed)
    lab.install(monkeypatch)
    intent = chain("D2")
    owner = run(allowed_actions=first(intent) | permissions, budget=budget)
    events = []
    service = DecisionService(owner, client, collect_origins=True, progress=events.append)
    return service, client, lab, events


@pytest.mark.parametrize("budget", range(4, 13))
def test_mixed_budget(isolated, monkeypatch, budget):
    service, planner, lab, _ = mixed(monkeypatch, _SECOND | _THIRD, budget, "ok")
    out = service.respond(chain("D2"))
    assert out.attempts == min(budget, 9)
    assert service.run.remaining == budget - out.attempts
    assert lab.calls["embedding"] == 4 and lab.calls["hyde"] == int(budget >= 7) + int(budget >= 8)
    assert out.code == ("yes" if budget >= 9 else "unknown")
    assert len(planner.payloads) == int(budget >= 8)
    if planner.payloads:
        expected = [("g2", "hyde"), ("g4", "kg")][:budget - 7]
        assert [(s["goal"], s["tool"]) for s in planner.payloads[0]["allowed"]] == expected
    if budget >= 9:
        assert {(o.item, h.round, h.channel) for o in out.citation_origins for h in o.hits} == {
            ("H1", 1, "embedding"), ("S1", 2, "kg"), ("D2", 3, "hyde"), ("S2", 3, "kg")}


@pytest.mark.parametrize("omitted", sorted(_SECOND | _THIRD))
def test_denial_is_batch_wide_and_precedes_replan(isolated, monkeypatch, omitted):
    service, planner, lab, events = mixed(monkeypatch, (_SECOND | _THIRD) - {omitted})
    with pytest.raises(ValueError, match="^unauthorized_action$"):
        service.respond(chain("D2"))
    completed = omitted[0] - 2
    assert service.run.remaining == 5 - 3 * completed
    assert lab.calls["embedding"] == 4 and lab.calls["hyde"] == completed
    assert lab.calls["kg_model"] == 2 * completed
    assert not planner.payloads and "重排剩余任务" not in events
    assert "答案已核验" not in events and "定向补查 2" not in events


def test_cutoff_does_not_require_unselected_permissions(isolated, monkeypatch):
    service, planner, lab, _ = mixed(monkeypatch, frozenset({(2, "D2", "kg")}), budget=5)
    result = service.respond(chain("D2"))
    assert result.reason == "no_progress" and result.attempts == 5
    assert lab.calls["kg_model"] == 1 and not planner.payloads


@pytest.mark.parametrize("mode", ["chain", "cycle", "covered", "web", "overflow", "cancel"])
def test_only_approved_delta(isolated, monkeypatch, mode):
    service, planner, lab, events = mixed(monkeypatch, _SECOND | _THIRD, mode=mode)
    if mode == "cancel":
        planner.hook = service.run.cancelled.set
        with pytest.raises(ValueError, match="cancelled"):
            service.respond(chain("D2"))
    else:
        out = service.respond(chain("D2"))
        assert out.reason == ("yes" if mode == "chain" else "replan_rejected")
    assert len(planner.payloads) == 1
    assert [(s["goal"], s["tool"]) for s in planner.payloads[0]["allowed"]] == [("g2", "hyde"), ("g4", "kg")]
    assert lab.calls["kg_model"] == 2 + int(mode == "chain")
    assert lab.calls["hyde"] == 1 + int(mode == "chain")
    assert ("定向补查 2" in events) == (mode == "chain")


@pytest.mark.parametrize("turn", [2, 3])
@pytest.mark.parametrize("remaining", range(5))
def test_every_permission_combination(turn, remaining):
    """TEST-382 / SC-382 穷举四项目标的两条候选渠道，并在错误轮次给出相反权限。"""
    from itertools import product
    from knowledge.processor.query_process.agent.controller import choose
    from knowledge.processor.query_process.agent.grading import Grade
    from knowledge.processor.query_process.agent.planning import Plan, Step
    from knowledge.test.query.test_evidence_pool import result

    goals = chain("D2").goals
    grades = tuple(Grade(goal=g) for g in goals)
    plan = Plan(version=1, steps=tuple(Step(key=g.key, goal=g.key) for g in goals))
    attempts = tuple(result("embedding", task=g.key).attempt for g in goals)
    options = ((), ("hyde",), ("kg",), ("hyde", "kg"))
    for masks in product(options, repeat=4):
        grants = {(turn if t in mask else 5-turn, g.item, t)
                  for g, mask in zip(goals, masks, strict=True) for t in ("hyde", "kg")}
        kwargs = dict(used_rounds=turn-2, remaining=remaining,
                      permits=lambda r, item, tool: (r, item, tool) in grants)
        if not all(masks[:remaining]):
            with pytest.raises(ValueError, match="^unauthorized_action$"):
                choose(grades, plan, attempts, **kwargs)
            continue
        picked = choose(grades, plan, attempts, **kwargs)
        assert picked.reason == ("budget" if not remaining else "retrieve" if turn == 2 else "replan")
        assert [(s.key, s.goal, s.tool) for s in picked.steps] == [
            (g.key, g.key, masks[i][0]) for i, g in enumerate(goals[:remaining])]
