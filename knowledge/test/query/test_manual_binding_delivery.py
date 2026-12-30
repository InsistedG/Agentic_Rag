"""TEST-243 / SC-243 对照原单轮工厂和服务端按商品绑定的工作台。"""
import re

import pytest

from knowledge.api.app import create_agent_app
from knowledge.processor.query_process.agent.catalog import B1Catalog
from knowledge.processor.query_process.agent.graph import AgentGraph
from knowledge.processor.query_process.config import get_config
from knowledge.processor.query_process.retrieval.executor import Executor
from knowledge.processor.query_process.retrieval.registry import Registry
from knowledge.services.agent_query_service import AgentQueryService
from knowledge.test.query.agent_samples import SamplePlanner
from knowledge.test.query.decision_samples import DecisionLab
from knowledge.test.query.phase2_fixtures import install_stores
from knowledge.test.query.test_manual_scope_delivery import A1, CURRENT, PAIR, SINGLE, _project_client
from knowledge.test.query.test_query_delivery import browser, events
from knowledge.test.query.test_workbench_origins import FIELD, PREFER, _post


CASES = {
    "V01": ("edition-1", 1),
    "V02": ("edition-2", 2),
    "V03": ("edition-3", None),
    "V04": (None, 0),
    "V05": ("edition-1", None),
}
HIDDEN = ("edition-", "workbench-v", "manual_versions")
SOURCES = ("embedding", "hyde", "kg_load", "plan", "execute", "describe")


@pytest.fixture
def manuals(isolated, monkeypatch):
    lab = DecisionLab()
    lab.install(monkeypatch)
    install_stores(monkeypatch, lab)
    monkeypatch.setattr(get_config(), "rrf_max_results", 1)
    rows = [dict(lab.entry("A1", text), snapshot=CURRENT, version=edition) for text, edition in (
        (A1, ""), ("A1 有一个 VGA 接口。", "edition-1"), ("A1 有三个 DP 接口。", "edition-2"),
    )]
    _project_client(monkeypatch, lab, rows)
    paths = []
    invoke, plan, execute = AgentGraph.invoke, SamplePlanner.invoke, Executor.execute

    def route(graph, intent):
        result = invoke(graph, intent)
        paths.append(result["decision"]["path"])
        return result

    def planner(self, messages):
        lab.count("plan")
        return plan(self, messages)

    def run(*args, **kwargs):
        lab.count("execute")
        return execute(*args, **kwargs)

    monkeypatch.setattr(AgentGraph, "invoke", route)
    monkeypatch.setattr(SamplePlanner, "invoke", planner)
    monkeypatch.setattr(Executor, "execute", run)
    yield lab, rows, paths
    assert not any(lab.calls[k] for k in ("write_user", "write_assistant", "history_reads",
                                          "forbidden_storage", "resolve_model", "item_match", "answer"))


def _host(**options):
    catalog = B1Catalog(interfaces=("A1", "B2"))
    service = AgentQueryService(catalog=catalog, registry=Registry(get_config()),
                                snapshot=CURRENT, planner=SamplePlanner(), **options)
    return create_agent_app(service=service, public_catalog=catalog, simulated=True, show_origins=True)


def _check(row, docs, index, *, partial=False, origins=True):
    assert row["status"] == "completed" and not row["error"] and "答案已核验" in row["done_list"]
    assert not any(marker in str(row) for marker in HIDDEN)
    answer = row["answer"]
    assert all(doc["content"] not in answer for i, doc in enumerate(docs) if i != index)
    refs = re.findall(r"〔(\w+) · 原片 (-?[0-9]+)〕", answer)
    if index is None:
        assert row["outcome"] == "unknown" and "A1 的接口未找到适用依据" in answer
        assert not refs and FIELD not in row
        return
    cid = str(docs[index]["chunk_id"])
    assert refs == [("A1", cid)] and docs[index]["content"] in answer
    if partial:
        assert row["outcome"] == "unknown" and "B2 的接口未找到适用依据" in answer
    else:
        assert row["outcome"] == "facts"
    if origins:
        assert row[FIELD] == [{"item": "A1", "chunk_id": cid, "hits": [{"channel": "embedding", "round": 1}]}]
    else:
        assert FIELD not in row


@pytest.mark.parametrize("stream", [False, True], ids=["sync", "sse"])
@pytest.mark.parametrize("case", CASES)
@pytest.mark.parametrize("configured", [False, True], ids=["unbound", "configured"])
def test_manual_binding_delivery(manuals, case, stream, configured):
    """TEST-243 / SC-243 无参数对照独立运行。缺少参数支持时让构造失败直接暴露。"""
    lab, rows, paths = manuals
    edition, index = CASES[case]
    if case == "V05":
        rows[1]["snapshot"] = "workbench-v0"
    if configured:
        app = _host(manual_versions={"A1": edition} if edition else None)
    else:
        app = _host()
        index = 0
    with browser(app) as client:
        row = _post(client, stream, SINGLE)
        first = lab.calls.copy()
        plain = _post(client, stream, SINGLE, prefer=())
    counts = tuple(first[k] for k in SOURCES)
    print("EDITION", "configured" if configured else "unbound", case, "sse" if stream else "sync",
          paths[0], row["outcome"], counts, [r["chunk_id"] for r in row.get(FIELD, [])])
    assert paths == ["fast", "fast"]
    assert lab.calls - first == first
    assert counts == ((1, 1, 0, 0, 2, 2) if index is None else (1, 0, 0, 0, 1, 1))
    _check(row, rows, index)
    _check(plain, rows, index, origins=False)
    assert plain["answer"] == row["answer"]


def _override(client, stream, edition, sid=None):
    payload = {"query": SINGLE, "session_id": sid, "is_stream": stream, "manual_versions": {"A1": edition},
               "version": edition, "versions": {"A1": edition}, "snapshot": "workbench-v0"}
    response = client.post("/query", headers={"Prefer": PREFER}, json=payload)
    assert response.status_code == 200 and not any(marker in response.text for marker in HIDDEN)
    data = response.json()
    new_sid = data["session_id"]
    assert not sid or new_sid == sid
    if stream:
        frames = events(client.get("/stream/" + data["task_id"]))
        assert not any(marker in str(frames) for marker in HIDDEN)
        assert [name for name, _ in frames].count("final") == 1 and frames[-1][0] == "final"
        assert FIELD not in str(frames[:-1]) and "原片" not in str(frames[:-1])
        data = frames[-1][1]
    return data, new_sid


@pytest.mark.parametrize("stream", [False, True], ids=["sync", "sse"])
def test_manual_binding_delivery_isolation(manuals, stream):
    """TEST-243 / SC-243 同一批资料、不同服务绑定。客户端附带版本、跨轮重复均不改变结果。"""
    lab, rows, paths = manuals
    first = _host(manual_versions={"A1": "edition-1"})
    second = _host(manual_versions={"A1": "edition-2"})
    with browser(first) as one, browser(second) as two, browser(_host()) as default:
        pages = [client.get("/front/chat.html") for client in (one, two, default)]
        assert all(p.status_code == 200 and p.content == pages[0].content for p in pages)
        assert not any(marker in pages[0].text for marker in HIDDEN)
        row, sid = _override(one, stream, "edition-2")
        _check(row, rows, 1)
        row, _ = _override(two, stream, "edition-1")
        _check(row, rows, 2)
        row, _ = _override(default, stream, "edition-1")
        _check(row, rows, 0)
        row, _ = _override(one, not stream, "", sid)
        _check(row, rows, 1)
    assert paths == ["fast"] * 4 and tuple(lab.calls[k] for k in SOURCES) == (4, 0, 0, 0, 4, 4)


@pytest.mark.parametrize("stream", [False, True], ids=["sync", "sse"])
def test_manual_binding_delivery_partial(manuals, stream):
    """TEST-243 / SC-243 A1 的手册版本不能让未绑定的 B2 自动采信同版资料。"""
    lab, rows, paths = manuals
    rows.append(dict(DecisionLab.entry("B2", "B2 有五个 HDMI 接口。"), snapshot=CURRENT, version="edition-1"))
    with browser(_host(manual_versions={"A1": "edition-1"})) as client:
        row = _post(client, stream, PAIR)
    _check(row, rows, 1, partial=True)
    assert paths == ["agentic"] and tuple(lab.calls[k] for k in SOURCES) == (2, 1, 0, 1, 3, 3)


@pytest.mark.parametrize("stream", [True, False])
def test_manual_binding_delivery_parallel(manuals, monkeypatch, stream):
    """TEST-243 / SC-243 让三个实例的图确实相遇，不能借用同进程其他查询的版本。"""
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    lab, rows, paths = manuals
    meeting = Barrier(3, timeout=8)
    invoke = AgentGraph.invoke

    def together(graph, intent):
        meeting.wait()
        return invoke(graph, intent)

    monkeypatch.setattr(AgentGraph, "invoke", together)
    apps = [_host(), _host(manual_versions={"A1": "edition-1"}), _host(manual_versions={"A1": "edition-2"})]

    def ask(app):
        with browser(app) as client:
            return _post(client, stream, SINGLE)

    with ThreadPoolExecutor(max_workers=3) as pool:
        for idx, row in enumerate(pool.map(ask, apps)):
            _check(row, rows, idx)
    assert paths == ["fast"] * 3 and tuple(lab.calls[k] for k in SOURCES) == (3, 0, 0, 0, 3, 3)
