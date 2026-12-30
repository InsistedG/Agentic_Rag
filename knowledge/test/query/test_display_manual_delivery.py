"""SC-362 / TEST-362 实际 Markdown 切片，经合成存储、真实候选服务及两种传输交付。"""
import pytest

from knowledge.test.query.decision_samples import DecisionLab
from knowledge.test.query.test_agent_query_host import boundaries
from knowledge.test.query.test_display_manual_heading import _chunk
from knowledge.test.query.test_mode_paragraph_delivery import _app, _lines, _query
from knowledge.test.query.test_query_delivery import browser


def _bind(lab, *, reverse=False, fault=None):
    docs = {}
    for item in ("H1", "D2", "S1", "S2"):
        rows = list(_lines(item))
        if reverse:
            rows.reverse()
        body, title = "\n".join(rows), f"# {item} 手册"
        if item == "D2":
            if fault == "withdrawn":
                title += "（已撤回）"
            if fault == "example":
                title = "# 错误示例"
            if fault == "limit":
                body += "\n这段说明仅限另一个版本。"
            if fault == "conflict":
                body += "\n" + _lines(item)[1].replace("不支持", "支持")
        chunk = _chunk(item, body, title=title)
        row = DecisionLab.entry(item, chunk["content"])
        row["title"] = "# D20 手册" if item == "D2" and fault == "mismatch" else chunk["title"]
        docs[item] = row

    def fetch(item, text):
        assert docs[item]["content"] == text
        return docs[item].copy()

    lab.catalog = lambda item, channel: [docs[item]["content"]]
    lab.entry = fetch
    return docs


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("filtered", [False, True])
def test_manual_delivery_preserves_current_scope_and_ids(boundaries, stream, reverse, filtered):
    lab, legacy = boundaries
    docs = _bind(lab, reverse=reverse)
    sid = None
    with browser(_app(read_mode_paragraphs=True, filter_display_modes=filtered)) as client:
        for freq, outcome in [("75Hz", "no"), ("60Hz", "yes"), ("75Hz", "no")]:
            sid, row = _query(client, sid, "1080p " + freq, stream, False)
            assert row["outcome"] == outcome and len(row["done_list"]) == 5
            assert len(row["citation_origins"]) == row["answer"].count(" · 原片 ") == 4
            assert "# " not in row["answer"]
            for name, doc in docs.items():
                cid = str(doc["chunk_id"])
                sentence = _lines(name)[int(freq == "75Hz")]
                assert sentence in doc["content"] and f"{sentence}〔{name} · 原片 {cid}〕" in row["answer"]
                assert _lines(name)[int(freq == "60Hz")] not in row["answer"]
                assert dict(item=name, chunk_id=cid, hits=[dict(channel="embedding", round=1)]) in row["citation_origins"]
    assert lab.calls["embedding"] == 12 and not lab.calls["hyde"]
    legacy.assert_not_called()


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("fault", ["withdrawn", "example", "limit", "mismatch", "disabled"])
def test_incomplete_headings_cannot_decide(boundaries, stream, fault):
    lab, _ = boundaries
    _bind(lab, fault=fault)
    with browser(_app(read_mode_paragraphs=fault != "disabled")) as client:
        _, row = _query(client, None, "1080p 60Hz", stream, True)
    assert row["outcome"] == "unknown" and "D2 · 原片" not in row["answer"]
    assert "定向补查 1" in row["done_list"]
    assert {x["item"] for x in row.get("citation_origins", ())} == (
        set() if fault == "disabled" else {"H1", "S1", "S2"})


@pytest.mark.parametrize("stream", [False, True])
def test_one_original_both_directions(boundaries, stream):
    lab, _ = boundaries
    docs = _bind(lab, fault="conflict")
    with browser(_app(read_mode_paragraphs=True)) as client:
        sid, row = _query(client, None, "1080p 75Hz", stream, False)
        _, second = _query(client, sid, "1080p 60Hz", stream, False)
    assert row["outcome"] == "conflict"
    assert row["answer"].count(f"〔D2 · 原片 {docs['D2']['chunk_id']}〕") == 2
    assert "D2 在 1080p 75Hz 下不支持" in row["answer"] and "D2 在 1080p 75Hz 下支持" in row["answer"]
    assert len(row["citation_origins"]) == 4
    assert second["outcome"] == "yes" and "75Hz" not in second["answer"]
