"""全局运行、跨轮次配额与既有适配器。"""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest

from knowledge.processor.query_process.agent.planning import Step
from knowledge.processor.query_process.agent.routing import Goal
from knowledge.processor.query_process.agent.tools import ToolRun
from knowledge.processor.query_process.config import get_config
from knowledge.processor.query_process.retrieval.registry import Registry
from knowledge.test.query.phase2_fixtures import Lab


@pytest.fixture
def lab(isolated, monkeypatch):
    obj = Lab()
    obj.install(monkeypatch)
    return obj


def run(**options):
    return ToolRun(Registry(get_config()), isolated=True, snapshot="v3", **options)


def action(key="task", tool="embedding"):
    return Step(key=key, goal="g", tool=tool), Goal(key="g", item="A1", attribute="接口")


@pytest.mark.parametrize("tool", ["embedding", "kg", "hyde"])
def test_tool_grant_scoped(lab, tool):
    """TEST-082 / SC-082 使用真实节点和执行器，归属精确到子任务和轮次。"""
    events = []
    r = run(observer=events.append, budget=2)
    result = r.perform(*action(tool=tool), round_no=2)
    a = result.attempt
    assert (a.run_ref, a.task, a.round, a.channel) == (r.request.run_ref, "task", 2, tool)
    assert a.status == "ok" and a.started and len(events) == 1
    assert r.request.snapshot == "v3"
    assert result.candidates[0].item_name == "A1"
    assert all("A1" not in str(row) for row in events)
    with pytest.raises(ValueError):
        r.perform(*action(tool=tool), round_no=2)
    assert len(events) == 1


@pytest.mark.parametrize("cap", [-1, 13, True, 1.2, 0])
def test_tool_grant_budget(lab, cap):
    """TEST-082 / SC-082 无额度、超额及非法配置客户端零调用。"""
    with pytest.raises(ValueError):
        run(budget=cap).perform(*action())
    assert not lab.calls


def test_tool_grant_only_selected(lab):
    """TEST-082 / SC-082 子任务只能领取指定工具与指定参数。"""
    r = run()
    _, goal = action()
    with pytest.raises(ValueError):
        r.perform(Step(key="x", goal="other"), goal)
    assert not lab.calls
    for k in ("a", "b"):
        r.perform(*action(k, "embedding" if k == "a" else "kg"))
    assert r.remaining == 10
    assert lab.calls["embedding"] == lab.calls["kg_load"] == 1
    assert not lab.calls["hyde"]


def test_tool_grant_concurrency(lab):
    """TEST-082 / SC-082 末次配额与同一任务竞争，零重发。"""
    for cap, keys in ((1, ["a", "b"]), (2, ["a", "a"])):
        r, barrier = run(budget=cap), Barrier(2)
        def take(k):
            barrier.wait(4)
            try:
                return r.perform(*action(k)).attempt.started
            except ValueError:
                return False
        with ThreadPoolExecutor(max_workers=2) as pool:
            assert sorted(pool.map(take, keys)) == [False, True]
        assert r.remaining == cap - 1
    assert lab.calls["embedding"] == 2


def test_tool_grant_failure_and_cancel(lab, monkeypatch):
    """TEST-082 / SC-082 失败不返还，取消对后继生效。"""
    r = run()
    monkeypatch.setattr(lab, "hybrid_search", lambda **kw: (_ for _ in ()).throw(TimeoutError()))
    assert r.perform(*action()).attempt.status == "timeout"
    assert r.remaining == 11
    r.cancelled.set()
    with pytest.raises(ValueError, match="cancelled"):
        r.perform(*action("b"))
    assert lab.calls["encode"] == 1


@pytest.mark.parametrize("event", ["cancel", "revoked", "channel_timeout", "deadline"])
@pytest.mark.parametrize("tool,after", [
    ("embedding", "encode"), ("hyde", "invoke"), ("hyde", "encode"),
    ("embedding", "client"), ("hyde", "client"),
])
def test_client_boundary_stop(lab, monkeypatch, event, tool, after):
    """TEST-147 / SC-147 模型、向量化或取客户端完成时已中止，不得发起后继请求。"""
    from time import monotonic
    from knowledge.tools import embedding_utils, milvus_utils

    now = monotonic()
    observed = []
    runner = run(clock=lambda: now, observer=observed.append)
    hooks = {"invoke": (lab, "invoke"), "encode": (embedding_utils, "generate_hybrid_embeddings"),
             "client": (milvus_utils, "get_milvus_client")}
    owner, name = hooks[after]
    call = getattr(owner, name)
    def stop(*args, **kwargs):
        nonlocal now
        value = call(*args, **kwargs)
        if event == "cancel":
            runner.cancelled.set()
        elif event == "revoked":
            runner.authority._invalid_scope.set()
        elif event == "deadline":
            now = runner.request.deadline
        else:
            now += getattr(get_config(), tool + "_timeout_s")
        return value

    monkeypatch.setattr(owner, name, stop)
    if event in ("cancel", "revoked"):
        with pytest.raises(ValueError, match="cancelled" if event == "cancel" else "invalid_scope"):
            runner.perform(*action(tool=tool))
    else:
        result = runner.perform(*action(tool=tool))
        assert result.attempt.status == "timeout" and not result.candidates
    assert lab.calls["hyde_model"] == int(tool == "hyde")
    assert lab.calls["encode"] == int(after != "invoke")
    assert lab.calls[tool] == 0
    assert len(observed) == 1 and observed[0]["started"] and runner.remaining == 11


def test_client_boundary_late(lab, monkeypatch):
    """TEST-147 / SC-147 工作线程超时后才收到回复，不得派发下游或重复结算。"""
    from threading import Event
    from knowledge.processor.query_process import base

    observed, jobs = [], []
    started, release = Event(), Event()
    real, submit = lab.invoke, base._workers.submit

    def slow(prompt):
        started.set()
        assert release.wait(5)
        return real(prompt)

    def capture(*args, **kwargs):
        future = submit(*args, **kwargs)
        jobs.append(future)
        return future

    monkeypatch.setattr(lab, "invoke", slow)
    monkeypatch.setattr(base._workers, "submit", capture)
    # 让模拟时钟停留在截止前，单靠 deadline 不能拦截已结算的调用。
    from time import monotonic
    now = monotonic()
    monkeypatch.setattr(get_config(), "hyde_timeout_s", .25)
    runner = run(clock=lambda: now, observer=observed.append)
    try:
        outcome = runner.perform(*action(tool="hyde"))
        assert started.is_set() and outcome.attempt.status == "timeout" and not outcome.candidates
    finally:
        release.set()
        for job in jobs:
            job.exception(timeout=4)
    assert lab.calls["hyde_model"] == 1
    assert not lab.calls["encode"] and not lab.calls["hyde"]
    assert len(observed) == 1 and observed[0]["status"] == "timeout"


@pytest.mark.parametrize("tool", ["embedding", "hyde", "kg"])
@pytest.mark.parametrize("event", ["cancel", "expired", "valid"])
def test_schema_boundary_stop(lab, monkeypatch, tool, event):
    """TEST-151 / SC-151 描述集合后过期或撤销，不发起下一次取片。旧集合无需 title。"""
    from time import monotonic
    now = monotonic()
    events, descriptions, fields = [], [], []
    runner = run(observer=events.append, clock=lambda: now)
    original = lab.query if tool == "kg" else lab.hybrid_search

    def describe(collection_name, **kwargs):
        nonlocal now
        descriptions.append(collection_name)
        if event == "cancel":
            runner.cancelled.set()
        if event == "expired":
            now += getattr(get_config(), tool + "_timeout_s")
        return {"fields": [{"name": "item_name"}]}

    def retrieve(**kwargs):
        fields.append(kwargs["output_fields"])
        return original(**kwargs)

    monkeypatch.setattr(lab, "describe_collection", describe, raising=False)
    monkeypatch.setattr(lab, "query" if tool == "kg" else "hybrid_search", retrieve)
    if event == "cancel":
        with pytest.raises(ValueError, match="cancelled"):
            runner.perform(*action(tool=tool))
    else:
        result = runner.perform(*action(tool=tool))
        assert result.attempt.status == ("timeout" if event == "expired" else "ok")
    assert descriptions == ["chunks"] and len(events) == 1
    if event == "valid":
        assert len(fields) == 1 and "title" not in fields[0] and "content" in fields[0]
    else:
        assert not fields


def test_schema_boundary_remaining(isolated, monkeypatch):
    """TEST-151 / SC-151 描述字段和后继查询分别取真实剩余时限。"""
    from knowledge.tools import milvus_utils as mv
    from types import SimpleNamespace

    limits = []
    elapsed = 0

    def timeout():
        return {"timeout": 10 - elapsed}

    def describe(**kw):
        nonlocal elapsed
        limits.append(kw["timeout"])
        elapsed += 4
        return {"fields": [{"name": "title"}]}

    def search(**kw):
        limits.append(kw["timeout"])
        return [[]]

    monkeypatch.setattr(mv, "_timeout", timeout)
    client = SimpleNamespace(describe_collection=describe, hybrid_search=search)
    mv.execute_hybrid_search(client, "chunks", [], output_fields=["title"])
    assert limits == [10, 6]
