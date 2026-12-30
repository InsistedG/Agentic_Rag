"""TEST-310 / SC-310 商品身份必须由识别结果提供。"""
import logging
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import Mock

import pytest


@pytest.fixture
def item(isolated, monkeypatch, caplog):
    from knowledge.processor.import_process.nodes import item_name_recognition as module

    config = SimpleNamespace(item_model="local", item_name_chunk_k=3, item_name_collection="", milvus_url="")
    model, encoder, client = Mock(), Mock(), Mock()
    factory = Mock(return_value=model)
    monkeypatch.setattr(module, "get_config", lambda: config)
    monkeypatch.setattr(module, "get_llm_client", factory)
    monkeypatch.setattr(module, "get_bge_m3_model", encoder)
    monkeypatch.setattr(module, "get_milvus_client", client)
    caplog.set_level(logging.DEBUG, logger="import.item_name_recognition")
    state = dict(file_title="D2_marker", chunks=[dict(title="", content="body_marker", file_title="D2_marker")])
    return module.ItemNameRecognitionNode(config), state, factory, encoder, client


def _fails(item, caplog):
    from knowledge.processor.import_process.exceptions import LLMError

    node, state, factory, encoder, client = item
    before = deepcopy(state)
    with pytest.raises(LLMError) as exc:
        node.process(state)
    assert state == before and factory.call_count == 1
    assert factory.return_value.invoke.call_count <= 1
    assert "_marker" not in caplog.text + str(exc.value)
    assert exc.value.cause is None
    encoder.assert_not_called()
    client.assert_not_called()


@pytest.mark.parametrize("value", [
    None, [], {}, 17, False, ["D2"], b"D2", "", " ", "''", '""', "'  '", "“”", "‘ ’",
    "null", "None", "false", "true", "未知", "无法识别", "无法识别商品名称", '"未知"', "N/A",
    "D1\nD2", "D1\rD2", "D1\u2028D2", "D1\u2029D2", "D1\tD2", "D1\x00D2", "D2\x7f",
    "D1\u200bD2", "D1\u202eD2", "\ud800", "\ufeff", "\x60\x60\x60D2\x60\x60\x60", '{"item_name":"D2"}',
    '["D1","D2"]', '"D1", "D2"', '"D1', "'D2", "{}", "[]", '""D1""', '"D1\\nD2"',
    pytest.param("界" * 21846, id="too_many_bytes"),
])
def test_no_fallback(item, caplog, value):
    """TEST-310 / SC-310 模型没有明确返回单个名称时不允许借用文件名。"""
    item[2].return_value.invoke.return_value = SimpleNamespace(content=value)
    _fails(item, caplog)


@pytest.mark.parametrize("fault", ["unavailable", "timeout", "missing", "no_content"])
def test_client_fault(item, caplog, fault):
    factory = item[2]
    if fault == "unavailable":
        factory.side_effect = RuntimeError("create_marker")
    elif fault == "timeout":
        factory.return_value.invoke.side_effect = TimeoutError("transport_marker")
    else:
        factory.return_value.invoke.return_value = None if fault == "missing" else SimpleNamespace()
    _fails(item, caplog)


@pytest.mark.parametrize("response,expected", [
    ("D2_marker", "D2_marker"), (' " D2 " ', "D2"), ("'D2'", "D2"), ("“D2”", "D2"),
    ("\n D2 专业版 \r\n", "D2 专业版"), ("A+B / Pro", "A+B / Pro"),
    ("D'Art", "D'Art"), ('27" 显示器', '27" 显示器'), ("2026", "2026"),
    pytest.param("界" * 21845, "界" * 21845, id="max_bytes"),
])
def test_explicit_product(item, caplog, response, expected):
    node, state, factory, _, _ = item
    factory.return_value.invoke.return_value = SimpleNamespace(content=response)
    result = node.process(state)
    factory.assert_called_once_with(model="local", json_mode=False)
    assert result["item_name"] == result["chunks"][0]["item_name"] == expected
    assert "_marker" not in caplog.text
