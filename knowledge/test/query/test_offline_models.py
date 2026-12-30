"""隔离离线装配、模型首次构造和缓存。无需加载真实权重或访问网络。"""
import builtins
import importlib.util
import logging
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest


@pytest.fixture
def models(isolated, monkeypatch):
    """只拦截可选模型包。即使前序测试加载过模块，也观察本次导入行为。"""
    probe = SimpleNamespace(imports=[], available={})
    original = builtins.__import__

    def controlled(name, *args, **kwargs):
        # 第三方 transformers 可能探测 torch，模拟其缺失，另行检查两个 BGE 包零导入。
        if name == "torch":
            raise ModuleNotFoundError("SYNTHETIC_PRIVATE", name=name)
        if name == "FlagEmbedding" or name.startswith(("FlagEmbedding.", "pymilvus.model")):
            probe.imports.append(name)
            if name not in probe.available:
                raise ModuleNotFoundError("SYNTHETIC_PRIVATE", name=name)
            return probe.available[name]
        return original(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", controlled)
    return probe


def fresh(name):
    """每个测试使用独立模块实例，避免污染其他测试的已加载模块和模型单例。"""
    path = Path(__file__).resolve().parents[2] / "tools" / (name + ".py")
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("name", ["embedding_utils", "reranker_utils"])
def test_offline_models_import(models, name):
    """TEST-161 / SC-161 加载工具模块不依赖可选模型包。"""
    fresh(name)
    assert not models.imports


def test_offline_models_no_path(models, monkeypatch, caplog):
    """TEST-161 / SC-161 无重排路径时不导入模型，保留已有降级提示。"""
    monkeypatch.delenv("BGE_RERANKER_LARGE", raising=False)
    module = fresh("reranker_utils")
    assert module.get_reranker_model() is None
    assert "未配置" in caplog.text and not models.imports


def test_offline_models_lab(models, monkeypatch):
    """TEST-161 / SC-161 合成预览的真实替身安装、向量编码和重排不加载模型。"""
    import knowledge.tools
    from knowledge.test.query.decision_samples import DecisionLab

    enc, rr = fresh("embedding_utils"), fresh("reranker_utils")
    monkeypatch.setattr(knowledge.tools, "embedding_utils", enc, raising=False)
    monkeypatch.setattr(knowledge.tools, "reranker_utils", rr, raising=False)
    lab = DecisionLab()
    lab.install(monkeypatch)
    assert enc.generate_hybrid_embeddings(["A1"])["dense"]
    assert rr.get_reranker_model().compute_score([("A1", "接口")]) == [.9]
    assert lab.calls["encode"] == lab.calls["rerank"] == 1
    assert not models.imports


@pytest.mark.parametrize("config, options, expected", [
    ({}, {}, ("BAAI/bge-m3", "cuda:0", True)),
    (dict(bge_m3_path="SYNTH_PATH", bge_device="SYNTH_DEVICE", bge_fp16=False),
     {}, ("SYNTH_PATH", "SYNTH_DEVICE", False)),
    (dict(bge_device="cuda:1", bge_fp16=True),
     dict(device="cpu", use_fp16=False), ("BAAI/bge-m3", "cpu", False)),
])
def test_offline_models_embedding(models, monkeypatch, caplog, config, options, expected):
    """TEST-161 / SC-161 嵌入按显式参数、配置、默认值的优先级构造一次。"""
    caplog.set_level(logging.INFO)
    factory = Mock()
    models.available["pymilvus.model.hybrid"] = SimpleNamespace(BGEM3EmbeddingFunction=factory)
    enc = fresh("embedding_utils")
    monkeypatch.setattr(enc, "get_config", lambda: SimpleNamespace(**config))
    assert not models.imports
    assert enc.get_bge_m3_model(**options) is factory.return_value
    assert enc.get_bge_m3_model() is factory.return_value
    assert models.imports == ["pymilvus.model.hybrid"]
    path, device, fp16 = expected
    factory.assert_called_once_with(model_name=path, device=device, use_fp16=fp16)
    assert "SYNTH_" not in caplog.text


@pytest.mark.parametrize("custom", [False, True])
def test_offline_models_reranker(models, monkeypatch, caplog, custom):
    """TEST-161 / SC-161 重排沿用原参数和缓存。"""
    caplog.set_level(logging.INFO)
    monkeypatch.setenv("BGE_RERANKER_LARGE", "SYNTH_PATH")
    for key, value in (("BGE_RERANKER_DEVICE", "SYNTH_DEVICE"), ("BGE_RERANKER_FP16", "0")):
        if custom:
            monkeypatch.setenv(key, value)
        else:
            monkeypatch.delenv(key, raising=False)
    factory = Mock()
    models.available["FlagEmbedding"] = SimpleNamespace(FlagReranker=factory)
    rr = fresh("reranker_utils")
    assert not models.imports
    assert rr.get_reranker_model() is factory.return_value
    monkeypatch.delenv("BGE_RERANKER_LARGE")
    assert rr.get_reranker_model() is factory.return_value
    assert models.imports == ["FlagEmbedding"]
    factory.assert_called_once_with(model_name_or_path="SYNTH_PATH",
                                    device="SYNTH_DEVICE" if custom else "cuda:0",
                                    use_fp16=not custom)
    assert "SYNTH_" not in caplog.text


def test_offline_models_retry(models, monkeypatch, caplog):
    """TEST-161 / SC-161 缺包和构造失败时，嵌入向上传播，重排降级，恢复后可重试。"""
    caplog.set_level(logging.INFO)
    monkeypatch.setenv("BGE_RERANKER_LARGE", "SYNTH_PATH")
    enc, rr = fresh("embedding_utils"), fresh("reranker_utils")
    monkeypatch.setattr(enc, "get_config", lambda: SimpleNamespace(bge_m3_path="SYNTH_PATH"))
    with pytest.raises(ModuleNotFoundError, match="SYNTHETIC_PRIVATE"):
        enc.get_bge_m3_model()
    assert rr.get_reranker_model() is None
    assert models.imports == ["pymilvus.model.hybrid", "FlagEmbedding"]

    embedder, ranker = object(), object()
    models.available["pymilvus.model.hybrid"] = SimpleNamespace(
        BGEM3EmbeddingFunction=Mock(side_effect=[RuntimeError("SYNTH_ERROR"), embedder]))
    models.available["FlagEmbedding"] = SimpleNamespace(
        FlagReranker=Mock(side_effect=[RuntimeError("SYNTH_ERROR"), ranker]))
    with pytest.raises(RuntimeError, match="SYNTH_ERROR"):
        enc.get_bge_m3_model()
    assert rr.get_reranker_model() is None
    assert enc.get_bge_m3_model() is embedder
    assert rr.get_reranker_model() is ranker
    assert caplog.text.count("Reranker 模型加载失败") == 2
    assert "SYNTH" not in caplog.text
