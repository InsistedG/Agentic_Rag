"""使用 Mem0 OSS 保存明确选择。历史只在单次操作内保留，不执行自动抽取。"""
from contextlib import contextmanager
from importlib.metadata import version
import json
import os
import math
import re
from pathlib import Path
import sqlite3
import stat

from langchain_core.embeddings import Embeddings
from langchain_core.language_models.chat_models import BaseChatModel


class InferenceDisabled(BaseChatModel):
    """Mem0 的 LangChain 适配器要求模型对象，禁止它访问问答客户端或调用推断。"""

    @property
    def _llm_type(self):
        return "inference-disabled"

    def _generate(self, messages, **kwargs):
        raise RuntimeError("mem0_inference_disabled")


class LocalBGE(Embeddings):
    def embed_documents(self, texts):
        from knowledge.tools.embedding_utils import generate_hybrid_embeddings
        return generate_hybrid_embeddings(texts)["dense"]

    def embed_query(self, text):
        return self.embed_documents([text])[0]


def _secure_storage(client, root):
    # QdrantLocal 1.20.1 的存储布局。版本或目标变化时禁止写入。
    store = client.vector_store.client._client.collections["devices"].storage
    conn = store.storage
    path = root / "vectors" / "collection" / "devices" / "storage.sqlite"
    if (type(conn) is not sqlite3.Connection or conn.in_transaction or Path(store.location) != path
            or path.resolve(strict=True) != path or path.stat().st_nlink != 1
            or not stat.S_ISREG(path.lstat().st_mode)
            or conn.execute("PRAGMA database_list").fetchall() != [(0, "main", str(path))]):
        raise RuntimeError("unexpected_storage")
    conn.execute("PRAGMA secure_delete=ON").fetchall()
    if conn.execute("PRAGMA secure_delete").fetchone() != (1,):
        raise RuntimeError("insecure_storage")


class Mem0Devices:
    def __init__(self, root, embeddings, *, dimensions=1024):
        if (version("mem0ai") != "2.2.1" or version("qdrant-client") != "1.20.1"
                or os.environ.get("MEM0_TELEMETRY") != "False"):
            raise RuntimeError("invalid_mem0_environment")
        from mem0.memory import telemetry
        if telemetry.MEM0_TELEMETRY:
            raise RuntimeError("mem0_telemetry_enabled")
        self.root = root.resolve(strict=True)
        self.config = {
            "history_db_path": ":memory:",
            "llm": {"provider": "langchain", "config": {"model": InferenceDisabled()}},
            "embedder": {"provider": "langchain", "config": {"model": embeddings}},
            "vector_store": {"provider": "qdrant", "config": {
                "collection_name": "devices", "path": str(self.root / "vectors"),
                "embedding_model_dims": dimensions}},
        }
        with self._open():
            pass

    @contextmanager
    def _open(self):
        from mem0 import Memory

        client = Memory.from_config(self.config)
        try:
            _secure_storage(client, self.root)
            yield client
        finally:
            try:
                client.close()
            finally:
                client.vector_store.client.close()

    @staticmethod
    def _rows(client, owner, slot):
        rows = client.get_all(filters={"user_id": owner, "run_id": slot}, top_k=2)["results"]
        if type(rows) is not list or len(rows) > 1:
            raise RuntimeError("ambiguous_memory")
        for row in rows:
            if (row.get("user_id") != owner or row.get("run_id") != slot or row.get("role") != "user"
                    or type(row.get("id")) is not str or not row["id"] or type(row.get("memory")) is not str):
                raise RuntimeError("invalid_memory_scope")
        return rows

    def put(self, owner, slot, items):
        with self._open() as client:
            if self._rows(client, owner, slot):
                raise RuntimeError("duplicate_memory")
            text = json.dumps(items, ensure_ascii=False)
            client.add(text, user_id=owner, run_id=slot, infer=False)

    def get(self, owner, slot):
        with self._open() as client:
            rows = self._rows(client, owner, slot)
            return json.loads(rows[0]["memory"]) if rows else []

    def search_profile(self, owner, question):
        with self._open() as client:
            rows = client.search(question, filters={"user_id": owner}, top_k=12, threshold=0.1)["results"]
        if type(rows) is not list or len(rows) > 12:
            raise RuntimeError("invalid_search")
        seen, hits = set(), []
        for row in rows:
            slot, score = row.get("run_id"), row.get("score")
            if (row.get("user_id") != owner or row.get("role") != "user"
                    or type(slot) is not str or not re.fullmatch("[0-9a-f]{32}", slot) or slot in seen
                    or type(row.get("id")) is not str or not row["id"] or type(row.get("memory")) is not str
                    or type(score) not in (int, float) or not math.isfinite(score)):
                raise RuntimeError("invalid_search_scope")
            seen.add(slot)
            hits.append((slot, json.loads(row["memory"]), score))
        return hits

    def remove(self, owner, slot):
        with self._open() as client:
            for row in self._rows(client, owner, slot):
                client.delete(row["id"])
            if self._rows(client, owner, slot):
                raise RuntimeError("cleanup_pending")


def open_devices(root, catalog):
    from .device_memory import DeviceMemory

    root.mkdir(parents=True, exist_ok=True)
    os.environ.update(MEM0_TELEMETRY="False", MEM0_DIR=str(root / "sdk"))
    store = Mem0Devices(root, LocalBGE())
    return DeviceMemory(root / "heads.db", store, catalog)
