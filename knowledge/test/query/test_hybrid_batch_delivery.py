"""TEST-324 / SC-324 单品快查整批拒绝，覆盖同步、SSE 和会话焦点。"""
import pytest

from knowledge.processor.query_process.config import get_config
from knowledge.test.query.memory_preview import create_preview
from knowledge.test.query.test_memory_preview import ORIGIN, ask, client


QUESTION = "A1 有哪些接口？"
FACT = "A1 有两个 USB-A 接口和一个 HDMI 接口。"


@pytest.mark.parametrize("stream", [False, True], ids=["sync", "sse"])
@pytest.mark.parametrize("case", ["single", "two_groups", "tuple", "mapping", "extra", "fact_outside_k"])
def test_hybrid_batch_delivery(isolated, monkeypatch, stream, case):
    """只有合法单组可以交付事实，失败后须能重新查询，不继承异常命中。"""
    app = create_preview(monkeypatch, ORIGIN)
    lab = app.state.lab
    monkeypatch.setattr(get_config(), "use_search_limits", True)
    monkeypatch.setattr(get_config(), "embedding_search_limit", 1)
    search = lab.hybrid_search
    limits = []
    cid = str(lab.entry("A1", FACT)["chunk_id"])

    def inject(**options):
        limits.append(options["limit"])
        (hit,), = search(**options)
        note = dict(hit, entity=lab.entry("A1", "A1 产品手册。"))
        return {
            "single": [[hit]],
            "two_groups": [[hit], []],
            "tuple": ([hit],),
            "mapping": {0: [hit]},
            "extra": [[hit, note]],
            "fact_outside_k": [[note, hit]],
        }[case]

    with client(app) as c:
        with monkeypatch.context() as patch:
            patch.setattr(lab, "hybrid_search", inject)
            result = ask(c, QUESTION, stream=stream)
        assert limits == [1] and lab.calls["embedding"] == 1 and not lab.calls["hyde"]
        sid = result["session_id"]
        path = f"/history/{sid}/focus"
        if case != "single":
            assert result["status"] == result["outcome"] == "failed"
            assert not result["answer"] and not result.get("citation_origins")
            assert cid not in str(result) and FACT not in str(result)
            assert "更新会话目标" not in result["done_list"]
            assert c.get(path).json()["target"] is None
            assert ask(c, "再查一下", sid, not stream)["outcome"] == "clarify"
            assert lab.calls["embedding"] == 1
            result = ask(c, QUESTION, sid, stream)
        assert result["status"] == "completed" and result["outcome"] == "facts"
        assert f"{FACT}〔A1 · 原片 {cid}〕" in result["answer"]
        assert result.get("citation_origins") == [{"item": "A1", "chunk_id": cid,
                                                 "hits": [{"channel": "embedding", "round": 1}]}]
        target = c.get(path).json()["target"]
        assert target["kind"] == "single" and target["item"] == "A1"
        assert ask(c, "再查一下", sid, not stream)["answer"] == result["answer"]
        assert lab.calls["embedding"] == (2 if case == "single" else 3)
