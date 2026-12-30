"""SPEC-134 · 仅在预算充足且没有依赖可重排的单步增量中省去一次模型调用。"""
from types import SimpleNamespace
from uuid import UUID

import pytest

from knowledge.processor.query_process.agent.context import Budget
from knowledge.processor.query_process.agent.controller import Controller
from knowledge.processor.query_process.agent.service import DecisionService
from knowledge.test.query.decision_samples import DecisionLab, chain, chapters
from knowledge.test.query.test_agent_loop import Replanner, progressive
from knowledge.test.query.test_agent_tools import run


def staged(dock, missing):
    def catalog(item, channel):
        if (item == dock and channel != "kg") or (item == missing and channel == "embedding"):
            return []
        return chapters(item, channel)
    return catalog


def setup_case(patch, dock="D1", missing="S1", *, planner=None, catalog=None,
               tool_limit=12, scope=None, **options):
    lab = DecisionLab(catalog or staged(dock, missing))
    lab.install(patch)
    client = planner or Replanner("ok")
    tool_run = run(budget=tool_limit, allowed_actions=scope)
    events = []
    service = DecisionService(tool_run, client, progress=events.append, collect_origins=True, **options)
    return SimpleNamespace(lab=lab, client=client, service=service, intent=chain(dock),
                           budget=service.budget, events=events, run=tool_run)


def execute(case):
    return case.service.respond(case.intent)


@pytest.mark.parametrize("options,calls", [({}, 2), ({"reuse_single_step": False}, 2),
                                           ({"reuse_single_step": True}, 1)])
def test_reuse_single_step(isolated, monkeypatch, options, calls):
    """TEST-432 / SC-432 · 同一图两次增量与原任务标识。首轮规划不可跳过。"""
    case = setup_case(monkeypatch, **options)
    graph = case.service.controller.graph
    original = graph.increment
    seen = []

    def track(intent, plan, turn):
        seen.append((turn, {(s.goal, s.key, s.tool, s.after) for s in plan.steps}))
        return original(intent, plan, turn)

    monkeypatch.setattr(graph, "increment", track)
    result = execute(case)
    assert result.code == "no" and case.service.verified_for(case.intent, result)
    assert case.budget.calls == calls and len(case.client.payloads) == calls-1
    assert case.budget.tool_calls == 3 and case.run.remaining == 5
    assert case.events.count("重排剩余任务") == calls-1
    assert case.events.count("定向补查 2") == 1
    assert seen == [(2, {("g2", "t1", "hyde", ()), ("g3", "t2", "hyde", ())}),
                    (3, {("g2", "t1", "kg", ())})]


@pytest.mark.parametrize("bad", [None, 0, 1, "true", [], {}])
def test_strict_flag(isolated, bad):
    with pytest.raises(ValueError, match="invalid_single_step"):
        Controller(None, reuse_single_step=bad)
    tool_run = run()
    with pytest.raises(ValueError, match="invalid_single_step"):
        DecisionService(tool_run, Replanner("ok"), reuse_single_step=bad)
    assert tool_run.remaining == 12
    # 错误设置不得占用该运行的模型账本。
    DecisionService(tool_run, Replanner("ok"))


@pytest.mark.parametrize("total,window,limit,expected", [
    (388, 256, 2, True), (387, 256, 2, False), (388, 256, 1, False),
    (264, 132, 2, True), (264, 131, 2, False),
])
def test_plan_room_boundary(total, window, limit, expected):
    """TEST-432 / SC-432 · 三个 UTF-8 字节、一次回复及 128 单位开销。预检不扣费。"""
    b = Budget(window=window, total=total, limit=limit)
    messages = [SimpleNamespace(content="查")]
    assert b.fits_with_spare_window(messages, 1) is expected
    assert b.total_calls == b.total_used == 0
    if expected:
        b.reserve(messages, 1)
        assert b.used == 132 and not b.fits_with_spare_window(messages, 1)


@pytest.mark.parametrize("limit", [1, 2, 3, 4, 5, 6])
def test_tight_model_limit(isolated, monkeypatch, limit):
    """SC-433 / TEST-433 · 保留紧预算的拒绝与失败原因，不重置工具模型额度。"""
    results = []
    for reuse in (False, True):
        with monkeypatch.context() as patch:
            c = setup_case(patch, budget=Budget(limit=limit), reuse_single_step=reuse)
            out = execute(c)
            assert c.budget.total_calls <= limit and c.budget.total_used <= c.budget.total
            results.append((out.code, out.reason, out.attempts, out.rounds, out.text, out.eligible))
            if limit == 4:
                assert len(c.client.payloads) == 1
            if limit >= 5:
                assert len(c.client.payloads) == int(not reuse)
    assert results[0] == results[1]


@pytest.mark.parametrize("kwargs", [{"total": 12500}, {"total": 16000}, {"total": 26000}])
def test_no_spare_window(isolated, monkeypatch, kwargs):
    with monkeypatch.context() as patch:
        c = setup_case(patch, budget=Budget(**kwargs), reuse_single_step=True)
        result = execute(c)
        assert c.events.count("重排剩余任务") == 1
        assert c.budget.total_used <= c.budget.total
    plain = setup_case(monkeypatch, budget=Budget(**kwargs))
    ref = execute(plain)
    assert result.code == ref.code and result.attempts == ref.attempts
    assert plain.budget.total_used == c.budget.total_used


@pytest.mark.parametrize("limit", [8, 9, 12])
@pytest.mark.parametrize("mode", ["ok", "cycle", "web", "covered"])
def test_multi_gap_even_when_budget_selects_one(isolated, monkeypatch, limit, mode):
    case = setup_case(monkeypatch, dock="D4", planner=Replanner(mode), catalog=progressive,
                      tool_limit=limit, reuse_single_step=True)
    result = execute(case)
    payload, = case.client.payloads
    assert len(payload["allowed"]) == min(2, limit-7)
    assert case.events.count("重排剩余任务") == 1
    if mode != "ok":
        assert result.reason == "replan_rejected" and case.lab.calls["kg_model"] == 0
        assert result.attempts == 7 and not result.eligible
    else:
        assert result.code == "no" and result.attempts == min(9, limit)


@pytest.mark.parametrize("fault", ["stop", "clock", "scope"])
def test_cancel_expire_or_revoke_after_selection(isolated, monkeypatch, fault):
    """SC-433 / TEST-433 · 在最后一刻拦截，不能产生图谱尝试。"""
    c = setup_case(monkeypatch, reuse_single_step=True)
    def intercept(label):
        c.events.append(label)
        if label == "定向补查 2":
            if fault == "stop":
                c.run.cancelled.set()
            elif fault == "clock":
                monkeypatch.setattr(c.run.authority, "clock", lambda: c.run.request.deadline)
            else:
                monkeypatch.setattr(c.run, "permits", lambda *args: False)
    c.service.controller.progress = intercept
    message = {"stop": "cancelled", "clock": "expired", "scope": "unauthorized_action"}[fault]
    with pytest.raises((ValueError, TimeoutError), match=message):
        execute(c)
    assert c.events.count("定向补查 2") == 1
    assert c.run.remaining == 6 and c.lab.calls["kg_model"] == 0 and not c.client.payloads


@pytest.mark.parametrize("limit", [4, 5, 6])
def test_stop_no_new_budget(isolated, monkeypatch, limit):
    c = setup_case(monkeypatch, tool_limit=limit, reuse_single_step=True)
    result = execute(c)
    assert result.attempts == limit and c.run.remaining == 0
    assert c.lab.calls["kg_model"] == 0 and not c.client.payloads


def test_no_progress_and_missing_authority(isolated, monkeypatch):
    with monkeypatch.context() as patch:
        c = setup_case(patch, catalog=staged("D1","other"), reuse_single_step=True)
        assert execute(c).reason == "no_progress"
        assert c.run.remaining == 7 and not c.client.payloads and not c.lab.calls["kg_model"]
    grants = frozenset([(1, item, "embedding") for item in chain().items]
                       + [(2, item, "hyde") for item in ("D1","S1")])
    c = setup_case(monkeypatch, scope=grants, reuse_single_step=True)
    with pytest.raises(ValueError, match="unauthorized_action"):
        execute(c)
    assert c.run.remaining == 6 and not c.client.payloads and not c.lab.calls["kg_model"]


def test_unhealthy_attempt_does_not_shortcut(isolated, monkeypatch):
    def fault(item, channel):
        if item == "D1" and channel == "hyde":
            raise TimeoutError("synthetic_failure")
        return staged("D1", "S1")(item, channel)

    def check(patch, flag):
        c = setup_case(patch, catalog=fault, reuse_single_step=flag)
        out = execute(c)
        assert not c.service.verified_for(c.intent, out)
        return out.code, out.reason, out.attempts, c.budget.calls, c.events, c.client.payloads
    with monkeypatch.context() as patch:
        expected = check(patch, False)
    assert check(monkeypatch, True) == expected


@pytest.mark.parametrize("reuse", [False, True])
def test_replan_progress_failure_is_not_a_planner_rejection(isolated, monkeypatch, reuse):
    """SC-433 / TEST-433 · 进度接收方失败仍向宿主抛出，不误记为规划拒绝。"""
    case = setup_case(monkeypatch, dock="D4", catalog=progressive, reuse_single_step=reuse)

    def intercept(label):
        if label == "重排剩余任务":
            raise RuntimeError("progress_failed")

    case.service.controller.progress = intercept
    with pytest.raises(RuntimeError, match="progress_failed"):
        execute(case)
    assert not case.client.payloads and not case.lab.calls["kg_model"]


def pair_case(patch, *args, **options):
    # 引文清单同优先级按包含 run_ref 的摘要排序。同一次合成输入重放固定 ID，
    # 两边各自构建工具与账本，只在构造该请求时固定 ID，不改变后续运行。
    with patch.context() as scoped:
        scoped.setattr("knowledge.processor.query_process.retrieval.contracts.uuid4",
                       lambda: UUID(int=134))
        return setup_case(patch, *args, **options)


def snapshot(c, result):
    clips = tuple((x.goal, x.chunk_id, x.start, x.end, x.text, x.polarity, x.digest, x.semantic, x.ref, x.key)
                  for x in result.citations)
    return (result.code, result.reason, result.attempts, result.rounds, result.text, result.eligible,
            result.corrections, result.citation_origins, clips, c.run.remaining, c.lab.calls.copy(),
            c.budget.tool_calls, c.budget.tool_used, c.service.verified_for(c.intent, result))


@pytest.mark.parametrize("dock,code,reason,clips", [
    ("D1", "no", "no", 4), ("D2", "yes", "yes", 4),
    ("D3", "unknown", "no_progress", 3), ("D5", "conflict", "conflict", 5),
])
@pytest.mark.parametrize("missing", ["H1", "S1", "S2"])
def test_paired_dock_outcomes(isolated, monkeypatch, dock, code, reason, clips, missing):
    """SC-434 / TEST-434 · 原文、顺序及出处逐条核对。"""
    pairs = []
    for flag in (False, True):
        with monkeypatch.context() as patch:
            c = pair_case(patch, dock, missing, reuse_single_step=flag)
            out = execute(c)
            assert (out.code, out.reason, out.attempts, out.rounds) == (code, reason, 7, 2)
            assert out.eligible is (code in ("yes", "no")) and out.corrections == 0
            assert len(out.citations) == len(out.citation_origins) == clips
            assert {x.chunk_id for x in out.citations} == {x.chunk_id for x in out.citation_origins}
            for origin in out.citation_origins:
                hit, = origin.hits
                expected = {dock: ("kg", 3), missing: ("hyde", 2)}.get(origin.item, ("embedding", 1))
                assert (hit.channel, hit.round) == expected
            assert c.run.remaining == 5
            assert [c.lab.calls[k] for k in ("embedding", "hyde", "kg_refs", "kg_load")] == [4, 2, 1, 1]
            assert [c.lab.calls[k] for k in ("hyde_model", "kg_model")] == [2, 1]
            assert c.budget.calls == 2 - flag and len(c.client.payloads) == 1 - flag
            assert c.budget.tool_calls == 3 and c.budget.total_calls == 5 - flag
            pairs.append((snapshot(c, out), c.budget.used, c.budget.total_used, c.events))
    before, after = pairs
    assert before[0] == after[0]
    assert before[1] > after[1] > 0 and before[1] - after[1] == before[2] - after[2]
    assert [x for x in before[3] if x != "重排剩余任务"] == after[3]


@pytest.mark.parametrize("catalog,rounds,stop,attempts", [
    (chapters, 2, "no", 4), (staged("D1", "other"), 2, "no_progress", 5),
    (staged("D1", "S1"), 1, "round_limit", 6), (staged("D1", "S1"), 0, "round_limit", 4),
])
def test_paired_no_second_retrieval(isolated, monkeypatch, catalog, rounds, stop, attempts):
    """SC-434 / TEST-434 · 首轮充分、无进展及轮次上限不产生节约或新增派发。"""
    pairs = []
    for flag in (False, True):
        with monkeypatch.context() as patch:
            c = pair_case(patch, catalog=catalog, rounds=rounds, reuse_single_step=flag)
            out = execute(c)
            assert (out.reason, out.attempts) == (stop, attempts)
            assert not c.client.payloads and c.budget.calls == 1 and not c.lab.calls["kg_model"]
            pairs.append((snapshot(c, out), c.budget.total_used, c.events))
    assert pairs[0] == pairs[1]


@pytest.mark.parametrize("fault", ["initial_block", "increment_block", "no_budget", "custom", "no_model"])
def test_uncertain_reuse_keeps_planner(isolated, monkeypatch, fault):
    """SC-433 / TEST-433 · 不能核实前置条件时沿用规划分支，拒绝后不再派发。"""
    c = setup_case(monkeypatch, reuse_single_step=True, planner=Replanner("cycle"))
    graph = c.service.controller.graph
    if fault.endswith("_block"):
        name = "invoke" if fault == "initial_block" else "increment"
        original = getattr(graph, name)

        def block(*args):
            return {**original(*args), "blocked": ["unresolved"]}

        monkeypatch.setattr(graph, name, block)
    else:
        def intercept(label):
            c.events.append(label)
            if label != "复核条件 1":
                return
            if fault == "no_budget":
                graph.model.model.budget = None
            elif fault == "custom":
                graph.model = SimpleNamespace(ask=graph.model.ask)
            else:
                graph.model = None

        c.service.controller.progress = intercept
    out = execute(c)
    assert (out.reason, out.attempts, out.eligible) == ("replan_rejected", 6, False)
    assert c.events.count("重排剩余任务") == 1
    assert len(c.client.payloads) == int(fault != "no_model") and not c.lab.calls["kg_model"]
