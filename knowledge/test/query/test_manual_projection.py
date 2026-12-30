"""TEST-238 / SC-238 以实际请求列为准的合成 Milvus，经过三个取片节点与受控回执。"""
from time import monotonic

import pytest

from knowledge.processor.query_process.config import get_config
from knowledge.processor.query_process.nodes.query_kg import QueryKgNode
from knowledge.processor.query_process.nodes.search_embedding import SearchEmbeddingNode
from knowledge.processor.query_process.nodes.search_embedding_hyde import SearchEmbeddingHydeNode
from knowledge.processor.query_process.retrieval.evidence import build_pool
from knowledge.test.query.phase2_fixtures import IDS, Lab
from knowledge.test.query.test_agent_tools import action, run


class ProjectedLab(Lab):
    def __init__(self):
        super().__init__()
        self.columns = ("title", "snapshot", "version")
        self.requests = []
        self.extra = {}
        self.drop = set()

    def describe_collection(self, collection_name, **kwargs):
        self.requests.append(("describe", collection_name))
        return {"fields": [{"name": name} for name in self.columns]}

    def project(self, row, fields):
        self.requests.append(("fetch", tuple(fields)))
        source = dict(row, snapshot="older", version="rev1")
        return {**{key: source[key] for key in fields if key not in self.drop}, **self.extra}

    def hybrid_search(self, **kwargs):
        rows = super().hybrid_search(**kwargs)
        fields = kwargs["output_fields"]
        if kwargs["collection_name"] == "entities":
            self.requests.append(("entities", tuple(fields)))
        else:
            for hit in rows[0]:
                hit["entity"] = self.project(hit["entity"], fields)
        return rows

    def query(self, **kwargs):
        return [self.project(row, kwargs["output_fields"]) for row in super().query(**kwargs)]


@pytest.fixture(params=["embedding", "hyde", "kg"])
def tool(request):
    return request.param


@pytest.fixture
def lab(isolated, monkeypatch):
    client = ProjectedLab()
    client.install(monkeypatch)
    return client


@pytest.mark.parametrize("columns", [
    (), ("title",), ("snapshot",), ("version",), ("version", "snapshot"),
    ("title", "snapshot"), ("title", "version"), ("title", "snapshot", "version"),
])
def test_manual_projection(lab, tool, columns):
    """TEST-238 / SC-238 只做一次字段探测，实体对齐不携带原片限定。"""
    lab.columns = columns
    runner = run()
    row = runner.perform(*action(tool=tool))
    assert row.attempt.status == "ok"
    doc, = row.candidates
    assert doc.snapshot == ("older" if "snapshot" in columns else "")
    assert doc.version == ("rev1" if "version" in columns else "")
    assert bool(doc.title) == ("title" in columns)
    evidence, = build_pool(runner.request, [row]).evidence.values()
    assert evidence.snapshot == (doc.snapshot or "v3") and evidence.version == doc.version
    if tool == "kg":
        assert lab.requests.pop(0) == ("entities", ("entity_name", "item_name"))
    describe, fetch = lab.requests
    assert describe == ("describe", "chunks") and fetch[0] == "fetch"
    assert sorted(fetch[1]) == sorted(("item_name", "chunk_id", "content", *columns))
    assert lab.calls["kg_load" if tool == "kg" else tool] == 1


@pytest.mark.parametrize("key,value", [
    ("snapshot", "missing"), ("version", "missing"), ("snapshot", ""), ("snapshot", " "),
    ("snapshot", None), ("version", None), ("snapshot", False), ("version", 0),
    ("snapshot", []), ("version", {}), ("snapshot", 12), ("version", True),
])
def test_manual_projection_bad(lab, tool, key, value):
    """TEST-238 / SC-238 显式声明却未交付，禁止退回当前快照或无版本。"""
    if value == "missing":
        lab.drop.add(key)
    else:
        lab.extra[key] = value
    row = run().perform(*action(tool=tool))
    assert not row.candidates
    assert (row.attempt.status, row.attempt.reason) == ("error", "invalid_response")
    assert lab.calls["kg_load" if tool == "kg" else tool] == 1


@pytest.mark.parametrize("extra", [{}, {"snapshot": "older", "version": "v2"}])
def test_manual_projection_no_schema(monkeypatch, lab, tool, extra):
    """TEST-238 / SC-238 无描述接口沿用原请求，若返回额外的合法元数据仍保留。"""
    monkeypatch.delattr(ProjectedLab, "describe_collection")
    lab.extra = extra
    row = run().perform(*action(tool=tool))
    doc, = row.candidates
    assert (doc.snapshot, doc.version) == (extra.get("snapshot", ""), extra.get("version", ""))
    assert set(lab.requests[-1][1]) == {"chunk_id", "content", "title", "item_name"}


def test_manual_projection_unversioned(lab, tool):
    lab.extra = {"version": ""}
    row = run().perform(*action(tool=tool))
    doc, = row.candidates
    assert (doc.snapshot, doc.version) == ("older", "")


def test_manual_projection_legacy(lab, tool):
    """TEST-238 / SC-238 普通节点保持旧投影，避免流程间串用。"""
    if tool == "embedding":
        SearchEmbeddingNode(get_config()).process({"rewritten_query": "接口", "item_names": ["A1"]})
    elif tool == "hyde":
        SearchEmbeddingHydeNode(get_config())._search("接口", "SYNTH-HYPOTHESIS", ["A1"], "chunks")
    else:
        QueryKgNode(get_config())._fetch_chunk_texts([{"entity": {"chunk_id": IDS["A1"], "item_name": "A1"}}])
    order = ("title", "item_name") if tool == "kg" else ("item_name", "title")
    assert lab.requests == [("describe", "chunks"), ("fetch", ("chunk_id", "content", *order))]


@pytest.mark.parametrize("stop", ["expired", "cancel"])
def test_manual_projection_stop(monkeypatch, lab, tool, stop):
    """TEST-238 / SC-238 描述集合后没有授权或时间，不能再执行查询。"""
    now = monotonic()
    runner = run(clock=lambda: now)
    original = lab.describe_collection

    def stop_before_search(**kwargs):
        nonlocal now
        if stop == "expired":
            now += 30
        else:
            runner.cancelled.set()
        return original(**kwargs)

    monkeypatch.setattr(lab, "describe_collection", stop_before_search)
    if stop == "cancel":
        with pytest.raises(ValueError, match="cancelled"):
            runner.perform(*action(tool=tool))
    else:
        assert runner.perform(*action(tool=tool)).attempt.status == "timeout"
    assert lab.requests[-1] == ("describe", "chunks")
    assert not lab.calls["kg_load" if tool == "kg" else tool]


@pytest.mark.parametrize("schema", [
    {}, {"fields": {}}, {"fields": [{"name": "snapshot "}]}, {"fields": [{"name": None}]},
    {"fields": [{"name": ""}]}, {"fields": [{"name": "title"}, {"name": "title"}]},
])
def test_manual_projection_invalid_description(monkeypatch, lab, tool, schema):
    """TEST-238 / SC-238 无法判读的字段描述不能变成一次旧集合查询。"""
    monkeypatch.setattr(lab, "describe_collection", lambda **kwargs: schema)
    row = run().perform(*action(tool=tool))
    assert row.attempt.status == "error" and not row.candidates
    assert not any(kind == "fetch" for kind, _ in lab.requests)
