"""仅供显式请求的离线夹具，保留原有测试运行方式。"""
import os
import socket
from collections import Counter
from types import SimpleNamespace

import pytest

# 必须在导入图之前关闭环境中的自动追踪，避免后台线程在夹具退出后重试。
for flag in ("LANGSMITH_TRACING", "LANGCHAIN_TRACING_V2", "LANGCHAIN_TRACING"):
    os.environ[flag] = "false"
os.environ["PYTHON_DOTENV_DISABLED"] = "1"


@pytest.fixture
def isolated(monkeypatch):
    calls = []

    def denied(*args, **kwargs):
        calls.append("network")
        raise AssertionError("offline")

    original = socket.socket.connect

    def connect(sock, address):
        # Windows asyncio 用标准库的回环 socketpair 唤醒事件循环。
        import sys
        if sys._getframe(1).f_code is getattr(socket.socketpair, "__code__", None):
            return original(sock, address)
        denied()

    monkeypatch.setattr(socket.socket, "connect", connect)
    monkeypatch.setattr(socket, "getaddrinfo", denied)
    monkeypatch.setenv("QUERY_SIGNING_KEY", "test-only-" + "a" * 40)
    monkeypatch.setenv("QUERY_ORIGIN", "https://testserver")
    yield
    assert calls == []


@pytest.fixture
def replay(isolated, monkeypatch):
    from knowledge.processor.query_process.nodes.item_name_confirm import ItemNameConfirmNode
    from knowledge.processor.query_process.nodes.answer_output import AnswerOutputNode
    from knowledge.processor.query_process.nodes.search_embedding import SearchEmbeddingNode
    from knowledge.processor.query_process.nodes.search_embedding_hyde import SearchEmbeddingHydeNode
    from knowledge.processor.query_process.nodes.query_kg import QueryKgNode
    from knowledge.processor.query_process.nodes.web_search_mcp import WebSearchMcpNode
    from knowledge.tools import mongo_history_utils as history, reranker_utils, llm_utils

    observed = SimpleNamespace(count=Counter(), prompts=[], writes=[])
    def extract(self, query, *args, **kwargs):
        return {"item_names": [] if query == "?" else ["D"], "rewritten_query": query}

    def save(*args, **kwargs):
        observed.writes.append(kwargs.get("role"))
        return kwargs.get("message_id") or f"{len(observed.writes):024d}"

    def result(key, data):
        def process(self, state):
            observed.count[key] += 1
            return {key: data}
        return process

    def generate(prompt):
        observed.prompts.append(prompt)
        return SimpleNamespace(content="ok")

    monkeypatch.setattr(ItemNameConfirmNode, "_extract_item_names", extract)
    monkeypatch.setattr(ItemNameConfirmNode, "_vector_search", lambda self, names: [
        {"extracted_name": "D", "matches": [{"item_name": "D", "score": 0.97}]}
    ])
    monkeypatch.setattr(history, "save_chat_message", save)
    monkeypatch.setattr(history, "get_recent_messages", lambda *args, **kwargs: [])
    monkeypatch.setattr(ItemNameConfirmNode, "_load_long_term_memory", lambda *args: {})
    monkeypatch.setattr(AnswerOutputNode, "_update_long_term_memory", lambda *args: None)
    monkeypatch.setattr(SearchEmbeddingNode, "process", result("embedding_chunks", [
        {"entity": {"chunk_id": 41, "content": "SYNTH-A", "item_name": "D"}}
    ]))
    monkeypatch.setattr(SearchEmbeddingHydeNode, "process", result("hyde_embedding_chunks", []))
    monkeypatch.setattr(QueryKgNode, "process", result("kg_chunks", []))
    monkeypatch.setattr(WebSearchMcpNode, "process", result("web_search_docs", [
        {"url": "https://example.invalid/", "snippet": "SYNTH-W", "title": "W"},
        {"url": "https://example.invalid/", "snippet": "SYNTH-W", "title": "W"},
    ]))
    monkeypatch.setattr(reranker_utils, "get_reranker_model", lambda: None)
    monkeypatch.setattr(llm_utils, "get_llm_client", lambda *a, **kw: SimpleNamespace(
        invoke=generate, stream=lambda prompt: iter([generate(prompt)])))
    return observed


class SessionStore:
    """仅实现会话控制表用到的 Mongo 条件读写。"""
    def __init__(self):
        self.docs = {}

    def insert_one(self, doc):
        from copy import deepcopy
        assert doc["_id"] not in self.docs
        self.docs[doc["_id"]] = deepcopy(doc)

    def find_one(self, where):
        from copy import deepcopy
        doc = self.docs.get(where["_id"])
        if doc and all(doc.get(k) == v for k, v in where.items()):
            return deepcopy(doc)

    def update_one(self, where, update):
        doc = self.find_one(where)
        if doc:
            doc.update(update["$set"])
            self.docs[where["_id"]] = doc
        return SimpleNamespace(matched_count=int(bool(doc)))


@pytest.fixture
def controls(isolated, monkeypatch):
    from knowledge.tools import mongo_history_utils
    store = SessionStore()

    class DB:
        def __getitem__(self, name):
            if name == "query_sessions":
                return store
            assert name not in {"chat_message", "chat_memory_summary"}
            return self

    monkeypatch.setattr(mongo_history_utils, "_get_client", lambda: DB())
    return store
