"""TEST-327 / SC-327 交付实验的离线反例。真实 ASGI 与图，向量库及模型为替身。"""
from collections import Counter
from importlib.util import find_spec
import json
from threading import Lock
from types import SimpleNamespace
from unittest.mock import Mock

from fastapi.testclient import TestClient
import httpx
import pytest

from knowledge.processor.query_process.agent.planning import search_text
from knowledge.test.query import bge_live_preview, bge_terminal
from knowledge.test.query.bge_bindings import hyde_text
from knowledge.test.query.bge_cases import cases
from knowledge.test.query.bge_live_index import LiveIndex
from knowledge.test.query.test_bge_live_preview import _data, _scores


_D1, _D2, _D3 = (search_text(cases()[dock].goals[1]) for dock in ("D1", "D2", "D3"))
_TOTALS = {"searches": 19, "hits": 95, "citations": 18}


class RecordedIndex(LiveIndex):
    """只在五片全部返回后登记。可以单独损坏回执，保留真实检索结果和答案。"""

    def __init__(self, fault=None):
        super().__init__(_data())
        self.fault = fault
        self.lock = Lock()
        self.search_log = []
        self.actual = []
        self.hits = 0
        self.injected = False

    def embed(self, texts):
        result = super().embed(texts)
        self._local.target, = texts
        return result

    def hybrid_search(self, **options):
        groups = super().hybrid_search(**options)
        rows, = groups
        assert len(rows) == 5
        text = self._local.target
        with self.lock:
            self.actual.append(text)
            self.hits += len(rows)
            logged = [text]
            if self.fault == "swap" and text in (_D1, _D2):
                logged = [_D2 if text == _D1 else _D1]
            elif self.fault == "missing" and text == _D1:
                logged = []
            elif self.fault == "extra" and text == _D1:
                logged *= 2
            elif self.fault == "wrong_hyde" and text == hyde_text():
                logged = [_D3]
            elif self.fault == "late" and text == "A1 接口" and self.actual.count(text) == 2:
                logged = ["B2 接口"]
            self.injected |= logged != [text]
            self.search_log.extend(logged)
        return groups


@pytest.fixture
def model(isolated):
    return SimpleNamespace(compute_score=Mock(side_effect=_scores))


def _probe():
    assert find_spec("knowledge.test.query.bge_milvus_probe"), "缺少逐题核对混合检索回执的交付探针"
    from knowledge.test.query import bge_milvus_probe
    assert callable(getattr(bge_milvus_probe, "verify", None)), "探针须同时核对同步和流式交付"
    return bge_milvus_probe


def test_legacy_terminal_misses_swapped_targets(model, monkeypatch):
    """旧五题终态、全局总次数与目标多重集全部通过，D1 和 D2 的回执却归错了题。"""
    index = RecordedIndex("swap")
    origin = bge_live_preview.ORIGIN
    app = bge_live_preview.create_preview(monkeypatch, origin, index, model)
    with TestClient(app, base_url=origin, headers={"Origin": origin}) as client:
        rows = [bge_terminal.submit(client, key, False) for key in cases()]
    assert sum(len(row["citation_origins"]) for row in rows) == 18
    assert len(index.search_log) == model.compute_score.call_count == 19 and index.hits == 95
    assert index.injected and Counter(index.search_log) == Counter(index.actual)
    assert _D1 in index.actual[:4] and _D1 not in index.search_log[:4]


@pytest.mark.parametrize("fault", ["swap", "missing", "extra", "wrong_hyde", "late"])
def test_probe_rejects_wrong_targets(model, fault):
    index = RecordedIndex(fault)
    with pytest.raises((ValueError, RuntimeError)):
        _probe().verify(index, model)
    assert index.injected, "须实际到达指定故障，不能由不相关的异常通过"


def test_probe_real_delivery(model, monkeypatch):
    """核实十次提交、五个不同流式任务及两轮完整回执，不能复用第一轮报告。"""
    index = RecordedIndex()
    submitted, streams = [], []
    original = TestClient.send

    def capture(client, request, **options):
        if request.method == "POST" and request.url.path == "/query":
            body = json.loads(request.content)
            submitted.append((body["query"], body["is_stream"]))
        if request.method == "GET" and request.url.path.startswith("/stream/"):
            streams.append(request.url.path)
        return original(client, request, **options)

    monkeypatch.setattr(TestClient, "send", capture)
    report = _probe().verify(index, model)
    assert report == {"sync": _TOTALS, "sse": _TOTALS}
    assert Counter(submitted) == Counter((intent.question, stream)
                                         for intent in cases().values() for stream in (False, True))
    assert len(streams) == len(set(streams)) == 5
    expected = [search_text(g) for intent in cases().values() for g in intent.goals] + [hyde_text()]
    assert Counter(index.actual) == Counter(expected * 2)
    assert index.hits == 190 and model.compute_score.call_count == 38
    assert all(len(c.args[0]) == 5 for c in model.compute_score.call_args_list)


@pytest.mark.parametrize("fault", ["sync_citation", "sync_answer", "sse_progress", "sse_final"])
def test_probe_rejects_invalid_delivery(model, monkeypatch, fault):
    """破坏实际响应的引用、结论、进度或唯一终态，探针必须让验收失败。"""
    damaged = False
    original = TestClient.send

    def damage(client, request, **options):
        nonlocal damaged
        response = original(client, request, **options)
        if fault.startswith("sync") and request.method == "POST" and request.url.path == "/query":
            if not json.loads(request.content)["is_stream"]:
                body = response.json()
                if fault == "sync_citation":
                    body["citation_origins"][0]["chunk_id"] = "0"
                else:
                    body["answer"] += "未核验内容"
                damaged = True
                return httpx.Response(200, json=body)
        if fault.startswith("sse") and request.url.path.startswith("/stream/"):
            key = b"event: progress" if fault == "sse_progress" else b"event: final"
            assert key in response.content
            damaged = True
            return httpx.Response(200, content=response.content.replace(key, b"event: other", 1),
                                  headers={"Content-Type": "text/event-stream"})
        return response

    monkeypatch.setattr(TestClient, "send", damage)
    with pytest.raises((ValueError, RuntimeError)):
        _probe().verify(RecordedIndex(), model)
    assert damaged


@pytest.mark.parametrize("target_stream", [False, True], ids=["sync", "sse"])
def test_probe_checks_actual_citation_total(model, monkeypatch, target_stream):
    """逐题终态校验后若汇总输入少一条，不能用固定数字替代真实计数。"""
    probe = _probe()
    original = bge_terminal.submit
    removed = []

    def lose_one(client, case, stream, **kwargs):
        row = original(client, case, stream, **kwargs)
        if case == "compare" and stream is target_stream:
            removed.append(row["citation_origins"].pop())
        return row

    monkeypatch.setattr(bge_terminal, "submit", lose_one)
    if getattr(probe, "submit", None) is original:
        monkeypatch.setattr(probe, "submit", lose_one)
    with pytest.raises((ValueError, RuntimeError)):
        probe.verify(RecordedIndex(), model)
    assert len(removed) == 1


@pytest.mark.parametrize("wrong", ["pymilvus", "milvus-lite", "faiss-cpu"])
def test_wrong_plugin_stops_before_encoding(isolated, monkeypatch, tmp_path, wrong):
    from importlib import metadata
    from knowledge.test.query import bge_probe

    versions = {"pymilvus": "2.6.12", "milvus-lite": "3.2.2", "faiss-cpu": "1.10.0"}
    versions[wrong] = "0.1"
    encode = Mock(side_effect=RuntimeError("unexpected_encoding"))
    monkeypatch.setattr(metadata, "version", versions.__getitem__)
    monkeypatch.setattr(bge_probe, "check_models", lambda root: None)
    monkeypatch.setattr(bge_probe, "worker", encode)
    with pytest.raises(RuntimeError, match="^incompatible_lite_runtime$"):
        _probe()._run(tmp_path, tmp_path)
    encode.assert_not_called()
