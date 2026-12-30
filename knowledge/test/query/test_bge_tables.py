"""TEST-296 / SC-296 独立表格语料、冻结来源与判据，离线替身不加载权重。"""
from copy import deepcopy
import json
import sys
from types import SimpleNamespace

import pytest

from knowledge.test.query import bge_probe
from knowledge.test.query.bge_cases import EXPECTED, cases, corpus, gold


_CELLS = {
    "9100000000000002": ("A1", "USB-A：2"),
    "9100000000000012": ("B2", "USB-C：2"),
    "9100000000000033": ("D1", "注意：D1 在 1080p 75Hz 下支持 HDMI 与 VGA 同时输出"),
    "9100000000000043": ("D2", "注意：D2 在 1080p 75Hz 下不支持 HDMI 与 VGA 同时输出"),
    "9100000000000053": ("D3", "接口：HDMI 和 VGA"),
    "9100000000000063": ("D5", "注意：D5 在 1080p 60Hz 下不支持 HDMI 与 VGA 同时输出"),
}


def test_bge_table_command(monkeypatch, tmp_path, capsys):
    calls = []

    def worker(stage, root, temp, data=None):
        calls.append((stage, root, data))
        return {"vectors": 45} if data is None else {"tables": 6, "release": False}

    monkeypatch.setattr(bge_probe, "worker", worker)
    monkeypatch.setattr(bge_probe, "check_models", lambda root: None)
    monkeypatch.setattr(sys, "argv", ["probe", str(tmp_path), "--tables"])
    assert bge_probe.main() == 0
    assert calls == [("encode-tables", tmp_path, None), ("rank-tables", tmp_path, {"vectors": 45})]
    assert json.loads(capsys.readouterr().out)["tables"] == 6
    monkeypatch.setattr(sys, "argv", ["probe", str(tmp_path), "--tables", "--delivery"])
    with pytest.raises(SystemExit):
        bge_probe.main()
    assert len(calls) == 2


def _expected_docs():
    rows = corpus()
    for row in rows:
        if row["chunk_id"] in _CELLS:
            name, content = _CELLS[row["chunk_id"]]
            header = f"{name} 手册"
            row.update(title="# " + header, content=f"# {header}\n\n- {content}。",
                       file_title=header, parent_title=header, part=0)
    return rows


def test_bge_tables_real_split(isolated):
    from knowledge.test.query.bge_tables import table_corpus

    frozen = corpus()
    docs = table_corpus()
    assert docs == _expected_docs() and len(docs) == 45
    assert sum(a != b for a, b in zip(frozen, docs, strict=True)) == 6
    assert corpus() == frozen and EXPECTED == {
        "D1": "no", "D2": "yes", "D3": "unknown", "D5": "conflict", "compare": "facts"}


@pytest.mark.parametrize("fault", [
    "", "missing", "extra", "key", "value", "unit", "model", "title", "file_title", "parent_title", "part",
])
def test_bge_tables_split_guard(isolated, monkeypatch, fault):
    from knowledge.processor.import_process.nodes.document_split_node import DocumentSplitNode
    from knowledge.test.query.bge_tables import table_corpus

    docs = {row["item_name"]: row for row in _expected_docs() if row["chunk_id"] in _CELLS}
    seen = []

    def split(self, state):
        assert not state.get("file_dir") and not state.get("local_dir")
        name = state["file_title"].split()[0]
        original = docs[name]
        key, value = _CELLS[original["chunk_id"]][1].split("：")
        assert f"<tr><td>{key}</td><td>{value}</td></tr>" in state["md_content"]
        seen.append(name)
        row = {k: v for k, v in original.items() if k not in ("chunk_id", "item_name")}
        if name == "D2":
            if fault == "missing":
                return {"chunks": []}
            if fault == "extra":
                return {"chunks": [row, row]}
            if fault in ("key", "value", "unit", "model"):
                a, b = {"key": ("注意", "示例"), "value": ("不支持", "支持"),
                        "unit": ("75Hz", "75kHz"), "model": ("D2", "D1")}[fault]
                row["content"] = row["content"].replace(a, b)
            if fault in ("title", "file_title", "parent_title", "part"):
                row[fault] = 1 if fault == "part" else "其他"
        return {"chunks": [row]}

    monkeypatch.setattr(DocumentSplitNode, "process", split)
    if fault:
        with pytest.raises(ValueError):
            table_corpus()
    else:
        assert table_corpus() == _expected_docs()
        assert seen == list(docs)


def _trial():
    from knowledge.processor.query_process.agent.planning import search_text

    docs = _expected_docs()
    results, batches = {}, []
    for case, intent in cases().items():
        targets = {}
        for goal in intent.goals:
            item = goal.item
            group = [d for d in docs if d["item_name"] == item]
            ids = [d["chunk_id"] for d in group]
            pairs = [[search_text(goal), d["content"]] for d in group]
            # D1、D2 表格分别留在第五位与首位。D5 正反片均入选。
            scores = [0.01, 0.99, 0.90, 0.03, 0.95]
            if item == "D1":
                scores[2] = 0.
            if item == "D2":
                scores[2] = 1.
            batches.append((pairs, scores))
            selected = sorted(ids, key=lambda k: -scores[ids.index(k)])[:3]
            cited = gold()[item] if item in ("S1", "S2", "H1", "D5") else []
            targets[item] = dict(fused=ids, selected=selected, citations=cited)
        results[case] = dict(verdict="conflict" if case == "D5" else "unknown", targets=targets)
    return docs, results, batches


def test_bge_tables_positions():
    from knowledge.test.query.bge_tables import table_summary

    docs, results, batches = _trial()
    summary = table_summary(docs, results, batches)
    assert summary["cases"] == summary["correct"] == 5 and summary["observations"] == 18
    ranks = summary["ranks"]
    assert len(ranks) == 6 and summary["selected"] == 5
    assert {row["chunk_id"] for row in ranks.values()} == set(_CELLS)
    for item, row in ranks.items():
        assert row["fused_rank"] == (2 if item in ("A1", "B2") else 3)
        assert row["reranked_rank"] == {"D1": 5, "D2": 1, "A1": 1, "B2": 1}.get(item, 3)
        assert row["selected_rank"] == (None if item == "D1" else row["reranked_rank"])
        assert not row["cited"] and _CELLS[row["chunk_id"]][1] in row["content"]
    assert json.loads(json.dumps(summary, allow_nan=False)) == summary


@pytest.mark.parametrize("scores,keep", [
    ([.01, .99, 0., .03, .95], 3),       # 第三位后触发相对落差
    ([3.5, 4.2, 3., 3.7, 4.], 4),        # 第四位后刚好达到绝对阈值
    ([-.1, -.05, -.13, -.09, -.06], 4),  # 负分也按绝对值计算相对落差
    ([0., 0., -1e-8, 0., 0.], 5),        # 并列与接近零的微小分差，保留全部
])
def test_bge_tables_selection_cutoff(scores, keep):
    from knowledge.test.query.bge_tables import table_summary

    docs, results, batches = _trial()
    target = results["D1"]["targets"]["D1"]
    batches[1][1][:] = scores
    ranked = [key for key, _ in sorted(zip(target["fused"], scores, strict=True), key=lambda p: -p[1])]
    target["selected"] = ranked[:keep]
    row = table_summary(docs, results, batches)["ranks"]["D1"]
    assert row["reranked_rank"] == 5 and row["selected_rank"] == (5 if keep == 5 else None)
    for length in {3, 4, 5} - {keep}:
        target["selected"] = ranked[:length]
        with pytest.raises(ValueError, match="table_selection_drift"):
            table_summary(docs, results, batches)


@pytest.mark.parametrize("fault", [
    "yes", "no", "lost_conflict", "claim", "fake_port", "bad_table_citation", "missing", "duplicate",
    "foreign", "extra", "missing_rank", "batch_size", "wrong_query", "wrong_doc", "wrong_order", "nan",
    "document", "lost_unit", "moved", "part", "truncated",
])
def test_bge_tables_report_reject(fault):
    from knowledge.test.query.bge_tables import table_summary

    docs, results, batches = _trial()
    first = results["D1"]["targets"]["D1"]
    if fault in ("yes", "no"):
        results["D1"]["verdict"] = fault
    if fault == "lost_conflict":
        results["D5"]["verdict"] = "unknown"
    if fault == "claim":
        results["compare"]["verdict"] = "facts"
    if fault == "fake_port":
        results["compare"]["targets"]["A1"]["citations"] = gold()["A1"]
    if fault == "bad_table_citation":
        results["D2"]["targets"]["D2"]["citations"] = ["9100000000000043"]
    if fault == "missing":
        results["D5"]["targets"]["D5"]["citations"].pop()
    if fault == "duplicate":
        first["fused"][-1] = first["fused"][0]
    if fault == "foreign":
        first["selected"][0] = gold()["S1"][0]
    if fault == "extra":
        batches.append(batches[0])
    if fault == "missing_rank":
        batches.pop()
    if fault == "batch_size":
        batches[0][1].pop()
    if fault == "wrong_query":
        batches[1][0][0][0] = "B2 接口"
    if fault == "wrong_doc":
        batches[0][0][0][1] = "其他片"
    if fault == "wrong_order":
        first["selected"].reverse()
    if fault == "nan":
        batches[0][1][2] = float("nan")
    if fault == "document":
        docs[0]["title"] = "D1"
    if fault == "lost_unit":
        docs[17]["content"] = docs[17]["content"].replace("Hz", "")
    if fault == "moved":
        docs[0], docs[1] = docs[1], docs[0]
    if fault == "part":
        docs[1]["part"] = False
    if fault == "truncated":
        docs.pop()
    with pytest.raises(ValueError):
        table_summary(docs, results, batches)


@pytest.mark.parametrize("stage", ["collect", "restore"])
@pytest.mark.parametrize("key,value", [("file_title", "其他"), ("parent_title", ""), ("part", False)])
def test_bge_tables_metadata(stage, key, value):
    doc = _expected_docs()[1]
    row = dict(doc, dense_vector=[1.] + [0.] * 1023, sparse_vector={3: 1.})
    row[key] = value
    with pytest.raises(ValueError):
        if stage == "collect":
            bge_probe.collect([doc], [], SimpleNamespace(process=lambda state: dict(chunks=[row])), None)
        else:
            bge_probe.restore(dict(documents=[row], queries={}), [doc], [])


@pytest.mark.parametrize("wrong", [False, "0.01", None])
def test_bge_tables_score_type(wrong):
    from knowledge.test.query.bge_tables import table_summary

    docs, results, batches = _trial()
    batches[0][1][0] = wrong
    with pytest.raises(ValueError):
        table_summary(docs, results, batches)


def test_bge_tables_measure(isolated, monkeypatch):
    import numpy as np
    from knowledge.processor.import_process.nodes import bge_embedding
    from knowledge.tools import embedding_utils, reranker_utils

    docs, _, batches = _trial()
    scores = {pair[1]: value for pairs, values in batches for pair, value in zip(pairs, values, strict=True)}
    calls, texts = [], []
    dense = [1.] + [0.] * 1023
    param = SimpleNamespace(device=SimpleNamespace(type="cpu"), dtype="torch.float32")
    runtime = dict(model=SimpleNamespace(parameters=lambda: iter([param])), target_devices=["cpu"])

    def encode(rows):
        texts.extend(rows)
        n = len(rows)
        csr = SimpleNamespace(indptr=np.arange(n + 1), indices=np.full(n, 3), data=np.ones(n))
        return dict(dense=np.array([dense] * n), sparse=csr)

    def score(pairs):
        calls.append(deepcopy(pairs))
        return [scores[p[1]] for p in pairs]

    m3 = SimpleNamespace(model=SimpleNamespace(**runtime), encode_documents=encode)
    ranker = SimpleNamespace(**runtime, compute_score=score)
    monkeypatch.setattr(bge_embedding, "get_bge_m3_model", lambda: m3)
    monkeypatch.setattr(embedding_utils, "get_bge_m3_model", lambda: m3)
    monkeypatch.setattr(embedding_utils, "generate_hybrid_embeddings",
                        lambda query: dict(dense=[dense], sparse=[{3: 1.}]))
    monkeypatch.setattr(reranker_utils, "get_reranker_model", lambda: ranker)
    encoded = bge_probe._measure("encode-tables", None)
    assert texts == [row["item_name"] + "\n" + row["content"] for row in docs]
    assert len(encoded["queries"]) == 9
    report = bge_probe._measure("rank-tables", json.loads(json.dumps(encoded, allow_nan=False)))
    assert ranker.compute_score is score and len(calls) == 1 + 18
    assert not report["release"] and report["documents"] == 45 and report["queries"] == 9
    assert {name: row["verdict"] for name, row in report["results"].items()} == {
        "D1": "unknown", "D2": "unknown", "D3": "unknown", "D5": "conflict", "compare": "unknown"}
    assert report["tables"]["selected"] == 5 and len(report["tables"]["ranks"]) == 6
    assert report["tables"]["ranks"]["D1"]["reranked_rank"] == 5
    assert report["tables"]["ranks"]["D2"]["reranked_rank"] == 1
    assert json.loads(json.dumps(report, allow_nan=False)) == report
