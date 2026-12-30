"""工具准入、额度竞争及资源生命周期。"""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import replace
from threading import Barrier, Event

import pytest

from knowledge.processor.query_process.config import QueryConfig
from knowledge.processor.query_process.retrieval.contracts import CHANNELS, Attempt, ToolCall
from knowledge.processor.query_process.retrieval.executor import Executor
from knowledge.processor.query_process.retrieval.registry import Registry, TOOLS


def inputs(**kw):
    return dict(dict(original_query="A1 接口", rewritten_query="A1 接口", item_names=["A1"]), **kw)


def test_registry_closed():
    """SC-046 / TEST-046 只有四个受信任的只读目的地。"""
    cfg = QueryConfig()
    assert tuple(tool.name for tool in TOOLS) == CHANNELS
    assert all(tool.read_only and tool.input_type and tool.output_type
               and tool.permission and tool.destination and tool.cost_kind for tool in TOOLS)
    for table in (TOOLS + TOOLS[:1], TOOLS[:-1],
                  (TOOLS[0].model_copy(update={"read_only": False}), *TOOLS[1:]),
                  (TOOLS[0].model_copy(update={"destination": "custom"}), *TOOLS[1:])):
        with pytest.raises(ValueError):
            Registry(cfg, table)
    for key in ("destination", "identity", "filter_expr", "write", "endpoint", "history"):
        with pytest.raises(ValueError):
            ToolCall.model_validate({**Registry(cfg).call("kg", inputs()).model_dump(), key: "forbidden"})
    with pytest.raises(ValueError):
        Registry(cfg).call("unknown", inputs())


@pytest.mark.parametrize("bad", [0, 16385, 5.0, True, -1])
@pytest.mark.parametrize("source", ["embedding", "hyde"])
def test_registry_invalid_k(source, bad):
    """SC-047 / TEST-047 整组生效参数必须在任何检索开始前验证。"""
    cfg = QueryConfig(use_search_limits=True)
    setattr(cfg, source + "_search_limit", bad)
    with pytest.raises(ValueError):
        Registry(cfg)


@pytest.mark.parametrize("field,value", [
    ("rrf_web_weight", float("nan")), ("rrf_embedding_weight", float("inf")),
    ("rrf_kg_weight", -.5), ("rrf_k", 0), ("rerank_gap_ratio", float("nan")),
    ("web_timeout_s", 0), ("retrieval_timeout_s", float("inf")),
    ("embedding_timeout_s", -1), ("rerank_max_top_k", True),
])
def test_registry_parameters(field, value):
    """SC-047 / TEST-047 拒绝非有限、负值和布尔值。"""
    with pytest.raises(ValueError):
        Registry(QueryConfig(**{field: value}))


def test_registry_isolation():
    """SC-047 / TEST-047 兼容值、最小值、最大值、显式 K 与试验隔离。"""
    cfg = QueryConfig(use_search_limits=False, embedding_search_limit=7, hyde_search_limit=13)
    one = Registry(cfg)
    cfg.use_search_limits = True
    two = Registry(cfg)
    for obj, expected in ((one, [10, 10]), (two, [7, 13])):
        assert [obj.call(s, inputs()).limit for s in CHANNELS[:2]] == expected
    assert Registry(replace(cfg, embedding_search_limit=1)).call("embedding", inputs()).limit == 1
    assert Registry(replace(cfg, hyde_search_limit=16384)).call("hyde", inputs()).limit == 16384
    with pytest.raises(ValueError):
        one.for_evaluation({"web_public_queries": ("not allowed",)})
    with pytest.raises(ValueError):
        one.for_evaluation({"openai_api_base": "forbidden"})
    assert one.for_evaluation({"use_search_limits": True}).call("hyde", inputs()).limit == 13


def test_registry_web():
    """SC-048 / TEST-048 Web 闸门检查原文与改写，工具参数最小化。"""
    for allowed, original, rewritten, expected in [
        ((), "public", "public", False), (("public",), "x", "public", False),
        (("public",), "public", "private", False), (("",), " ", "", False),
        (("public",), " public ", "public", True),
    ]:
        reg = Registry(QueryConfig(web_public_queries=allowed))
        call = reg.call("web", inputs(original_query=original, rewritten_query=rewritten,
                                      history=[{"text": "private history"}], session_id="forbidden"))
        assert reg.allowed(call) is expected
        assert set(call.node_state()) == {"original_query", "rewritten_query"}
        assert "forbidden" not in call.model_dump_json()
        assert "private history" not in call.model_dump_json()


def offline(**kw):
    return inputs(evaluation=True, retrieval_deadline=999999999., **kw)


def make_executor(**kw):
    return Executor(Registry(QueryConfig(web_public_queries=())), isolated=True, **kw)


def test_admission_scope(monkeypatch):
    """SC-049 / TEST-049 仅显式受信任入口才能创建隔离运行。"""
    from knowledge.utils import task_utils
    from types import SimpleNamespace
    active = Event()
    active.set()

    @contextmanager
    def guard():
        if not active.is_set():
            raise ValueError("unknown")
        yield

    session = SimpleNamespace(scope="bound", guard=guard)
    monkeypatch.setattr(task_utils, "query_session", lambda key: session if key == "q_test" else None)
    config = Registry(QueryConfig())
    data = inputs(session_id="bound", task_id="q_test")
    for wrong in [dict(data, task_id="q_lost"), dict(data, session_id="another"),
                  dict(data, evaluation=True)]:
        with pytest.raises(ValueError, match="invalid_scope"):
            Executor(config, session=session, task_id="q_test").prepare(wrong)
    with pytest.raises(ValueError, match="invalid_scope"):
        Executor(config).prepare(offline())
    with pytest.raises(ValueError, match="invalid_scope"):
        make_executor().prepare(data)
    run = Executor(config, session=session, task_id="q_test")
    request = run.prepare(data)
    active.clear()
    with pytest.raises(ValueError, match="invalid_scope"):
        run.claim("kg", request, data)
    assert not run.claimed


@pytest.mark.parametrize("limit", [0, 1, 3, 4])
def test_admission_last_slot(limit):
    """SC-050 / TEST-050 到达次序不影响固定的预留顺序。"""
    for names in (CHANNELS, tuple(reversed(CHANNELS))):
        run = make_executor(limit=limit)
        state = offline()
        req = run.prepare(state)
        barrier = Barrier(4)

        def take(name):
            barrier.wait(timeout=3)
            return name, run.claim(name, req, state)

        with ThreadPoolExecutor(4) as pool:
            verdict = dict(pool.map(take, names))
        assert {key for key in verdict if not verdict[key]} == set(CHANNELS[:min(3, limit)])
        assert verdict["web"] == "web_not_allowed"
        assert len(run.claimed) == min(limit, 3)
        with pytest.raises(ValueError):
            run.prepare(state)


def test_admission_reentry():
    """SC-051 / TEST-051 同一尝试只领取和结算一次，超时不退款。"""
    run = make_executor(limit=1)
    state = offline()
    req = run.prepare(state)
    with pytest.raises(ValueError, match="invalid_call"):
        run.claim("embedding", req, dict(state, item_names=["B2"]))
    barrier = Barrier(2)

    def take(_):
        barrier.wait(timeout=3)
        return run.claim("embedding", req, state)

    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(take, range(2))) == ["", "in_progress"]
    event = Attempt(run_ref=req.run_ref, task=req.task, round=req.round, channel="embedding",
                    attempt=req.grants["embedding"], started=True, status="timeout", elapsed_ms=1.)
    run.settle(event, "b" * 64)
    run.settle(event, "b" * 64)
    assert run.claim("hyde", req, state) == "budget"
    assert run.claim("embedding", req, state) == "in_progress"
    assert run.accounting() == {"attempts": 1, "tokens": None, "cost": None}
    with pytest.raises(ValueError, match="event_conflict"):
        run.settle(event, "a" * 64)


def test_lifecycle_baseline_pool(isolated, monkeypatch):
    """SC-053 / TEST-053 锁定原入口的 12 槽、同一层限流及恢复语义。"""
    from knowledge.processor.query_process import base
    from knowledge.processor.query_process.nodes.search_embedding import SearchEmbeddingNode
    from knowledge.tools.milvus_utils import query_deadline
    from threading import BoundedSemaphore
    import time

    assert base._workers._max_workers == 12 and base._slots._initial_value == 12
    slots = BoundedSemaphore(1)
    monkeypatch.setattr(base, "_slots", slots)
    uses = []
    node = SearchEmbeddingNode(QueryConfig(embedding_timeout_s=5))
    monkeypatch.setattr(node, "process", lambda _: uses.append(query_deadline.get()) or
                        {"embedding_chunks": [{"content": "A"}]})
    end = time.monotonic() + 2
    state = {"retrieval_deadline": end}
    with slots:
        assert node(state)["embedding_status"]["status"] == "timeout"
    assert node({"retrieval_deadline": 0})["embedding_status"]["status"] == "timeout"
    assert uses == []
    assert node(state)["embedding_status"]["status"] == "ok"
    assert uses == [end]
    assert slots.acquire(timeout=2)
    slots.release()


def timed(source="embedding", *, total=5., duration=2., clock=None):
    import time
    clock = clock or time.monotonic
    cfg = QueryConfig(web_public_queries=("A1 接口",), **{source + "_timeout_s": duration})
    run = Executor(Registry(cfg), isolated=True, clock=clock)
    state = dict(offline(), retrieval_deadline=clock() + total)
    request = run.prepare(state)
    return run, lambda op: run.execute(source, request, state, op)


@pytest.mark.parametrize("channel", ["embedding", "web"])
@pytest.mark.parametrize("total,branch,advance,expected", [
    (1., 3., 0., "ok"), (4., 2., 1., "ok"), (1., 2., 1., "timeout"),
    (3., 1., 2., "timeout"), (0., 1., 0., "timeout"),
])
def test_lifecycle_deadlines(isolated, channel, total, branch, advance, expected):
    """SC-052 / TEST-052 实际传到工作线程的期限，边界到期不接收。"""
    from knowledge.tools.milvus_utils import query_deadline
    now = [100.]
    run, execute = timed(channel, total=total, duration=branch, clock=lambda: now[0])
    seen = []

    def work(call):
        seen.append((call.channel, query_deadline.get()))
        now[0] += advance
        return {"rows": ["synthetic"]}

    attempt, result = execute(work)
    assert attempt.status == expected and attempt.started is bool(total)
    assert bool(result) == (expected == "ok")
    assert seen == ([(channel, 100 + min(total, branch))] if total else [])
    assert run.accounting()["attempts"] == int(bool(total))
    assert query_deadline.get() is None


def test_lifecycle_slots(isolated, monkeypatch):
    """SC-053 / TEST-053 外层到期，实际线程退出后才开放下一次。"""
    from threading import BoundedSemaphore
    from knowledge.processor.query_process import base
    from knowledge.tools.milvus_utils import query_deadline
    slots = BoundedSemaphore(1)
    monkeypatch.setattr(base, "_slots", slots)
    entered, release = Event(), Event()
    calls = []

    def slow(_):
        calls.append(query_deadline.get())
        entered.set()
        assert release.wait(3)
        return {"rows": [1]}

    run, first = timed(duration=.2)
    try:
        with ThreadPoolExecutor(1) as pool:
            future = pool.submit(first, slow)
            assert entered.wait(2)
            attempt, rows = future.result(timeout=2)
        assert attempt.status == "timeout" and attempt.started and not rows
        assert run.accounting()["attempts"] == 1
        second, invoke = timed()
        denied, _ = invoke(slow)
        assert denied.reason == "capacity" and not denied.started
        assert len(calls) == 1 and second.accounting()["attempts"] == 0
    finally:
        release.set()
    assert slots.acquire(timeout=2)
    slots.release()
    with monkeypatch.context() as patch:
        def fail(_):
            raise RuntimeError
        patch.setattr(base._workers, "submit", fail)
        attempt, _ = timed()[1](slow)
        assert (attempt.reason, attempt.started) == ("submit_failed", False)
    assert timed()[1](slow)[0].status == "ok" and len(calls) == 2
    assert slots.acquire(timeout=2)
    slots.release()


@pytest.mark.parametrize("channel", ["embedding", "web"])
def test_lifecycle_cancel(isolated, channel):
    """SC-054 / TEST-054 派发前、执行中取消，已开始调用不退款。"""
    calls = []
    run, execute = timed(channel)
    run.cancelled.set()
    with pytest.raises(ValueError, match="cancelled"):
        execute(lambda _: calls.append(1))
    assert not calls
    run, execute = timed(channel)

    def cancel(_):
        calls.append(1)
        run.cancelled.set()
        return {"rows": [1]}

    with pytest.raises(ValueError, match="cancelled"):
        execute(cancel)
    assert calls == [1] and run.accounting()["attempts"] == 1


@pytest.mark.parametrize("fail,cleanup_error,expected", [
    ("connect", True, "timeout"), ("call", True, "error"),
    ("call", False, "error"), ("", True, "error"), ("", False, "ok")
])
def test_lifecycle_protocol(isolated, monkeypatch, fail, cleanup_error, expected):
    """SC-052、SC-054 / TEST-052、TEST-054 主错误优先，剩余时限与清理一次。"""
    from knowledge.test.query.phase2_fixtures import McpProbe
    from knowledge.processor.query_process.nodes.web_search_mcp import WebSearchMcpNode
    probe = McpProbe(monkeypatch, response={"pages": [{"snippet": "synthetic"}]},
                     fail=fail, cleanup_error=cleanup_error)
    run, execute = timed("web", total=1., duration=3.)
    node = WebSearchMcpNode(run.registry.config)
    node.diagnostics = {}
    attempt, result = execute(lambda call: node.process(call.node_state()))
    assert attempt.status == expected and attempt.started
    assert bool(result) == (expected == "ok")
    assert probe.events == ["create", "connect"] + (["call"] if fail != "connect" else []) + ["cleanup"]
    assert len(probe.limits) == 1 and 0 < probe.limits[0] <= 1.
    assert node.diagnostics.get("cleanup_failed", 0) == int(cleanup_error)
    assert run.accounting() == {"attempts": 1, "tokens": None, "cost": None}
    with pytest.raises(ValueError, match="in_progress"):
        execute(lambda _: {})
    assert probe.events.count("create") == 1


@pytest.mark.parametrize("overrides", [
    {"web_public_queries": "public"}, {"web_public_queries": [1]},
    {"kg_max_total_chunks": 0}, {"kg_max_total_seeds": True},
    {"kg_max_seed_candidates": -1}, {"kg_max_triples_per_seed": 1.2},
    {"kg_max_total_triples": 0}, {"kg_entity_align_min_score": float("inf")},
])
def test_registry_invalid_effective_config(overrides):
    """SC-046、SC-047、SC-048 / TEST-046、TEST-047、TEST-048 字符串不能变成逐字符许可。"""
    with pytest.raises(ValueError):
        Registry(QueryConfig(**overrides))


@pytest.mark.parametrize("items", ["A1", {"A1": 2}, None])
def test_registry_item_sequence(items):
    """SC-046、SC-055 / TEST-046、TEST-055 商品列表不接受误拆的字符串或映射。"""
    reg = Registry(QueryConfig())
    with pytest.raises(ValueError, match="invalid_items"):
        reg.call("kg", inputs(item_names=items))


def test_lifecycle_final_check_expires(isolated, monkeypatch):
    """SC-049、SC-052 / TEST-049、TEST-052 授权复查占用最后时间时不得继续接收证据。"""
    now = [100.]
    run, execute = timed(clock=lambda: now[0])
    done = Event()
    guard = run.check_scope

    def delayed_check(state):
        guard(state)
        if done.is_set():
            now[0] = 102.

    def return_result(call):
        done.set()
        return {"rows": [1]}

    monkeypatch.setattr(run, "check_scope", delayed_check)
    attempt, rows = execute(return_result)
    assert attempt.status == "timeout" and attempt.started and rows == {}
    assert run.accounting()["attempts"] == 1


@pytest.mark.parametrize("channel", ["embedding", "web"])
@pytest.mark.parametrize("fault", ["once", "cancel_during_guard"])
def test_admission_worker_scope_loss(isolated, monkeypatch, channel, fault):
    """SC-049、SC-054 / TEST-049、TEST-054 工作线程仅一次无法复核或检查中取消也须中止本轮。"""
    from threading import current_thread
    from types import SimpleNamespace
    from knowledge.utils import task_utils
    import time
    triggered = Event()
    dispatched = []
    owner = current_thread()

    @contextmanager
    def guard():
        if current_thread() is not owner and not triggered.is_set():
            triggered.set()
            if fault == "once":
                raise TimeoutError("synthetic-unavailable")
            run.cancelled.set()
        yield

    session = SimpleNamespace(scope="bound", guard=guard)
    monkeypatch.setattr(task_utils, "query_session", lambda _: session)
    run = Executor(Registry(QueryConfig(web_public_queries=("A1 接口",))), session=session, task_id="q_test")
    state = inputs(session_id="bound", task_id="q_test", retrieval_deadline=time.monotonic() + 5)
    req = run.prepare(state)
    code = "invalid_scope" if fault == "once" else "cancelled"
    with pytest.raises(ValueError, match=code):
        run.execute(channel, req, state, lambda call: dispatched.append(call) or {"rows": [1]})
    assert triggered.is_set() and not dispatched
    assert run.accounting()["attempts"] == 0
    with pytest.raises(ValueError, match=code):
        run.claim("kg", req, state)


def test_registry_required_fields():
    """SC-046 / TEST-046 每种只读声明逐字段删除，缺一即拒绝。"""
    from knowledge.processor.query_process.retrieval.contracts import ToolSpec
    for declaration in TOOLS:
        raw = declaration.model_dump()
        for missing in raw:
            with pytest.raises(ValueError):
                ToolSpec.model_validate({name: value for name, value in raw.items() if name != missing})
