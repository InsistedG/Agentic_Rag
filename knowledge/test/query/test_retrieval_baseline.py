"""四路检索使用固定客户端或节点替身。"""
import pytest
from knowledge.processor.query_process.config import QueryConfig
from knowledge.processor.query_process.nodes.rrf import RrfNode
from knowledge.processor.query_process.nodes.query_kg import QueryKgNode
from knowledge.processor.query_process.nodes.search_embedding import SearchEmbeddingNode
from knowledge.processor.query_process.nodes.search_embedding_hyde import SearchEmbeddingHydeNode
from knowledge.tools import milvus_utils as mv


def test_limits(isolated, monkeypatch):
    """TEST-016 / SC-016 校验 ANN 和返回 K。"""
    from knowledge.tools import embedding_utils as enc
    seen = []
    monkeypatch.setattr(enc, "generate_hybrid_embeddings", lambda *a: {"dense": [[]], "sparse": [{}]})
    monkeypatch.setattr(mv, "get_milvus_client", lambda: object())
    monkeypatch.setattr(mv, "build_hybrid_search_requests", lambda **kw: seen.append(kw["top_k"]) or [])
    monkeypatch.setattr(mv, "execute_hybrid_search", lambda **kw: seen.append(kw["top_k"]) or [[]])
    monkeypatch.setattr(SearchEmbeddingHydeNode, "_generate_hyde_doc", lambda *a: "hypothesis")
    cfg = QueryConfig()
    for enabled in (False, True):
        cfg.use_search_limits = enabled
        cfg.embedding_search_limit, cfg.hyde_search_limit = 7, 13
        for cls in (SearchEmbeddingNode, SearchEmbeddingHydeNode):
            cls(cfg).process({"rewritten_query": "D"})
    assert seen == [10, 10, 10, 10, 7, 7, 13, 13]
    cfg.embedding_search_limit = 0
    with pytest.raises(ValueError):
        SearchEmbeddingNode(cfg).process({"rewritten_query": "D"})
    assert len(seen) == 8


def local(cid, **kw):
    return {"chunk_id": cid, "content": "text", **kw}


def test_identity(isolated):
    """TEST-017 / SC-017 不同 ID 表示与跨快照。"""
    out = RrfNode().process({"embedding_chunks": [
        {"entity": local(41, item_name="D", snapshot="a")}, local(41, snapshot="b")],
        "kg_chunks": [local("41", snapshot="a", title="spec")]})["rrf_chunks"]
    assert {r["snapshot"] for r in out} == {"a", "b"}
    a = next(r for r in out if r["snapshot"] == "a")
    assert a["title"] == "spec" and a["item_name"] == "D" and a["chunk_id"] == "41"


def test_invalid_kg_refs(isolated, monkeypatch, caplog):
    """TEST-018 / SC-018 只传可用整数，错误按条统计。"""
    seen = []
    monkeypatch.setattr(mv, "get_milvus_client", lambda: object())
    monkeypatch.setattr(mv, "fetch_chunks_by_ids",
                        lambda **kw: seen.extend(kw["chunk_ids"]) or [local(41)])
    hits = [{"entity": {"chunk_id": v}} for v in ["bad", 2**63, 1.2, True, "41", "42"]]
    rows = QueryKgNode()._fetch_chunk_texts(hits)
    assert sorted(seen) == [41, 42]
    assert [r["chunk_id"] for r in rows] == ["41"]
    assert "invalid=4" in caplog.text and "missing=1" in caplog.text


def test_rrf_votes(isolated):
    """TEST-019 / SC-019 单路一票，跨路贡献保持。"""
    cfg = QueryConfig(rrf_k=60, rrf_kg_weight=0.5)
    state = {"embedding_chunks": [local(1), local(1)],
             "kg_chunks": [local(2), local("1")],
             "web_search_docs": [{"url": "https://example.invalid", "snippet": "W"}]}
    for weight in (0.01, 2):
        cfg.rrf_web_weight = weight
        rows = RrfNode(cfg).process(state)["rrf_chunks"]
        row = next(r for r in rows if r["chunk_id"] == "1")
        assert row.get("rrf_score") == pytest.approx(1 / 61 + 0.5 / 62)
        assert row["contributions"]["kg"]["rank"] == 2
        web = next(r for r in rows if r.get("source") == "web")
        assert web["rrf_score"] == pytest.approx(weight / 61)
        assert RrfNode(cfg).process(state)["rrf_chunks"] == rows


def test_web_keys(isolated):
    """TEST-020 / SC-020 缺 URL 的不同正文不可折叠。"""
    docs = [{"url": "u", "snippet": "A"}, {"url": "u", "snippet": "A"},
            {"snippet": "B"}, {"snippet": "C"}, {"url": "v", "snippet": " "}]
    rows = RrfNode().process({"web_search_docs": docs})["rrf_chunks"]
    assert {r.get("content") for r in rows} == {"A", "B", "C"}
    assert len(rows) == len({r["chunk_id"] for r in rows}) == 3
    assert rows[0]["contributions"]["web"]["rank"] == 1


def test_only_fused(isolated, monkeypatch):
    """TEST-021 / SC-021 截断不能被绕过，模型降级保持原序。"""
    from knowledge.processor.query_process.nodes.rerank import RerankNode
    from knowledge.tools import reranker_utils
    monkeypatch.setattr(reranker_utils, "get_reranker_model", lambda: None)
    cfg = QueryConfig(rrf_max_results=1)
    web = [{"snippet": "W", "url": "u"}] * 2
    for docs, websites, expected in [([local(1)], web, "text"), ([], web, "W"), ([local(1)], [], "text")]:
        state = {"embedding_chunks": docs, "web_search_docs": websites, "original_query": "D"}
        state.update(RrfNode(cfg).process(state))
        rows = RerankNode(cfg).process(state)["reranked_docs"]
        assert [r["text"] for r in rows] == [expected]
        assert rows[0]["score"] is None and rows[0]["rrf_score"] > 0


def test_timeout_keeps_local(replay, monkeypatch):
    """TEST-025 / SC-025 有界等待、迟到结果无效，保留正常分支。"""
    from threading import Event
    from knowledge.processor.query_process.config import get_config
    from knowledge.processor.query_process.main_graph import query_app
    from knowledge.processor.query_process.nodes.web_search_mcp import WebSearchMcpNode

    release, finished = Event(), Event()

    def slow(self, state):
        release.wait(1)
        finished.set()
        return {"web_search_docs": [{"snippet": "late"}]}

    monkeypatch.setattr(get_config(), "web_timeout_s", 0.05, raising=False)
    monkeypatch.setattr(WebSearchMcpNode, "process", slow)
    try:
        result = query_app.invoke({"original_query": "D", "evaluation": True})
        assert not finished.is_set()
        assert result["web_status"]["status"] == "timeout"
        assert result["web_status"]["elapsed_ms"] >= 0
        assert result["answer"] == "ok" and "late" not in replay.prompts[0]
    finally:
        release.set()
        assert finished.wait(2)
    assert not result.get("web_search_docs")


@pytest.mark.parametrize("status,expected", [
    ("empty", "insufficient"), ("error", "failed"), ("timeout", "failed"),
    ("skipped", "failed"), ("partial_failure", "failed")])
def test_empty_matrix(replay, status, expected):
    """TEST-026 / SC-026 正常空、全错及空伴失败均禁止无依据生成。"""
    from knowledge.processor.query_process.nodes.answer_output import AnswerOutputNode
    state = {f"{name}_status": {"status": status}
             for name in ("embedding", "hyde", "kg", "web")}
    if status == "partial_failure":
        state["kg_status"]["status"] = "error"
        for key in ("embedding_status", "hyde_status", "web_status"):
            state[key]["status"] = "empty"
    result = AnswerOutputNode().process(dict(state, evaluation=True, hyde_doc="fake", kg_triples=["fake"]))
    assert result.get("outcome") == expected and not replay.prompts


def test_web_policy(isolated, monkeypatch):
    """TEST-027 / SC-027 只外发显式许可的公开问题，不转发记忆改写。"""
    from knowledge.processor.query_process.nodes.web_search_mcp import WebSearchMcpNode
    calls = []

    async def fake(query):
        calls.append(query)
        return {"pages": []}

    cfg = QueryConfig()
    node = WebSearchMcpNode(cfg)
    monkeypatch.setattr(node, "_mcp_call", fake)
    q = {"rewritten_query": "public", "original_query": "public"}
    node.process(q)
    cfg.web_public_queries = ("public",)
    node.process(dict(q, rewritten_query="private"))
    node.process(dict(q, original_query="private"))
    assert calls == []
    node.process(dict(q, history=[{"text": "private"}]))
    assert calls == ["public"]


def test_mcp_cleanup(isolated, monkeypatch):
    """TEST-025 / SC-025 连接失败仍清理。"""
    import sys
    from types import SimpleNamespace
    from knowledge.processor.query_process.nodes.web_search_mcp import WebSearchMcpNode
    calls = []

    class Client:
        async def connect(self):
            raise TimeoutError()

        async def cleanup(self):
            calls.append("done")

    monkeypatch.setitem(sys.modules, "agents.mcp",
                        SimpleNamespace(MCPServerStreamableHttp=lambda **kw: Client()))
    cfg = QueryConfig()
    cfg.web_public_queries = ("public",)
    result = WebSearchMcpNode(cfg)({"original_query": "public", "rewritten_query": "public"})
    assert calls == ["done"]
    assert result.get("web_status", {}).get("status") == "timeout"


def test_rank_positions_and_schema(isolated, monkeypatch):
    """TEST-017、TEST-019 / SC-017、SC-019 旧集合、原始位次与十进制规范化。"""
    from types import SimpleNamespace
    captured = []
    fake = SimpleNamespace(describe_collection=lambda **kw: {"fields": [{"name": "chunk_id"}]},
                           hybrid_search=lambda **kw: captured.append(kw) or [[]])
    mv.execute_hybrid_search(fake, "fixture", [], (.5, .5), top_k=7, output_fields=["chunk_id", "title"])
    assert captured[0]["output_fields"] == ["chunk_id"] and captured[0]["limit"] == 7
    rows = RrfNode().process({"embedding_chunks": [None, local(41)], "kg_chunks": [local("0041")],
                              "web_search_docs": [{"snippet": " "}, {"snippet": "W"}]})["rrf_chunks"]
    assert len(rows) == 2 and rows[0]["chunk_id"] == "41"
    assert rows[0]["contributions"]["embedding"]["rank"] == 2
    assert rows[1]["contributions"]["web"]["rank"] == 2


def test_branch_deadline_and_cleanup(isolated, monkeypatch):
    """TEST-025、TEST-027 / SC-025、SC-027 成功清理、拒绝原因、总截止早于分支。"""
    import sys
    from types import SimpleNamespace
    from knowledge.processor.query_process.nodes.web_search_mcp import WebSearchMcpNode
    calls = []
    class Client:
        async def connect(self):
            calls.append("connect")

        async def call_tool(self, **kw):
            assert kw["arguments"] == {"query": "compatible", "count": 5}
            calls.append("search")
            return SimpleNamespace(content=[SimpleNamespace(text='{"pages":[{"snippet":"W"}]}')])

        async def cleanup(self):
            calls.append("cleanup")
    monkeypatch.setitem(sys.modules, "agents.mcp", SimpleNamespace(MCPServerStreamableHttp=lambda **kw: Client()))
    cfg = QueryConfig()
    node = WebSearchMcpNode(cfg)
    args = dict(original_query="compatible", rewritten_query="compatible")
    denied = node(args)
    assert denied["web_status"].get("reason") == "web_not_allowed"
    cfg.web_public_queries = ("compatible",)
    assert node(dict(args, retrieval_deadline=0))["web_status"]["status"] == "timeout"
    assert not calls
    assert node(args)["web_status"]["status"] == "ok"
    assert calls == ["connect", "search", "cleanup"]


def test_unbacked_relation(replay):
    """TEST-026 / SC-026 图谱回查无可用原文时只用另一路的正文。"""
    from knowledge.processor.query_process.nodes.answer_output import AnswerOutputNode
    data = AnswerOutputNode().process(dict(
        original_query="D", evaluation=True, embedding_status={"status": "ok"},
        kg_status={"status": "empty"}, kg_triples=["unsupported-synthetic-relation"],
        reranked_docs=[{"source": "local", "chunk_id": "41", "text": "SYNTH-A"}]))
    assert data["answer"] == "ok" and "SYNTH-A" in replay.prompts[-1]
    assert "unsupported-synthetic-relation" not in replay.prompts[-1]
    assert data["omitted"]["relations"] == 1


def test_rerank_boundary(isolated, monkeypatch):
    """TEST-021 / SC-021 捕获模型输入，短分数列表按模型不可用降级。"""
    from knowledge.processor.query_process.nodes.rerank import RerankNode
    from knowledge.tools import reranker_utils
    pairs = []
    class Model:
        scores = [0.1, 0.9]
        def compute_score(self, inputs):
            pairs.append(inputs)
            return self.scores
    model = Model()
    monkeypatch.setattr(reranker_utils, "get_reranker_model", lambda: model)
    cfg = QueryConfig(rrf_max_results=2)
    state = dict(original_query="D", embedding_chunks=[local(1, title="t"), local(2, content="B")],
                 web_search_docs=[{"snippet": "excluded", "url": "u"}])
    state.update(RrfNode(cfg).process(state))
    ranked = RerankNode(cfg).process(state)["reranked_docs"]
    assert pairs == [[["D", "text"], ["D", "B"]]]
    assert ranked[0]["score"] == 0.9 and ranked[1]["title"] == "t"
    model.scores = [0.9]
    degraded = RerankNode(cfg).process(state)["reranked_docs"]
    assert [d["chunk_id"] for d in degraded] == ["1", "2"] and all(d["score"] is None for d in degraded)
