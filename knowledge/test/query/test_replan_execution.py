"""跨渠道补查使用原控制器、原节点和合成目录，不访问真实服务。"""
from collections import Counter

import pytest

from knowledge.processor.query_process.agent.context import Budget
from knowledge.processor.query_process.agent.service import DecisionService
from knowledge.processor.query_process.exceptions import QueryProcessError
from knowledge.test.query.decision_samples import DOCK_OPTIONS, DecisionLab
from knowledge.test.query.memory_samples import preview_chapters, resolve_preview
from knowledge.test.query.test_agent_loop import Replanner
from knowledge.test.query.test_agent_tools import run
from knowledge.test.query.test_memory_dialog import chat


QUESTION = "H1 通过 D2 同时连接 S5 和 S6，1080p 75Hz 可行吗？"


@pytest.fixture
def catalog(isolated, monkeypatch):
    lab = DecisionLab(preview_chapters)
    lab.install(monkeypatch)
    return lab


def test_replan_execution_path(catalog):
    """TEST-188 / SC-188 真实路由分三轮检索，增量模型只接收 S6 和获准的图谱动作。"""
    planner = Replanner("ok")
    service = DecisionService(run(), planner)
    intent = resolve_preview(QUESTION)
    trace = service.controller.invoke(intent)
    assert trace.stop == "yes" and trace.rounds == 2
    assert Counter((a.round, a.channel) for a in trace.attempts) == {
        (1, "embedding"): 4, (2, "hyde"): 2, (3, "kg"): 1,
    }
    assert len({a.run_ref for a in trace.attempts}) == 1
    assert len({(a.task, a.channel) for a in trace.attempts}) == 7
    assert trace.state["usage"]["attempts"] == 7 and service.run.remaining == 5
    assert [g.status for g in trace.grades] == ["supports"] * 4
    assert [g.goal.item for g in trace.grades] == ["H1", "D2", "S5", "S6"]
    assert catalog.calls["embedding"] == 4
    assert catalog.calls["hyde_model"] == catalog.calls["hyde"] == 2
    assert catalog.calls["kg_refs"] == catalog.calls["kg_load"] == 1
    plan, = planner.payloads
    assert plan["goals"] == [intent.goals[-1].model_dump()]
    allowed, = plan["allowed"]
    assert (allowed["key"], allowed["goal"], allowed["tool"]) == ("t3", intent.goals[-1].key, "kg")
    assert (trace.attempts[-1].task, trace.attempts[-1].round) == ("t3", 3)
    first, second = trace.state["increments"]
    assert set(first["rows"]) == {"t2", "t3"} and set(second["rows"]) == {"t3"}
    assert all(not row["extras"] for row in first["rows"].values())
    assert not catalog.calls["answer"]


@pytest.mark.parametrize("budget,rounds,count,stop", [
    (3, 2, 0, "plan_rejected"), (4, 2, 4, "budget"), (5, 2, 5, "budget"),
    (6, 2, 6, "budget"), (7, 2, 7, "yes"), (12, 0, 4, "round_limit"), (12, 1, 6, "round_limit"),
])
def test_replan_execution_limits(catalog, budget, rounds, count, stop):
    """TEST-188 / SC-188 不重置全局工具额度和补查上限，初始计划不足时零派发。"""
    planner = Replanner("ok")
    service = DecisionService(run(budget=budget), planner, rounds=rounds)
    result = service.respond(resolve_preview(QUESTION))
    assert result.reason == stop and result.attempts == count
    assert service.run.remaining == budget - count
    assert result.eligible is (stop == "yes")
    assert len(planner.payloads) == catalog.calls["kg_load"] == int(count == 7)
    assert catalog.calls["embedding"] + catalog.calls["hyde"] + catalog.calls["kg_model"] == count
    if count < 7:
        assert result.code == ("failed" if not count else "unknown")
        assert "S6 · 原片" not in result.text


@pytest.mark.parametrize("mode", [
    "cycle", "covered", "web", "hyde", "overflow", "length", "refusal", "timeout",
])
def test_replan_execution_rejected(catalog, mode):
    """TEST-188 / SC-188 循环、错目标、越权工具、非终态或模型故障均不得派发增量动作。"""
    class Planner(Replanner):
        def invoke(self, messages):
            reply = super().invoke(messages)
            if self.payloads:
                if mode == "length":
                    reply.response_metadata["finish_reason"] = "length"
                if mode == "refusal":
                    reply.additional_kwargs = {"refusal": "SYNTH_PRIVATE"}
                if mode == "timeout":
                    raise TimeoutError("SYNTH_PRIVATE")
            return reply

    planner, events = Planner(mode), []
    service = DecisionService(run(), planner, progress=events.append)
    out = service.respond(resolve_preview(QUESTION))
    assert out.code == "unknown" and out.reason == "replan_rejected"
    assert not out.eligible and out.attempts == 6 and out.rounds == 1
    assert len(planner.payloads) == 1 and service.run.remaining == 6
    assert "重排剩余任务" in events and "定向补查 2" not in events
    assert not catalog.calls["kg_model"] and not catalog.calls["kg_load"]
    assert "S6 · 原片" not in out.text and "SYNTH_PRIVATE" not in out.text


@pytest.mark.parametrize("fault", ["cancelled", "expired", "invalid_grant"])
def test_replan_execution_revoked(catalog, monkeypatch, fault):
    """TEST-188 / SC-188 增量模型返回前撤销、用尽时限或关闭图谱权限，禁止触及图谱客户端。"""
    now = 1.
    runner = run(clock=lambda: now)
    planner = Replanner("ok")
    registry = runner.authority.registry
    checked = []

    def deny(call):
        checked.append((call.channel, call.item_names))
        return False

    def revoke():
        nonlocal now
        if fault == "cancelled":
            runner.cancelled.set()
        elif fault == "expired":
            now = runner.request.deadline
        else:
            monkeypatch.setattr(registry, "allowed", deny)

    planner.hook = revoke
    service = DecisionService(runner, planner)
    # 授权在真实检索节点内失效，基类对外只报告脱敏后的节点错误。
    error, message = {
        "cancelled": (ValueError, "cancelled"),
        "expired": (TimeoutError, "expired"),
        "invalid_grant": (QueryProcessError, "[retrieve] node_failed"),
    }[fault]
    with pytest.raises(error) as caught:
        service.respond(resolve_preview(QUESTION))
    assert str(caught.value) == message
    assert checked == ([("kg", ("S6",))] if fault == "invalid_grant" else [])
    assert len(planner.payloads) == 1 and runner.remaining == 6
    assert not catalog.calls["kg_model"] and not catalog.calls["kg_refs"] and not catalog.calls["kg_load"]


@pytest.mark.parametrize("limit,code,reason", [
    (3, "unknown", "replan_rejected"), (4, "failed", "failed"), (5, "yes", "yes"),
])
def test_replan_execution_model_budget(catalog, limit, code, reason):
    """TEST-188 / SC-188 规划、HyDE、重规划和图谱共享模型预算，最后一个名额不能重复使用。"""
    budget, planner = Budget(limit=limit), Replanner("ok")
    out = DecisionService(run(), planner, budget=budget).respond(resolve_preview(QUESTION))
    assert budget.total_calls == limit and budget.calls == 1 + int(limit >= 4)
    assert budget.tool_calls == 2 + int(limit == 5)
    assert catalog.calls["kg_model"] == catalog.calls["kg_load"] == int(limit == 5)
    assert len(planner.payloads) == int(limit >= 4)
    assert (out.code, out.reason) == (code, reason) and out.eligible is (limit == 5)


@pytest.mark.parametrize("dock,code,attempts,rounds,save", [
    ("D1", "no", 4, 0, False), ("D2", "yes", 7, 2, True), ("D3", "unknown", 9, 2, False),
    ("D4", "no", 7, 1, False), ("D5", "conflict", 4, 0, False),
])
def test_replan_execution_outcomes(chat, dock, code, attempts, rounds, save):
    """TEST-188 / SC-188 另有否决、冲突或缺证时按实际证据停止，完整且合格才存配置。"""
    chat.lab.catalog = preview_chapters
    events = []
    reply = chat.ask(QUESTION.replace("D2", dock), followups=True, dock_options=DOCK_OPTIONS,
                     progress=events.append)
    out = reply.outcome
    assert (out.code, out.attempts, out.rounds) == (code, attempts, rounds)
    assert ("重排剩余任务" in events) is (rounds == 2)
    assert ("定向补查 2" in events) is (rounds == 2)
    assert (reply.memory == "written") is save and (chat.view().target is not None) is save
    assert "SYNTH-HYPOTHESIS" not in out.text and all(c.text in out.text for c in out.citations)
    if save:
        assert (chat.view().target.left, chat.view().target.right) == ("S5", "S6")
        assert len(out.citations) == len({c.chunk_id for c in out.citations}) == 4
        for clip in out.citations:
            name = clip.text.split()[0]
            channel = {"S5": "hyde", "S6": "kg"}.get(name, "embedding")
            assert clip.text in preview_chapters(name, channel)
            assert clip.chunk_id == str(DecisionLab.entry(name, clip.text)["chunk_id"])
    elif code == "no":
        assert any(c.text.startswith(dock + " ") and c.polarity == "refutes" for c in out.citations)


@pytest.mark.parametrize("fault,code,attempts,goals", [
    ("no_hyde", "unknown", 6, {"g1", "g2"}),
    ("no_kg", "unknown", 7, {"g1", "g2", "g3"}),
    ("no_original", "failed", 7, set()),
    ("other_mode", "unknown", 8, set()),
    ("timeout", "failed", 7, set()),
])
def test_replan_execution_missing(chat, monkeypatch, fault, code, attempts, goals):
    """TEST-188 / SC-188 假设、图谱关系或错误模式均非原片，缺证和故障不肯定、不写配置。"""
    def lookup(name, channel):
        if fault == "no_hyde" and name == "S5":
            return []
        if name == "S6" and channel == "kg" and fault == "no_kg":
            return []
        return preview_chapters(name, channel)

    chat.lab.catalog = lookup
    if fault in ("no_original", "timeout"):
        def read(**kwargs):
            chat.lab.count("kg_load")
            if fault == "timeout":
                raise TimeoutError("SYNTH_PRIVATE")
            return []
        monkeypatch.setattr(chat.lab, "query", read)
    question = QUESTION.replace("75Hz", "120Hz") if fault == "other_mode" else QUESTION
    reply = chat.ask(question, followups=True, dock_options=DOCK_OPTIONS)
    out = reply.outcome
    assert (out.code, out.attempts) == (code, attempts) and not out.eligible
    assert {c.goal for c in out.citations} == goals
    assert reply.memory == "rejected" and chat.view().target is None
    assert "SYNTH" not in out.text and "S6 · 原片" not in out.text
    assert chat.lab.calls["kg_load"] == int(fault in ("no_original", "timeout"))
    assert out.reason == ("failed" if code == "failed" else "no_progress")
    if fault in ("no_hyde", "other_mode"):
        assert not chat.lab.calls["kg_model"]
    if fault == "other_mode":
        assert "120Hz" in out.text and "75Hz" not in out.text and not out.citations
