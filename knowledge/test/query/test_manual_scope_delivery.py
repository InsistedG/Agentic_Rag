"""手册适用范围的跨层对照。只替换工作台已有的合成客户端。"""
import re

from fastapi.testclient import TestClient
import pytest

from knowledge.processor.query_process.config import get_config
from knowledge.processor.query_process.retrieval.executor import Executor
from knowledge.test.query.agent_samples import SamplePlanner
from knowledge.test.query.decision_samples import DecisionLab
from knowledge.test.query.test_workbench_origins import FIELD, ORIGIN, _post
from knowledge.test.query.workbench_preview import create_preview


SINGLE = "A1 有哪些接口？"
PAIR = "对比 A1 和 B2 的接口"
CURRENT = "workbench-v1"
A1 = "A1 有两个 USB-A 接口和一个 HDMI 接口。"
FIELDS = ("chunk_id", "item_name", "content", "title", "snapshot", "version")


def _table(lab, case):
    """异快照和指定版本都是完整、可被旧规则采信的陈述，不能靠句式差异排除。"""
    def entry(item, text, snapshot=CURRENT, version=""):
        return dict(lab.entry(item, text), snapshot=snapshot, version=version)

    good = entry("A1", A1)
    prior = entry("A1", "A1 有九个 VGA 接口。", snapshot="workbench-v0")
    other = entry("A1", "A1 有三个 DP 接口。", version="edition-2")
    return {
        "M01": [prior, good],
        "M02": [other, good],
        "M03": [prior],
        "M04": [other],
        "M05": [good],
        "partial": [good, entry("B2", "B2 有五个 USB-A 接口。", snapshot="workbench-v0")],
        "same-id": [dict(other, chunk_id=good["chunk_id"]), good],
    }[case]


def _project_client(monkeypatch, lab, rows):
    # 复用工作台原始编码、查询过滤、排序和渠道计数。模拟数据库只返回请求的列。
    search, fetch = lab.hybrid_search, lab.query

    def describe(collection_name, **kwargs):
        assert collection_name == "chunks"
        lab.count("describe")
        return {"fields": [{"name": field} for field in FIELDS]}

    def project(row, options):
        return {name: row[name] for name in options["output_fields"]}

    def hybrid(**options):
        groups = search(**options)
        if options["collection_name"] == "chunks":
            for group in groups:
                for hit in group:
                    hit["entity"] = project(hit["entity"], options)
        return groups

    def query(**options):
        return [project(row, options) for row in fetch(**options)]

    def chapters(item, channel):
        return [r["content"] for r in rows if r["item_name"] == item]

    def manual(item, text):
        return next(r.copy() for r in rows if (r["item_name"], r["content"]) == (item, text))

    monkeypatch.setattr(lab, "describe_collection", describe, raising=False)
    monkeypatch.setattr(lab, "catalog", chapters)
    monkeypatch.setattr(lab, "entry", manual)
    monkeypatch.setattr(lab, "hybrid_search", hybrid)
    monkeypatch.setattr(lab, "query", query)


@pytest.mark.parametrize("stream", [False, True], ids=["sync", "sse"])
@pytest.mark.parametrize("case", ["M01", "M02", "M03", "M04", "M05", "partial", "same-id"])
def test_manual_scope_delivery(isolated, monkeypatch, case, stream):
    """TEST-240 / SC-240 单槽取片、两品局部缺证及同号异版。复原后同一客户端继续使用。"""
    install = DecisionLab.install

    def single_slot(self, patch):
        install(self, patch)
        patch.setattr(get_config(), "rrf_max_results", 1)

    monkeypatch.setattr(DecisionLab, "install", single_slot)
    app = create_preview(monkeypatch, ORIGIN)
    lab = app.state.lab
    rows = _table(lab, case)
    current = _table(lab, "M05")
    cid = str(current[0]["chunk_id"])
    _project_client(monkeypatch, lab, rows)

    def observe(cls, method, key):
        original = getattr(cls, method)

        def measured(*args, **kwargs):
            lab.count(key)
            return original(*args, **kwargs)

        monkeypatch.setattr(cls, method, measured)

    observe(Executor, "execute", "execute")
    observe(SamplePlanner, "invoke", "plan")
    with TestClient(app, base_url=ORIGIN, headers={"Origin": ORIGIN}) as client:
        row = _post(client, stream, PAIR if case == "partial" else SINGLE)
        calls = lab.calls.copy()
        rows[:] = current
        recovered = _post(client, stream, SINGLE)

    keys = ("embedding", "hyde", "kg_load", "plan", "execute", "describe")
    counts = tuple(calls[k] for k in keys)
    refs = re.findall(r"〔(\w+) · 原片 (-?[0-9]+)〕", row["answer"])
    print("MANUAL", case, "sse" if stream else "sync", row["outcome"], counts, refs,
          "current" if A1 in row["answer"] else "other" if refs else "none", recovered["outcome"])
    expected = [{"item": "A1", "chunk_id": cid, "hits": [{"channel": "embedding", "round": 1}]}]
    assert recovered["status"] == "completed" and recovered["outcome"] == "facts"
    assert recovered[FIELD] == expected and A1 in recovered["answer"]
    assert tuple((lab.calls - calls)[k] for k in keys) == (1, 0, 0, 0, 1, 1)
    assert row["status"] == "completed" and not row["error"] and "答案已核验" in row["done_list"]
    assert not any(calls[k] for k in ("resolve_model", "item_match", "answer", "forbidden_storage"))
    assert all(value not in str(row) for value in (
        "workbench-v0", CURRENT, "edition-2", "九个 VGA", "三个 DP", "五个 USB-A"))
    if case in ("M03", "M04"):
        assert row["outcome"] == "unknown" and "A1 的接口未找到适用依据" in row["answer"]
        assert not refs and FIELD not in row and counts == (1, 1, 0, 0, 2, 2)
    else:
        assert refs == [("A1", cid)] and row[FIELD] == expected and A1 in row["answer"]
        if case == "partial":
            assert row["outcome"] == "unknown" and "B2 的接口未找到适用依据" in row["answer"]
            assert counts == (2, 1, 0, 1, 3, 3)
        else:
            assert row["outcome"] == "facts" and row["answer"] == recovered["answer"]
            assert counts == (1, 0, 0, 0, 1, 1)
