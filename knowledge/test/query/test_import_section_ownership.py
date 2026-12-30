"""TEST-294 / SC-294 商品手册的章节边界必须早于识别和向量化。"""
import pytest

from knowledge.test.query.test_import_chunk_sdk import sdk


@pytest.fixture
def split(isolated, monkeypatch):
    from knowledge.processor.import_process.nodes import document_split_node as module

    config = module.get_config()
    for name, value in (("max_content_length", 1000), ("min_content_length", 300), ("overlap_sentences", 1)):
        monkeypatch.setattr(config, name, value)

    def sections(text):
        return module.DocumentSplitNode().process({"md_content": text, "file_title": "设备手册"})["chunks"]
    return sections


@pytest.mark.parametrize("level", range(1, 7))
@pytest.mark.parametrize("count", [0, 1, 299, 300, 700])
def test_sibling_sections(split, level, count):
    """TEST-294 / SC-294 两侧含空、短、长正文时都不能抹掉另一型号标题。"""
    head = "#" * level + " "
    first, second = head + "D1", head + "D2"
    content = "甲" * count
    rows = split(f"{first}\n{content}\n{second}\n乙")
    assert [row["title"] for row in rows] == [first, second]
    assert [row["content"] for row in rows] == [(first + "\n\n" + content).strip(), second + "\n\n乙"]
    assert all(row["file_title"] == row["parent_title"] == "设备手册" for row in rows)


@pytest.mark.parametrize("first,second", [("0", "2"), ("1 个", "3 个"), ("60Hz", "75Hz")])
def test_manual_recognition_window(split, first, second):
    from knowledge.processor.import_process.nodes.item_name_recognition import ItemNameRecognitionNode
    rows = split(f"# 系列\n## D1\nHDMI {first}\n## D2\nHDMI {second}\n## D3\n下一款")
    assert [c["title"] for c in rows] == ["# 系列", "## D1", "## D2", "## D3"]
    assert [c["parent_title"] for c in rows] == ["设备手册", "# 系列", "# 系列", "# 系列"]
    context = ItemNameRecognitionNode()._build_context(rows, 3)
    assert f"## D1\n\nHDMI {first}" in context and f"## D2\n\nHDMI {second}" in context
    assert "D3" not in context and "下一款" not in context


def test_preamble(split):
    rows = split("适用于全系列\n# S1\n仅支持 HDMI")
    assert [(r["title"], r["content"]) for r in rows] == [
        ("", "适用于全系列"), ("# S1", "# S1\n\n仅支持 HDMI")]


def test_same_heading(split):
    rows = split("# S1\n说明一\n# S1\n说明二")
    assert len(rows) == 1 and rows[0]["content"] == "# S1\n\n说明一\n\n说明二"


def test_other_parent(split):
    rows = split("# D1\n## 接口\nVGA\n# D2\n## 接口\nHDMI")
    assert [(row["parent_title"], row["content"]) for row in rows if row["title"] == "## 接口"] == [
        ("# D1", "## 接口\n\nVGA"), ("# D2", "## 接口\n\nHDMI")]


@pytest.mark.parametrize("batch_size", [1, 2, 8])
def test_tables_to_chunk_receipt(split, sdk, monkeypatch, batch_size):
    """TEST-294 / SC-294 一个商品的两种模式分别进入编码与真实 SDK，回查对应单元值。"""
    from types import SimpleNamespace

    import numpy as np
    from knowledge.processor.import_process.nodes import bge_embedding
    from knowledge.processor.import_process.nodes.item_name_recognition import ItemNameRecognitionNode

    node, store, _, _ = sdk
    rows = split("# 单屏\n<table><tr><td>最高刷新率</td><td>120 Hz</td></tr></table>\n"
                 "# 双屏\n<table><tr><td>最高刷新率</td><td>75 Hz</td></tr></table>")
    state = {"file_title": "设备手册"}
    ItemNameRecognitionNode()._backfill_item_name(state, rows, "D2")
    expected = ["# 单屏\n\n- 最高刷新率：120 Hz。", "# 双屏\n\n- 最高刷新率：75 Hz。"]
    inputs = []

    def encode(texts):
        inputs.extend(texts)
        size = len(texts)
        return dict(dense=np.eye(size, 1024, dtype=np.float32),
                    sparse=SimpleNamespace(indptr=np.arange(size + 1), indices=np.arange(size),
                                           data=np.ones(size, dtype=np.float32)))

    monkeypatch.setattr(bge_embedding, "get_bge_m3_model", lambda: SimpleNamespace(encode_documents=encode))
    monkeypatch.setattr(bge_embedding.get_config(), "embedding_batch_size", batch_size)
    embedded = bge_embedding.BgeEmbeddingNode()(state)
    assert inputs == ["D2\n" + text for text in expected]
    result = node(embedded)["chunks"]
    assert len(store.rows) == len(result) == 2
    for chunk, text in zip(result, expected, strict=True):
        wire = store.rows[int(chunk["chunk_id"])]
        assert wire["content"] == text and wire["title"] == text.splitlines()[0]
        assert wire["parent_title"] == wire["file_title"] == "设备手册"
        assert wire["item_name"] == "D2" and wire["part"] == 0


@pytest.mark.parametrize("position", ["before", "after"])
def test_chunk_part_is_not_a_sibling_model(split, position):
    """长章节自动编号和实际型号标题重名时，必须保留原有分片边界。"""
    long = "# D1\n" + "段落。\n" * 247 + "<table><tr><td>HDMI</td><td>0</td></tr></table>"
    if position == "before":
        doc = "# D1-1\nHDMI：2。\n" + long
    else:
        doc = long + "\n# D1-2\nHDMI：2。"
    rows = split(doc)
    assert len(rows) == 3
    parts = [r for r in rows if "part" in r]
    assert [r["part"] for r in parts] == [1, 2]
    assert not any("HDMI：2" in r["content"] for r in parts)
    assert "HDMI：0" in parts[1]["content"]


@pytest.mark.parametrize("leading", ["段落。", "参数值"])
def test_overlapping_sentence_preserves_table_notice(split, leading):
    from knowledge.processor.query_process.agent.grading import grade
    from knowledge.test.query.test_grading import NEG, POS, source
    html = f"<table><tr><td>注意</td><td>{NEG}</td></tr></table>"
    rows = split("# D1\n" + (leading + "\n") * 247 + html)
    assert len(rows) == 2 and rows[1]["part"] == 2
    assert f"{leading}\n- 注意：{NEG}" in rows[1]["content"]
    assert grade(*source(POS, *(row["content"] for row in rows)))[0].status == "missing"
