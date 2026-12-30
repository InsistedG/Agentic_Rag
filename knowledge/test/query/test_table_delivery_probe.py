"""TEST-300 / SC-300 两个隔离进程必须选择同一模式和同一批查询。"""
import json
import sys
from types import SimpleNamespace

import pytest

from knowledge.test.query import bge_probe


@pytest.mark.parametrize("other", [[], ["--delivery"], ["--tables"], ["--worker", "rank"]])
def test_table_delivery_command(other, monkeypatch, tmp_path, capsys):
    calls = []

    def worker(stage, root, folder, data=None):
        calls.append((stage, root, data))
        return {"rows": 45} if not data else {"release": False, "queries": 14}

    monkeypatch.setattr(bge_probe, "worker", worker)
    monkeypatch.setattr(bge_probe, "check_models", lambda root: None)
    monkeypatch.setattr(sys, "argv", ["probe", str(tmp_path), "--table-delivery", *other])
    if other:
        with pytest.raises(SystemExit) as result:
            bge_probe.main()
        assert result.value.code == 2 and not calls
        return
    assert bge_probe.main() == 0
    assert calls == [("encode-table-delivery", tmp_path, None),
                     ("rank-table-delivery", tmp_path, {"rows": 45})]
    report = json.loads(capsys.readouterr().out)
    assert report["release"] is False and report["queries"] == 14


@pytest.mark.parametrize("stage", ["encode-table-delivery", "rank-table-delivery"])
def test_table_delivery_measure(isolated, stage, monkeypatch):
    from knowledge.test.query import bge_delivery
    from knowledge.test.query.bge_tables import table_corpus
    from knowledge.tools import embedding_utils, reranker_utils

    model = SimpleNamespace(target_devices=["cpu"], compute_score=lambda pairs: list(range(len(pairs))))
    monkeypatch.setattr(embedding_utils, "get_bge_m3_model", lambda: SimpleNamespace(model=model))
    monkeypatch.setattr(reranker_utils, "get_reranker_model", lambda: model)
    runtime = []
    monkeypatch.setattr(bge_probe, "check_runtime", runtime.append)
    docs = table_corpus()
    texts = []

    def collect(actual, queries, node, encode):
        assert actual == docs
        texts.extend(queries)
        return {"captured": 45}

    def restore(payload, actual, queries):
        assert payload == {"captured": 45} and actual == docs
        texts.extend(queries)
        return actual, dict.fromkeys(queries)

    def deliver(actual, queries, *, tables=False):
        assert actual == docs and list(queries) == texts and tables is True
        return {"checked": True}

    monkeypatch.setattr(bge_probe, "collect", collect)
    monkeypatch.setattr(bge_probe, "restore", restore)
    monkeypatch.setattr(bge_delivery, "deliver", deliver)
    report = bge_probe._measure(stage, {"captured": 45})
    assert runtime == [model]
    assert len(texts) == len(set(texts)) == 14
    assert set(texts[-5:]) == {
        "A1 接口 A1 提供接口说明。", "B2 接口 B2 提供接口说明。",
        *(f"{item} HDMI 与 VGA 同时输出 1080p 75Hz {item} 配有 HDMI 和 VGA 接口。"
          for item in ("D1", "D2", "D3"))}
    if stage.startswith("rank"):
        assert report["delivery"] == {"checked": True} and report["release"] is False
    else:
        assert report == {"captured": 45}
