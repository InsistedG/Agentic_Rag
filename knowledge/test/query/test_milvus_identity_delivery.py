"""TEST-263 / SC-263 从合成检索记录到同步、SSE 与当前设备，不连接数据库。"""
import json

import pytest

from knowledge.test.query.memory_preview import create_preview
from knowledge.test.query.test_memory_preview import ORIGIN, ask, client


PRIMARY = 9007199254740993


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("case,expected", [
    ("equal", PRIMARY), ("nested_only", PRIMARY), ("generic", PRIMARY),
    ("missing", None), ("adjacent", None), ("float", None), ("bool", None),
    ("mixed", PRIMARY + 2),
])
def test_milvus_identity_delivery(isolated, monkeypatch, stream, case, expected):
    """TEST-263 / SC-263 错号行不得落入答案、来源和会话，独立正常行仍可查证。"""
    app = create_preview(monkeypatch, ORIGIN)
    lab = app.state.lab
    normal = lab.hybrid_search

    def inject(**options):
        results = normal(**options)
        hit, = results[0]
        doc = hit["entity"]
        assert doc["item_name"] == "A1"
        hit["chunk_id"] = PRIMARY
        doc["chunk_id"] = str(PRIMARY)
        if case in ("nested_only", "generic"):
            del hit["chunk_id"]
            if case == "generic":
                hit["id"] = PRIMARY + 1
        elif case == "missing":
            del doc["chunk_id"]
        elif case in ("adjacent", "mixed"):
            doc["chunk_id"] = PRIMARY + 1
            if case == "mixed":
                results[0].append(dict(hit, distance=.7, chunk_id=str(PRIMARY + 2),
                                       entity=dict(doc, chunk_id=PRIMARY + 2)))
        elif case == "float":
            hit["chunk_id"] = float(PRIMARY)
        elif case == "bool":
            doc["chunk_id"] = True
        return results

    monkeypatch.setattr(lab, "hybrid_search", inject)
    with client(app) as c:
        result = ask(c, "A1 有哪些接口？", stream=stream)
        sid = result["session_id"]
        focus = c.get(f"/history/{sid}/focus").json()["target"]
        origins = result.get("citation_origins")
        print("IDENTITY", case, stream, result["outcome"], bool(focus),
              [x["chunk_id"] for x in origins or ()])
        assert lab.calls["embedding"] == 1
        assert str(PRIMARY + 1) not in json.dumps(result)
        if expected is None:
            assert result["status"] == result["outcome"] == "failed"
            assert not result["answer"] and not origins and focus is None
            assert "更新会话目标" not in result["done_list"]
            assert ask(c, "再查一下", sid, not stream)["outcome"] == "clarify"
            assert lab.calls["embedding"] == 1
        else:
            assert result["status"] == "completed" and result["outcome"] == "facts"
            assert result["answer"].count("原片") == 1 and f"〔A1 · 原片 {expected}〕" in result["answer"]
            assert origins == [{"item": "A1", "chunk_id": str(expected),
                                "hits": [{"channel": "embedding", "round": 1}]}]
            assert focus["kind"] == "single" and focus["item"] == "A1"
            assert ask(c, "再查一下", sid, not stream)["answer"] == result["answer"]
            assert lab.calls["embedding"] == 2
