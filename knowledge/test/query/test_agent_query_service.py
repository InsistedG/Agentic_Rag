"""TEST-211 / SC-211 直接调用候选宿主，真实会话守卫与图，合成工具边界。"""
import pytest

from knowledge.api.query_access import session_for
from knowledge.processor.query_process.config import get_config
from knowledge.processor.query_process.retrieval.registry import Registry
from knowledge.processor.query_process.agent.tools import ToolRun
from knowledge.test.query.agent_samples import SamplePlanner
from knowledge.test.query.decision_samples import DecisionLab, chain
from knowledge.utils import task_utils as tasks


@pytest.fixture
def lab(controls, monkeypatch):
    data = DecisionLab()
    data.install(monkeypatch)
    return data


def _build(**settings):
    from knowledge.processor.query_process.agent.catalog import B1Catalog
    from knowledge.services.agent_query_service import AgentQueryService

    catalog = B1Catalog(interfaces=("A1", "B2"), layouts=(("H1", "D2", "S1", "S2"),))
    params = dict(registry=Registry(get_config()), catalog=catalog, planner=SamplePlanner(), snapshot="s:2026.12")
    return AgentQueryService(**(params | settings))


@pytest.fixture
def state(lab):
    session = session_for("a", None)
    task = tasks.register_query(session)
    tasks.update_task_status(task, tasks.TASK_STATUS_PROCESSING)
    try:
        yield dict(task_id=task, is_stream=False, session_id=session.scope, original_query="A1 的接口")
    finally:
        tasks.release_query(task)


@pytest.mark.parametrize("bad", ["", " ", "s 1", "a/b", "s\n", "a" * 129, 0, True, None])
def test_agent_query_service_snapshot(lab, bad):
    """TEST-211 / SC-211 启动时拒绝无效资料版本，不能隐式接入本机后端。"""
    with pytest.raises(ValueError):
        _build(snapshot=bad)
    assert not lab.calls


@pytest.mark.parametrize("bad", [{"planner": None}, {"planner": object()}, {"registry": None},
                                 {"catalog": None}, {"catalog": lambda q: q}])
def test_agent_query_service_resources(lab, bad):
    with pytest.raises(ValueError):
        _build(**bad)
    assert not lab.calls


@pytest.mark.parametrize("patch", [
    {"task_id": "q_absent"}, {"session_id": "wrong"}, {"evaluation": True}, {"is_stream": 1},
    {"original_query": ""}, {"original_query": " "}, {"original_query": None},
    {"original_query": "A" * 2001}, {"snapshot": "override"},
])
def test_agent_query_service_scope(lab, state, patch):
    with pytest.raises(ValueError):
        list(_build().stream(state | patch))
    assert not lab.calls and not tasks.get_done_task_list(state["task_id"])


@pytest.mark.parametrize("when", ["before", "resolve", "finish", "completed", "failed", "unstarted"])
def test_agent_query_service_late(lab, controls, monkeypatch, state, when):
    from knowledge.processor.query_process.agent.catalog import B1Catalog
    from knowledge.processor.query_process.agent.service import DecisionService

    task = state["task_id"]
    session = tasks.query_session(task)

    def revoke():
        controls.docs[session.sid]["generation"] += 1

    if when == "before":
        revoke()
    elif when in ("completed", "failed", "unstarted"):
        tasks.update_task_status(task, when)
    else:
        cls, name = (B1Catalog, "resolve") if when == "resolve" else (DecisionService, "respond")
        original = getattr(cls, name)

        def changed(self, value):
            result = original(self, value)
            revoke()
            return result

        monkeypatch.setattr(cls, name, changed)
    with pytest.raises(ValueError):
        next(_build().stream(state))
    assert lab.calls["embedding"] == int(when == "finish")


@pytest.mark.parametrize("bad", ["substitute", "unchecked", "not_intent", "timeout"])
def test_agent_query_service_resolution(lab, state, bad, monkeypatch):
    from knowledge.processor.query_process.agent.catalog import B1Catalog

    resolve = B1Catalog.resolve

    def damaged(self, q):
        if bad == "substitute":
            return resolve(self, "B2 的接口")
        if bad == "unchecked":
            return resolve(self, q).model_copy(update={"failed": 1})
        if bad == "timeout":
            raise TimeoutError("SYNTHETIC")
        return dict(question=q)

    monkeypatch.setattr(B1Catalog, "resolve", damaged)
    with pytest.raises((ValueError, TimeoutError)):
        next(_build().stream(state))
    assert not lab.calls


def test_agent_query_service_deadline(lab, state, monkeypatch):
    from knowledge.processor.query_process.agent.catalog import B1Catalog
    from knowledge.processor.query_process.retrieval import executor
    from time import monotonic

    now = monotonic()
    monkeypatch.setattr(executor, "monotonic", lambda: now)
    original = B1Catalog.resolve

    def late(self, q):
        nonlocal now
        now += 26
        return original(self, q)

    monkeypatch.setattr(B1Catalog, "resolve", late)
    with pytest.raises(TimeoutError):
        next(_build().stream(state))
    assert not lab.calls


def test_agent_query_service_turns(lab, state, monkeypatch):
    """TEST-211 / SC-211 实例复用时重新绑定会话、检索快照和额度，每轮只产出一个答案事件。"""
    initial = Registry(get_config())
    expected = initial.config.retrieval_timeout_s
    host = _build(registry=initial)
    runs = []
    perform = ToolRun.perform

    def record(self, *a, **kw):
        runs.append(self)
        return perform(self, *a, **kw)

    monkeypatch.setattr(ToolRun, "perform", record)
    object.__setattr__(initial.config, "retrieval_timeout_s", 0)
    first, = host.stream(state)
    assert set(first) == {"answer_output"} and first["answer_output"]["outcome"] == "facts"
    assert set(first["answer_output"]) == {"answer", "outcome"}
    assert len(runs) == 1 and runs[0].remaining == 11
    task = state["task_id"]
    assert "答案已核验" in tasks.get_done_task_list(task) and not tasks.get_running_task_list(task)
    assert tasks.get_task_status(task) == tasks.TASK_STATUS_PROCESSING
    other = session_for("b", None)
    other_task = tasks.register_query(other)
    tasks.update_task_status(other_task, tasks.TASK_STATUS_PROCESSING)
    try:
        event, = host.stream(dict(state, task_id=other_task, session_id=other.scope,
                                   original_query=chain("D2").question))
        assert event["answer_output"]["outcome"] == "yes"
        assert len(runs) == 5 and len(set(runs[1:])) == 1 and runs[-1].remaining == 8
        assert runs[0].request.run_ref != runs[-1].request.run_ref
        assert runs[0].authority.session is tasks.query_session(task)
        assert runs[-1].authority.session is other
        for run in runs:
            assert not run.authority.isolated and run.request.snapshot == "s:2026.12"
            assert run.authority.registry.config.retrieval_timeout_s == expected
    finally:
        tasks.release_query(other_task)


@pytest.mark.parametrize("fault", ["unknown", "joined", "reversed", "clarify", "mention", "extra", "fake_direct"])
def test_agent_query_service_does_not_expand_catalog(lab, state, monkeypatch, fault):
    """TEST-211 / SC-211 宿主阻止意外解析漂移，即使结构校验通过也不可扩大目录或回显内部文本。"""
    from knowledge.processor.query_process.agent.catalog import B1Catalog
    from knowledge.processor.query_process.agent.routing import Entity, Goal, Intent
    from knowledge.processor.query_process.agent.service import DecisionService

    if fault in ("unknown", "joined", "extra"):
        name = {"unknown": "X1", "joined": "A1和B2", "extra": "A1"}[fault]
        intent = Intent(question=name + " 的接口", entities=(Entity(mention=name, name=name),),
                        goals=(Goal(key="g1", item=name, attribute="接口"),),
                        missing=(("SYNTH_INTERNAL",) if fault == "extra" else ()))
    elif fault == "reversed":
        intent = chain("D1")
    elif fault == "mention":
        intent = Intent(question="A1 的接口", entities=(Entity(mention="SYNTH_INTERNAL", status="missing"),))
    elif fault == "fake_direct":
        intent = Intent(question="A1 的接口")
    else:
        intent = Intent(question="A1 的接口", missing=("SYNTH_INTERNAL",))
    monkeypatch.setattr(B1Catalog, "resolve", lambda _, q: intent)
    seen = []
    original = DecisionService.respond

    def observe(self, value):
        seen.append(value)
        return original(self, value)

    monkeypatch.setattr(DecisionService, "respond", observe)
    with pytest.raises(ValueError):
        next(_build().stream(dict(state, original_query=intent.question)))
    assert not seen and not lab.calls


def test_agent_query_service_controlled_progress(lab, state, monkeypatch):
    """TEST-211 / SC-211 内部异常进度不得成为任务记录和 SSE 标签。"""
    from knowledge.processor.query_process.agent.service import DecisionService

    def unexpected(self, intent):
        self.progress("SYNTH_INTERNAL")
        pytest.fail("unexpected progress should stop the run")

    monkeypatch.setattr(DecisionService, "respond", unexpected)
    with pytest.raises(ValueError):
        next(_build().stream(state))
    assert not tasks.get_running_task_list(state["task_id"]) and not tasks.get_done_task_list(state["task_id"])
