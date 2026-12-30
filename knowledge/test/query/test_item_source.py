"""TEST-309 / SC-309 验证实际分块输出，末片也应在模型调用之前检查。"""
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

_MISSING = object()


@pytest.fixture
def source(isolated, monkeypatch):
    from knowledge.processor.import_process.nodes import item_name_recognition as node

    config = SimpleNamespace(item_name_chunk_k=3, item_model="offline", item_name_collection="", milvus_url="")
    model, bge, store = Mock(), Mock(), Mock()
    model.invoke.return_value = SimpleNamespace(content="D2")
    monkeypatch.setattr(node, "get_config", lambda: config)
    monkeypatch.setattr(node, "get_llm_client", lambda **kw: model)
    monkeypatch.setattr(node, "get_bge_m3_model", bge)
    monkeypatch.setattr(node, "get_milvus_client", store)
    rows = [dict(title="", content=f"part_{i}", file_title="readme") for i in range(4)]
    return node.ItemNameRecognitionNode(config), dict(file_title="readme", chunks=rows), config, model, bge, store


def _reject(source):
    from knowledge.processor.import_process.exceptions import ValidationError

    node, state, _, model, bge, store = source
    before = deepcopy(state)
    with pytest.raises(ValidationError):
        node.process(state)
    assert state == before
    model.invoke.assert_not_called()
    bge.assert_not_called()
    store.assert_not_called()


@pytest.mark.parametrize("field,value", [
    ("file_title", "other"), ("title", None), ("parent_title", False), ("content", " \n"),
    ("content", 7), ("part", False), ("part", 128), ("part", -129), ("part", "2"),
    ("item_name", "D2"), ("item_name", ""), ("chunk_id", None), ("dense_vector", []), ("extra", 1),
    ("file_title", 1), ("content", "\ud800"),
    *[(field, _MISSING) for field in ("content", "title", "file_title")],
])
def test_invalid_last_chunk(source, field, value):
    """TEST-309 / SC-309 末片超出前三片，仍须在模型调用前核对。"""
    row = source[1]["chunks"][-1]
    if value is _MISSING:
        del row[field]
    else:
        row[field] = value
    _reject(source)


@pytest.mark.parametrize("field", ["content", "title", "parent_title", "file_title"])
def test_byte_limit(source, field):
    state = source[1]
    value = "界" * 21846
    state["chunks"][-1][field] = value
    if field == "file_title":
        state["file_title"] = value
        for row in state["chunks"]:
            row["file_title"] = value
    _reject(source)


@pytest.mark.parametrize("fault", ["alias", "not_row", "empty", "owner", "bad_owner", "not_list",
                                   "space", "integer", "zero", "negative", "bool", "float"])
def test_bad_batch(source, fault):
    _, state, config, *_ = source
    rows = state["chunks"]
    if fault == "alias":
        rows[-1] = rows[0]
    elif fault == "not_row":
        rows[-1] = "broken"
    elif fault == "empty":
        state["chunks"] = []
    elif fault in ("owner", "bad_owner"):
        state["item_name"] = "D2" if fault == "owner" else None
    elif fault == "not_list":
        state["chunks"] = tuple(rows)
    elif fault in ("space", "integer"):
        state["file_title"] = "  " if fault == "space" else 5
        for row in rows:
            row["file_title"] = state["file_title"]
    else:
        config.item_name_chunk_k = {"zero": 0, "negative": -1, "bool": True, "float": 1.5}[fault]
    _reject(source)


def test_snapshot_and_window(source):
    node, state, _, model, _, _ = source
    state["item_name"] = ""
    original = state["chunks"]
    original[0].update(parent_title="章节", part=127)
    original[1].update(content="界" * 21845, part=-128)
    before = deepcopy(original)

    def identify(messages):
        original[-1]["content"] = "post_validation_change"
        return SimpleNamespace(content="D2")

    model.invoke.side_effect = identify
    result = node.process(state)
    assert result["item_name"] == "D2"
    assert result["chunks"] == [dict(row, item_name="D2") for row in before]
    assert all("item_name" not in row for row in original)
    prompt = model.invoke.call_args.args[0][-1].content
    assert "part_0" in prompt and "part_2" in prompt and "part_3" not in prompt
    assert "界" * 800 + "..." in prompt and "界" * 801 not in prompt


def test_real_split_result(source, monkeypatch):
    from knowledge.processor.import_process.nodes.document_split_node import DocumentSplitNode

    node, state, *_ = source
    split = DocumentSplitNode()
    monkeypatch.setattr(split, "_backup_chunks", lambda *args: None)
    split.process(dict_state := {"file_title": "readme", "md_content": "# D2\n\n双屏输出\n\n## VGA\n\n规格"})
    state["chunks"] = dict_state["chunks"]
    assert len(state["chunks"]) == 2
    assert all(x["item_name"] == "D2" for x in node.process(state)["chunks"])
