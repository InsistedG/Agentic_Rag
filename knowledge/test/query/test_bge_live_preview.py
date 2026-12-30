"""TEST-315 / SC-315 真实单轮宿主，预热、分数和外部传输由离线替身提供。"""
from concurrent.futures import ThreadPoolExecutor
import json
import os
import re
from threading import Event
from types import SimpleNamespace
from unittest.mock import Mock

from fastapi.testclient import TestClient
import pytest

from knowledge.test.query.bge_bindings import hyde_text
from knowledge.test.query.bge_cases import cases, corpus
from knowledge.test.query.bge_terminal import submit
from knowledge.test.query.test_query_delivery import events


_ORIGIN = "http://127.0.0.1:18770"
_PREFER = 'include="citation-origins"'


def _module():
    from importlib.util import find_spec
    assert find_spec("knowledge.test.query.bge_live_preview"), "缺少独立的本机模型工作台"
    from knowledge.test.query import bge_live_preview
    return bge_live_preview


@pytest.mark.parametrize("suffix", ["", "/", "?", ":80", "\n", " ", "/front/chat.html"])
def test_preview_scope(isolated, monkeypatch, suffix):
    module = _module()
    origin = _ORIGIN + suffix if suffix else "http://127.0.0.1:18767"
    before = (os.environ["QUERY_ORIGIN"], os.environ["QUERY_SIGNING_KEY"])
    with pytest.raises(ValueError):
        module.create_preview(monkeypatch, origin, None, None)
    assert before == (os.environ["QUERY_ORIGIN"], os.environ["QUERY_SIGNING_KEY"])


@pytest.mark.parametrize("fault", ["error", "success"])
def test_busy_and_release(isolated, fault):
    """TEST-315 / SC-315 从开始执行到迭代结束始终只接收一个问题。"""
    module = _module()
    entered, finish = Event(), Event()

    def stream(state, *, collect_origins):
        entered.set()
        assert finish.wait(5)
        if fault == "error" and not state:
            raise RuntimeError
        yield (state, collect_origins)

    runner = module.LiveRunner(SimpleNamespace(stream=stream))
    with ThreadPoolExecutor(max_workers=1) as pool:
        active = pool.submit(list, runner.stream({}, collect_origins=True))
        assert entered.wait(5)
        try:
            with pytest.raises(RuntimeError, match="^busy$"):
                list(runner.stream({"other": True}))
        finally:
            finish.set()
        if fault == "error":
            with pytest.raises(RuntimeError):
                active.result()
        else:
            assert active.result() == [({}, True)]
    assert list(runner.stream({"again": 1})) == [({"again": 1}, False)]


def _data():
    from knowledge.processor.query_process.agent.planning import search_text

    texts = [search_text(g) for q in cases().values() for g in q.goals] + [hyde_text()]
    dense = [1.] + [0.] * 1023
    return {"documents": [dict(row, dense_vector=dense.copy(), sparse_vector={"1": 1.}) for row in corpus()],
            "queries": {t: {"dense": dense.copy(), "sparse": {"1": 1.}} for t in texts}}


def _scores(pairs):
    lookup = {d["content"]: [.01, .96, 0., .94, .97][i % 5] for i, d in enumerate(corpus())}
    return [lookup[d] for _, d in pairs]


@pytest.fixture
def host(isolated, monkeypatch):
    from knowledge.api import query_router
    from knowledge.tools import mongo_history_utils, neo4j_utils
    from knowledge.test.query.phase2_fixtures import McpProbe

    module = _module()
    from knowledge.test.query.bge_live_index import LiveIndex

    mcp = McpProbe(monkeypatch)
    legacy = Mock(side_effect=AssertionError("forbidden"))
    monkeypatch.setattr(query_router.query_app, "stream", legacy)
    monkeypatch.setattr(mongo_history_utils, "_get_client", legacy)
    monkeypatch.setattr(neo4j_utils, "get_neo4j_driver", legacy)
    model = SimpleNamespace(compute_score=Mock(side_effect=_scores))
    index = LiveIndex(_data())
    previous = os.environ["QUERY_SIGNING_KEY"]
    with monkeypatch.context() as patch:
        app = module.create_preview(patch, _ORIGIN, index, model)
        assert os.environ["QUERY_SIGNING_KEY"] != previous
        with TestClient(app, base_url=_ORIGIN, headers={"Origin": _ORIGIN}) as client:
            yield client, model, index
    assert previous == os.environ["QUERY_SIGNING_KEY"]
    assert not mcp.events
    legacy.assert_not_called()


def test_live_page_and_host(host):
    client, model, _ = host
    res = client.get("/front/chat.html?profile=unknown")
    assert res.status_code == 200 and "no-store" in res.headers["cache-control"]
    assert "connect-src 'self'" in res.headers["content-security-policy"]
    assert not client.cookies
    data, = re.findall(r'<script id="catalog" type="application/json">(.*?)</script>', res.text)
    assert json.loads(data) == dict(liveBge=True, simulated=True, layouts=[["H1", d, "S1", "S2"]
                                   for d in ("D1", "D2", "D3", "D5")], interfaces=["A1", "B2"])
    for route in ("/", "/docs", "/openapi.json", "/import", "/history/sid", "/status/q_synth"):
        assert client.get(route).status_code == 404
    assert client.get("/front/chat.html", headers={"Host": "other.invalid"}).status_code == 400
    assert client.post("/query", headers={"Origin": "http://127.0.0.1:18767"},
                       json={"query": "A1 的接口"}).status_code == 403
    client.headers.pop("origin")
    assert client.post("/query", json={"query": "A1 的接口"}).status_code == 403
    assert not client.cookies
    model.compute_score.assert_not_called()


@pytest.mark.parametrize("stream", [False, True])
def test_live_terminals(host, stream):
    """TEST-315 / SC-315 复用原手册冻结终态，包括 18 条原片和 D3 补查。"""
    client, model, _ = host
    outputs = [submit(client, key, stream) for key in cases()]
    assert sum(len(o["citation_origins"]) for o in outputs) == 18
    assert list(client.cookies) == ["bge_live_18770"]
    assert model.compute_score.call_count == 19
    assert all(len(c.args[0]) == 5 for c in model.compute_score.call_args_list)
    assert submit(client, "D1", stream) == outputs[0]
    assert model.compute_score.call_count == 23


def _send(client, question, stream):
    post = client.post("/query", json={"query": question, "is_stream": stream,
                       "snapshot": "override", "liveBge": False}, headers={"Prefer": _PREFER})
    assert post.status_code == 200
    data = post.json()
    if not stream:
        return data
    assert "answer" not in data
    frames = events(client.get("/stream/" + data["task_id"]))
    assert frames[0] == ("ready", {}) and frames[-1][0] == "final"
    assert all(k in ("progress", "node_log") and "answer" not in v for k, v in frames[1:-1])
    return frames[-1][1]


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("question,outcome,calls", [
    ("你好", "direct", 0), ("B2 和 A1 接口有什么区别？", "facts", 2), ("A1 的接口", "facts", 1),
    ("B2 有哪些接口？", "facts", 1), ("D2 的接口", "clarify", 0),
    ("H1 通过扩展坞同时连接 S1 和 S2，1080p 75Hz 可行吗？", "clarify", 0),
    ("H1 经 D2 同时接 S2（HDMI）和 S1（VGA），1080p 75Hz 可以吗？", "yes", 4),
    *[(f"H1 通过 D2 同时连接 S1 和 S2，{mode} 可行吗？", "clarify", 0)
      for mode in ("1080p", "1080p 60Hz", "1440p 75Hz", "2160p 120Hz", "4K 60Hz")],
])
def test_live_variations(host, question, outcome, calls, stream):
    client, model, _ = host
    result = _send(client, question, stream)
    assert result["status"] == "completed" and result["outcome"] == outcome
    assert model.compute_score.call_count == calls
    if calls:
        assert len(result["citation_origins"]) == calls
    else:
        assert not result.get("citation_origins")


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("dock,mode,prompt", [
    ("D2", "1440p", "目录内的型号与完整查询条件"),
    ("扩展坞", "1080p 60Hz", "目录内的型号与完整查询条件"),
    ("扩展坞", "1440p 75Hz", "目录内的型号与完整查询条件"),
    ("扩展坞", "1440p", "目录内的型号与完整查询条件"),
    ("D2", "1080p", "刷新率"),
    ("扩展坞", "1080p 75Hz", "扩展坞型号"),
    ("扩展坞", "1080p", "扩展坞型号、刷新率"),
])
def test_live_partial_mode(host, stream, dock, mode, prompt):
    """TEST-315 已超出本机范围时，补齐其他字段也不能核验。"""
    client, model, _ = host
    result = _send(client, f"H1 通过 {dock} 同时连接 S1 和 S2，{mode} 可行吗？", stream)
    assert result["outcome"] == "clarify"
    assert result["answer"] == f"请补充或确认{prompt}。"
    assert not result.get("citation_origins")
    model.compute_score.assert_not_called()


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("failure", ["stopped", "invalid", "first", "second"])
def test_live_downgrade_stops(host, failure, stream):
    client, model, _ = host
    seen = 0

    def score(pairs):
        nonlocal seen
        if pairs[0][0].startswith("D3 "):
            seen += 1
            if failure == "stopped":
                raise TimeoutError("SYNTHETIC_PRIVATE")
            if failure == "invalid":
                return [1., 2., 3., 4., float("nan")]
            if seen == (1 if failure == "first" else 2):
                return [1.]
        return _scores(pairs)

    model.compute_score.side_effect = score
    result = _send(client, cases()["D3"].question, stream)
    assert result["status"] == "failed" and result["error"] and not result["answer"]
    assert not result.get("citation_origins") and "SYNTHETIC_PRIVATE" not in str(result)
    model.compute_score.side_effect = _scores
    assert _send(client, "A1 的接口", stream)["outcome"] == "facts"


@pytest.mark.parametrize("fault", ["", "weights", "encoder", "restore", "missing", "warmup"])
def test_cli_bootstrap(isolated, monkeypatch, tmp_path, fault):
    """TEST-314 / SC-314 未预热不监听，编码结束后再加载重排模型。"""
    from knowledge.test.query import agent_preview, bge_live_runtime, bge_probe
    from knowledge.tools import reranker_utils

    module = _module()
    order, model = [], object()
    root = tmp_path / "weights"

    def at(stage):
        order.append(stage)
        if stage == fault:
            raise RuntimeError("SYNTH_DETAIL")

    def check(path):
        assert path == root
        at("weights")

    def encode(stage, path, temp):
        assert stage == "encode-delivery" and path == root and temp == tmp_path
        at("encoder")
        return {} if fault == "restore" else _data()

    def load():
        order.append("load")
        return None if fault == "missing" else model

    def warmup(candidate):
        assert candidate is model
        at("warmup")

    def serve(factory, port, lifetime):
        assert port == 18770 and lifetime == 600 and callable(factory)
        at("listen")

    monkeypatch.setattr(bge_probe, "check_models", check)
    monkeypatch.setattr(bge_probe, "worker", encode)
    monkeypatch.setattr(module.sys, "addaudithook", lambda hook: order.append("guard"))
    monkeypatch.setattr(reranker_utils, "get_reranker_model", load)
    monkeypatch.setattr(bge_live_runtime, "warmup", warmup)
    monkeypatch.setattr(agent_preview, "serve", serve)
    assert callable(getattr(module, "run", None)), "还没有模型启动与失败处理"
    if not fault:
        module.run(root, tmp_path, 600)
        assert order == ["weights", "encoder", "guard", "load", "warmup", "listen"]
    else:
        with pytest.raises((RuntimeError, ValueError)):
            module.run(root, tmp_path, 600)
        assert "listen" not in order
        if fault in ("encoder", "restore", "weights"):
            assert "load" not in order


@pytest.mark.parametrize("lifetime", [0, -1, 86401, True, 1.5])
def test_lifetime_before_model_access(isolated, monkeypatch, tmp_path, lifetime):
    from knowledge.test.query import bge_probe
    module = _module()
    check = Mock(side_effect=AssertionError)
    monkeypatch.setattr(bge_probe, "check_models", check)
    assert callable(getattr(module, "run", None))
    with pytest.raises(ValueError):
        module.run(tmp_path, tmp_path, lifetime)
    check.assert_not_called()


def test_live_environment(isolated, tmp_path):
    module = _module()
    assert callable(getattr(module, "offline_environment", None))
    root = tmp_path / "weights"
    # 只验证继承范围，测试值本身不需要具备签名能力。
    env = module.offline_environment(root, tmp_path, {"PATH": "synthetic", "UNKNOWN_FIELD": "private",
                                                       "QUERY_SIGNING_KEY": "omit", "BGE_DEVICE": "cuda"})
    assert "QUERY_SIGNING_KEY" not in env and "UNKNOWN_FIELD" not in env
    assert env["BGE_RERANKER_DEVICE"] == "cpu" and env["BGE_RERANKER_FP16"] == "0"
    assert env["BGE_RERANKER_LARGE"] == str(root / "bge-reranker-large")
    assert env["PATH"] == "synthetic"
    assert env["HF_HUB_OFFLINE"] == env["TRANSFORMERS_OFFLINE"] == env["PYTHON_DOTENV_DISABLED"] == "1"
    assert env["LANGSMITH_TRACING"] == env["LANGCHAIN_TRACING_V2"] == "false"
    assert env["TMP"] == env["TEMP"] == env["HOME"] == str(tmp_path)
