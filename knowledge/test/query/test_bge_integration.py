"""TEST-565 / SC-565 · 只在显式实例切换，旧入口、Mem0、时限均沿用原约定。"""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
import sys

import pytest

from knowledge.api import isolated_manual as isolated_api, live_manual
from knowledge.processor.query_process.base import bounded_call
from knowledge.processor.query_process.memory.mem0_devices import LocalBGE
from knowledge.tools import bge_runtime as rt, embedding_utils as emb, reranker_utils as rerank
from knowledge.tools.bge_process import Unavailable
from knowledge.test.query.test_bge_recovery import Worker, PAIR
from knowledge.test.query.test_bge_protocol import vector


class Models(Worker):
    def call(self, action, data, timeout=None):
        self.calls.append((action, data, timeout))
        if action == "rank":
            return [len(pair[1]) for pair in data]
        return {"dense": [vector()["dense"][0] for _ in data],
                "sparse": [{5: 1.} for _ in data]}


@pytest.fixture
def original(isolated, monkeypatch):
    class Matrix:
        shape = [1]
        indptr = [0, 1]
        @property
        def data(self):
            import numpy as np
            return np.array([1.])
        @property
        def indices(self):
            import numpy as np
            return np.array([4])
    local = SimpleNamespace(encode_queries=lambda rows: dict(dense=[[7]], sparse=Matrix()))
    ranker = SimpleNamespace(compute_score=lambda rows: [-1] * len(rows))
    monkeypatch.setattr(emb, "_bge_m3", local)
    monkeypatch.setattr(rerank, "_reranker", ranker)
    return local, ranker


def test_default_preserves_singletons(original):
    assert rt.current() is None
    assert emb.generate_hybrid_embeddings(["工作"])["dense"] == [[7]]
    assert rerank.get_reranker_model() is original[1]
    assert LocalBGE().embed_query("偏好") == [7]


def test_scope_does_not_rebind_original_models(original):
    """TEST-565 / SC-565 · 仅切换独立实例，验证嵌入、重排与记忆入口。"""
    worker = Models()
    runtime = rt.Runtime(lambda: worker)
    with rt.use(runtime):
        assert rt.current() is runtime
        assert emb.generate_hybrid_embeddings(["工作"])["sparse"] == [{5: 1}]
        rank = rerank.get_reranker_model()
        assert rank.compute_score(PAIR) == [6]
        assert LocalBGE().embed_documents(["a", "b"]) == [[.125] * 1024] * 2
        assert LocalBGE().embed_query("偏好") == [.125] * 1024
        assert [c[0] for c in worker.calls] == ["embed", "rank", "embed", "embed"]
        assert all(c[2] is None for c in worker.calls)
        assert (emb._bge_m3, rerank._reranker) == original
    assert worker.closed.is_set() and rt.current() is None
    assert rerank.get_reranker_model() is original[1]
    assert LocalBGE().embed_query("偏好") == [7]
    with pytest.raises(Unavailable):
        rank.compute_score(PAIR)


@pytest.mark.parametrize("action", ["rank", "embed"])
def test_propagate_original_tool_deadline(original, action):
    worker = Models()
    with rt.use(rt.Runtime(lambda: worker)):
        result = bounded_call(lambda: rerank.get_reranker_model().compute_score(PAIR) if action == "rank"
                              else emb.generate_hybrid_embeddings(["工具"]), 4.5, clock=lambda: 2.)
        assert result and worker.calls[-1][::2] == (action, 2.5)


@pytest.mark.parametrize("action", ["rank", "embed"])
def test_expired_tool_never_calls_worker(original, action):
    from knowledge.tools.milvus_utils import query_clock, query_deadline
    worker = Models()
    with rt.use(rt.Runtime(lambda: worker)) as runtime:
        clock = query_clock.set(lambda: 9.)
        deadline = query_deadline.set(9.)
        try:
            with pytest.raises(TimeoutError):
                if action == "rank":
                    rerank.get_reranker_model().compute_score(PAIR)
                else:
                    emb.generate_hybrid_embeddings(["x"])
        finally:
            query_deadline.reset(deadline)
            query_clock.reset(clock)
        assert not worker.calls and runtime.snapshot()["failures"] == 0


def test_only_one_runtime_per_service_process(original):
    first, second = Models(), Models()
    with rt.use(rt.Runtime(lambda: first)) as runtime:
        def overlap():
            with rt.use(rt.Runtime(lambda: second)):
                pass
        with ThreadPoolExecutor(1) as pool:
            with pytest.raises(Unavailable):
                pool.submit(overlap).result(1)
            assert pool.submit(rt.current).result(1) is runtime
        assert not second.started.is_set() and not first.closed.is_set()
    assert first.closed.is_set() and rt.current() is None


def test_failed_start_is_unbound(original):
    with pytest.raises(Unavailable):
        with rt.use(rt.Runtime(lambda: Worker(startup="fail"))):
            pytest.fail("cannot enter")
    assert rt.current() is None
    with rt.use(rt.Runtime(lambda: Models())):
        assert rt.current() is not None


def test_stopped_worker_never_uses_local_fallback(original):
    with rt.use(rt.Runtime(lambda: Models())) as runtime:
        runtime.close()
        with pytest.raises(Unavailable):
            rerank.get_reranker_model().compute_score(PAIR)
        with pytest.raises(Unavailable):
            emb.generate_hybrid_embeddings(["a"])


@pytest.mark.parametrize("interrupt", [False, True])
def test_preview_wrapper_delegates_without_passing_other_config(tmp_path, monkeypatch, original, interrupt):
    import dotenv
    worker, received = Models(), []
    def make(settings):
        assert "MILVUS_URL" not in settings and "DEEPSEEK_API_KEY" not in settings
        assert settings["BGE_M3_PATH"] == str(tmp_path)
        received.append("build")
        return worker
    argv = ["manual", "--config", str(tmp_path/"config"), "--memory-dir", "storage", "--run-dir", "runs"]
    config = dict(BGE_M3_PATH=str(tmp_path), BGE_RERANKER_LARGE=str(tmp_path),
                  MILVUS_URL="no", DEEPSEEK_API_KEY="no")
    def main():
        assert sys.argv == argv
        assert worker.started.is_set() and rt.current() is not None
        received.append("main")
        if interrupt:
            raise SystemExit("done")
    monkeypatch.setattr(sys, "argv", list(argv))
    monkeypatch.setattr(dotenv, "dotenv_values", lambda *args, **kwargs: config)
    monkeypatch.setattr(isolated_api, "LocalProcess", make)
    monkeypatch.setattr(live_manual, "main", main)
    if interrupt:
        with pytest.raises(SystemExit, match="done"):
            isolated_api.main()
    else:
        isolated_api.main()
    assert received == ["build", "main"]
    assert worker.closed.is_set() and rt.current() is None


def test_launcher_defaults_to_unmodified_entry():
    path = Path(__file__).resolve().parents[3] / "start-deepseek-preview.ps1"
    launcher = path.read_text(encoding="utf-8-sig")
    assert "[switch]$IsolateBge" in launcher
    assert "if ($IsolateBge) { 'knowledge.api.isolated_manual' } else { 'knowledge.api.live_manual' }" in launcher
    assert "-m $module --config $config @memoryArgs @runArgs" in launcher
