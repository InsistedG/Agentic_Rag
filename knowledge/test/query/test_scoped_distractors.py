"""TEST-350 / SC-350 同一份向量与原片对照。模型和临时库用替身。"""
from contextlib import nullcontext
import json
import sys
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from knowledge.test.query import bge_distractors as exp, bge_milvus_probe as probe, bge_milvus_store
from knowledge.test.query.bge_modes import mode_cases
from knowledge.test.query.bge_replay import _one
from knowledge.test.query.test_bge_distractors import Client, encoded, ranked


@pytest.mark.parametrize("wide", [False, True])
def test_real_tool_and_filtered_rank(ranked, wide):
    docs, queries, model = ranked
    rows = docs if wide else docs[:45]
    client = Client(rows)
    result = _one(mode_cases()["D5"], rows, queries, lite=client, filter_display_modes=True)
    assert result["verdict"] == "conflict"
    assert len(client.calls) == model.compute_score.call_count == 4
    for batch in model.compute_score.call_args_list:
        assert len(batch.args[0]) == 4
        assert all("60Hz" not in text for _, text in batch.args[0])
    for table in result["targets"].values():
        assert len(table["retrieved"]) == (10 if wide else 5)
        assert table["fused"] == table["retrieved"][1:5]


def test_no_applicable_docs(ranked):
    docs, queries, model = ranked
    rows = docs[45:] + docs[:45]
    result = _one(mode_cases()["D2"], rows, queries, lite=Client(rows), filter_display_modes=True)
    assert result["verdict"] == "unknown"
    model.compute_score.assert_not_called()
    for table in result["targets"].values():
        assert len(table["retrieved"]) == 10 and not table["fused"] and not table["selected"]
        assert not table["citations"]


def test_per_call_scope_for_all_questions(ranked):
    docs, queries, model = ranked
    results = {name: _one(intent, docs, queries, lite=Client(docs), filter_display_modes=True)
               for name, intent in mode_cases().items()}
    report = exp.summarize(results, wide=True, scoped=True)
    assert report["ok"] and report["retrieved"] == report["citations"] == 34
    assert report["ranked_pairs"] == sum(len(c.args[0]) for c in model.compute_score.call_args_list)
    assert report["ranked_pairs"] < 340
    row = results["D5"]["targets"]["D5"]
    for fault in ("short", "reverse", "dropped", "retained", "wrong_source", "missing"):
        broken = json.loads(json.dumps(results))
        t = broken["D5"]["targets"]["D5"]
        if fault == "short":
            t["retrieved"].pop()
        elif fault == "reverse":
            t["fused"].reverse()
        elif fault == "dropped":
            t["fused"].pop()
        elif fault == "retained":
            t["fused"].insert(0, row["retrieved"][0])
        elif fault == "wrong_source":
            t["retrieved"][-1] = "9100000000000032"
        else:
            del t["retrieved"]
        bad = exp.summarize(broken, wide=True, scoped=True)
        assert not bad["ok"] and not bad["complete"] and bad["required"] == 34


@pytest.mark.parametrize("fault", ["swap", "missing", "foreign", "bypass"])
def test_wrong_model_pairs_not_credited(ranked, monkeypatch, fault):
    from knowledge.processor.query_process.agent.graph import RerankNode

    docs, queries, _ = ranked
    original = RerankNode.rank_task

    def corrupt(self, text, inputs):
        if fault == "bypass":
            return inputs, ""
        if fault == "swap":
            inputs = inputs[::-1]
        if fault == "missing":
            inputs = inputs[:-1]
        if fault == "foreign":
            text = text.replace("75Hz", "60Hz")
        return original(self, text, inputs)

    monkeypatch.setattr(RerankNode, "rank_task", corrupt)
    with pytest.raises(ValueError, match="scoped_rerank"):
        _one(mode_cases()["D1"], docs, queries, lite=Client(docs), filter_display_modes=True)


def test_scoped_pair_run(encoded, ranked, monkeypatch):
    docs, _, model = ranked
    supplied = iter((docs[:45], docs))
    monkeypatch.setattr(bge_milvus_store, "open_lite", lambda: nullcontext(Client(next(supplied))))
    monkeypatch.setattr(bge_milvus_store, "load_corpus", Mock())
    report = exp.compare(encoded, scoped=True)
    assert report["ok"]
    assert report["base"]["ranked_pairs"] == 32 * 4 + 2 * 5
    assert report["expanded"]["ranked_pairs"] == 32 * 4 + 2 * 10
    assert model.compute_score.call_count == 68


@pytest.mark.parametrize("success", [True, False])
def test_scoped_cli(isolated, tmp_path, monkeypatch, capsys, success):
    call = Mock(return_value=dict(results={"ok": success}))
    monkeypatch.setattr(probe, "_run", call)
    monkeypatch.setattr(probe, "sys", SimpleNamespace(flags=SimpleNamespace(isolated=True),
                                                     path=[], stderr=sys.stderr))
    monkeypatch.setattr(probe, "TemporaryDirectory", lambda **kw: nullcontext(tmp_path))
    with monkeypatch.context() as patch:
        patch.setattr(probe.os, "environ", {})
        args = ["probe", str(tmp_path), "--scoped-distractors"]
        patch.setattr(sys, "argv", args)
        assert probe.main() == int(not success)
        call.assert_called_once_with(tmp_path, tmp_path, modes=False, scoped=True)
        assert json.loads(capsys.readouterr().out)["results"]["ok"] is success
        for other in ("--modes", "--distractors"):
            patch.setattr(sys, "argv", args + [other])
            with pytest.raises(SystemExit) as error:
                probe.main()
            assert error.value.code == 2 and call.call_count == 1
