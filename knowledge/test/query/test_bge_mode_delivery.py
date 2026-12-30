"""TEST-341 / SC-341 切换显示条件时逐题核对目标、证据和传输。"""
from collections import Counter
import json
from types import SimpleNamespace
from unittest.mock import Mock

from fastapi.testclient import TestClient
import pytest

from knowledge.processor.query_process.agent.planning import search_text
from knowledge.test.query import bge_milvus_probe as probe
from knowledge.test.query.bge_cases import EXPECTED, cases, corpus
from knowledge.test.query.bge_live_index import LiveIndex
from knowledge.test.query.decision_samples import chain
from knowledge.test.query.test_bge_live_preview import _data, _scores


_KEYS = ["D1", "D2", "D3", "D5"]
_NEW = {f"{key}-60": chain(key, "1080p 60Hz") for key in _KEYS}
_GOALS = {**cases(), **_NEW}
_LABELS = {**EXPECTED, **dict.fromkeys(_NEW, "yes")}
_REPEAT = ["D1", "D1-60", "D1"]


@pytest.mark.parametrize("bad", [0, 1, None, "true", [], {}])
def test_explicit_experiment_only(isolated, bad):
    with pytest.raises(ValueError, match="invalid_lite_mode"):
        probe.verify(None, None, modes=bad)
    with pytest.raises(ValueError, match="invalid_lite_mode"):
        probe._run(None, None, modes=bad)


@pytest.mark.parametrize("client", [None, False, object()])
def test_only_fixed_planner(isolated, client):
    with pytest.raises(ValueError, match="invalid_lite_mode"):
        probe.verify(None, None, planner=client, modes=True)


class TrackingIndex(LiveIndex):
    def __init__(self, fault=None):
        data = _data()
        for intent in _NEW.values():
            for goal in intent.goals:
                text = search_text(goal)
                data["queries"][text] = data["queries"][text.replace("60Hz", "75Hz")].copy()
        super().__init__(data, modes=True)
        self.fault = fault
        self.injected = False
        self.search_log = []
        self.actual = []

    def embed(self, texts):
        result = super().embed(texts)
        self._local.target, = texts
        return result

    def hybrid_search(self, **kwargs):
        result = super().hybrid_search(**kwargs)
        text = self._local.target
        self.actual.append(text)
        logged = [text]
        if self.fault == "swap" and text.startswith("D1 "):
            logged = [text.replace("75Hz", "60Hz") if "75Hz" in text else text.replace("60Hz", "75Hz")]
        if self.fault == "last" and len(self.actual) > 78 and text.startswith("D1 "):
            logged = [text.replace("75Hz", "60Hz")]
        if self.fault == "missing" and text.startswith("D5 ") and text.endswith("60Hz"):
            logged = []
        self.injected |= logged != [text]
        self.search_log.extend(logged)
        return result


def _score(pairs):
    if pairs[0][0].endswith("60Hz"):
        first = {doc["content"] for doc in corpus()[::5]}
        return [.99 if item in first else .01 for _, item in pairs]
    return _scores(pairs)


@pytest.fixture
def ranker(isolated):
    return SimpleNamespace(compute_score=Mock(side_effect=_score))


def test_full_modes_and_alternation(monkeypatch, ranker):
    original = TestClient.send
    queries, sessions, streams = [], [], []

    def capture(self, request, **options):
        response = original(self, request, **options)
        if request.method == "POST":
            body = json.loads(request.content)
            queries.append((body["query"], body["is_stream"], body.get("session_id")))
            sessions.append(response.json()["session_id"])
        if request.url.path.startswith("/stream/"):
            streams.append(request.url.path)
        return response

    monkeypatch.setattr(TestClient, "send", capture)
    index = TrackingIndex()
    report = probe.verify(index, ranker, modes=True)
    assert report["ok"] is True
    for key in ("sync", "sse"):
        group = report[key]
        assert (group["searches"], group["hits"], group["citations"]) == (35, 175, 34)
        assert [(r["case"], r["outcome"]) for r in group["rows"]] == list(_LABELS.items())
    switch = report["switch"]
    assert (switch["searches"], switch["hits"], switch["citations"]) == (12, 60, 12)
    assert [r["outcome"] for r in switch["rows"]] == ["no", "yes", "no"]
    assert [q[:2] for q in queries] == [
        (intent.question, stream) for stream in (False, True) for intent in _GOALS.values()
    ] + [(_GOALS[key].question, stream) for key, stream in zip(_REPEAT, [False, True, False])]
    assert all(q[2] is None for q in queries[:19])
    assert queries[-1][2] == queries[-2][2] == sessions[-3] == sessions[-2] == sessions[-1]
    assert len(set(streams)) == len(streams) == 10
    assert len(index.actual) == ranker.compute_score.call_count == 82
    assert all(sid not in json.dumps(report) for sid in sessions)


@pytest.mark.parametrize(("fault", "failed"), [("swap", "sync"), ("missing", "sse"), ("last", "switch")])
def test_reject_wrong_frequency_receipt_even_when_totals_agree(ranker, fault, failed):
    index = TrackingIndex(fault)
    result = probe.verify(index, ranker, modes=True)
    assert index.injected and result["ok"] is False
    group = result[failed]
    assert any(r.get("error") == "target_mismatch" for r in group["rows"])
    if fault == "swap":
        assert Counter(index.actual[:70]) == Counter(index.search_log[:70])
    assert [len(result[k]["rows"]) for k in ("sync", "sse", "switch")] == [9, 9, 3]


def test_bad_terminal_stays_in_denominator(monkeypatch, ranker):
    from knowledge.test.query import bge_terminal

    submit = bge_terminal.submit
    def broken(client, case, stream, **kwargs):
        row = submit(client, case, stream, **kwargs)
        if case == "D2-60" and stream:
            raise ValueError("PRIVATE")
        return row
    monkeypatch.setattr(bge_terminal, "submit", broken)
    report = probe.verify(TrackingIndex(), ranker, modes=True)
    assert report["ok"] is False and "PRIVATE" not in json.dumps(report)
    assert len(report["sse"]["rows"]) == 9
    assert report["sse"]["rows"][6]["error"] == "terminal_failed"
    assert report["sse"]["rows"][7]["outcome"] == "yes"


@pytest.mark.parametrize("modes", [True, False])
def test_transparent_worker_selection(isolated, monkeypatch, tmp_path, modes):
    from contextlib import nullcontext
    from importlib import metadata
    from knowledge.test.query import bge_probe, bge_live_runtime, bge_milvus_index, bge_milvus_store
    from knowledge.tools import reranker_utils

    versions = {"pymilvus": "2.6.12", "milvus-lite": "3.2.2", "faiss-cpu": "1.10.0"}
    monkeypatch.setattr(metadata, "version", lambda k: versions[k])
    monkeypatch.setattr(bge_probe, "check_models", Mock())
    encode = Mock()
    monkeypatch.setattr(bge_probe, "worker", encode)
    monkeypatch.setattr(probe, "sys", SimpleNamespace(addaudithook=Mock()))
    monkeypatch.setattr(reranker_utils, "get_reranker_model", lambda: "scorer")
    monkeypatch.setattr(bge_live_runtime, "warmup", Mock())
    monkeypatch.setattr(bge_milvus_store, "open_lite", lambda: nullcontext("client"))
    monkeypatch.setattr(bge_milvus_store, "load_corpus", Mock())
    index = Mock()
    monkeypatch.setattr(bge_milvus_index, "LiteIndex", index)
    verify = Mock()
    monkeypatch.setattr(probe, "verify", verify)
    report = probe._run(tmp_path, tmp_path, modes=modes)
    assert report["results"] is verify.return_value
    options = {"modes": True} if modes else {}
    verify.assert_called_once_with(index.return_value, "scorer", **options)
    index.assert_called_once_with(encode.return_value, "client", **options)
    encode.assert_called_once_with("encode-modes" if modes else "encode-delivery", tmp_path, tmp_path)


@pytest.mark.parametrize("ok", [True, False, 1, None])
def test_command_does_not_hide_bad_measurement(isolated, monkeypatch, tmp_path, capsys, ok):
    from knowledge.test.query import bge_live_preview
    import sys

    result = dict(results={"ok": ok, "sync": {"rows": [dict(case="D3", error="terminal_failed")]}})
    runner = Mock(return_value=result)
    monkeypatch.setattr(probe, "_run", runner)
    monkeypatch.setattr(probe, "sys", SimpleNamespace(flags=SimpleNamespace(isolated=True), stderr=sys.stderr, path=[]))
    monkeypatch.setattr(probe, "os", SimpleNamespace(environ={}))
    monkeypatch.setattr(bge_live_preview, "offline_environment", lambda *_: {})
    monkeypatch.setattr(sys, "argv", ["probe", str(tmp_path), "--modes"])
    assert probe.main() == int(ok is not True)
    assert runner.call_args.kwargs == {"modes": True}
    assert json.loads(capsys.readouterr().out) == result


def test_same_session_rejects_replacement_even_with_correct_answer(monkeypatch, ranker):
    import httpx

    send = TestClient.send
    seen = []
    def altered(client, request, **kwargs):
        response = send(client, request, **kwargs)
        if request.method == "POST" and "session_id" in json.loads(request.content):
            seen.append(True)
            if len(seen) == 1:
                row = response.json()
                row["session_id"] = "b" * 48
                return httpx.Response(200, json=row)
        return response

    monkeypatch.setattr(TestClient, "send", altered)
    report = probe.verify(TrackingIndex(), ranker, modes=True)
    assert len(seen) == 2 and not report["ok"]
    assert report["switch"]["rows"][1]["error"] == "terminal_failed"
    assert report["switch"]["rows"][2]["outcome"] == "no"
