"""TEST-273 / SC-273 不加载真实模型，验证不同 FlagEmbedding 版本的设备参数。"""
from types import SimpleNamespace

import pytest

from knowledge.test.query.test_offline_models import fresh, models


@pytest.fixture
def adapter(models, monkeypatch):
    monkeypatch.setenv("BGE_RERANKER_LARGE", "SYNTH_PATH")
    monkeypatch.setenv("BGE_RERANKER_DEVICE", "cpu")
    monkeypatch.setenv("BGE_RERANKER_FP16", "0")
    module = fresh("reranker_utils")
    assert not models.imports

    def install(factory):
        models.available["FlagEmbedding"] = SimpleNamespace(FlagReranker=factory)
        return module

    return install


def test_bge_device_modern(adapter, models, monkeypatch):
    """新版签名会静默接纳错误的 device。必须由 devices 真正选中 CPU。"""
    calls = []

    class Modern:
        def __init__(self, model_name_or_path, use_fp16=True, devices=None, **kwargs):
            calls.append((model_name_or_path, use_fp16, devices, kwargs))
            self.target_devices = [devices] if devices else ["auto"]

    module = adapter(Modern)
    model = module.get_reranker_model()
    assert model.target_devices == ["cpu"]
    monkeypatch.setenv("BGE_RERANKER_DEVICE", "cuda:0")
    assert module.get_reranker_model() is model
    assert calls == [("SYNTH_PATH", False, "cpu", {})]
    assert models.imports == ["FlagEmbedding"]


def test_bge_device_keyword_only(adapter):
    def strict(*, model_name_or_path, use_fp16, devices):
        return model_name_or_path, use_fp16, devices

    assert adapter(strict).get_reranker_model() == ("SYNTH_PATH", False, "cpu")


def _old(model_name_or_path, use_fp16, device):
    return device


def _both(*, device=None, devices=None, **kwargs):
    assert devices is None
    return device


def _variadic(*args, **kwargs):
    assert "devices" not in kwargs
    return kwargs["device"]


def _named_variadic(**devices):
    return _variadic(**devices)


def _positional(devices=None, /, **kwargs):
    assert devices is None
    return _variadic(**kwargs)


@pytest.mark.parametrize("factory", [_old, _both, _variadic, _named_variadic, _positional])
def test_bge_device_legacy(adapter, factory):
    """只认声明为关键字参数的 devices，双名称和可变参数维持旧契约。"""
    assert adapter(factory).get_reranker_model() == "cpu"


@pytest.mark.parametrize("error", [TypeError, ValueError])
def test_bge_device_opaque_signature(adapter, error):
    class Opaque:
        @property
        def __signature__(self):
            raise error("signature unavailable")

        def __call__(self, **kwargs):
            return _variadic(**kwargs)

    assert adapter(Opaque()).get_reranker_model() == "cpu"


@pytest.mark.parametrize("error", [TypeError, ValueError, RuntimeError])
def test_bge_device_no_retry_on_failure(adapter, caplog, error):
    """构造错误只按原路径降级。下一次显式加载才重试，成功后走缓存。"""
    calls = []
    ranker = object()

    def factory(*, devices=None, **kwargs):
        calls.append((devices, kwargs))
        if len(calls) == 1:
            raise error("SYNTH_PRIVATE")
        return ranker

    module = adapter(factory)
    assert module.get_reranker_model() is None
    expected = ("cpu", {"model_name_or_path": "SYNTH_PATH", "use_fp16": False})
    assert calls == [expected]
    assert caplog.text.count("Reranker 模型加载失败") == 1
    assert "SYNTH" not in caplog.text
    assert module.get_reranker_model() is module.get_reranker_model() is ranker
    assert calls == [expected, expected]


def test_bge_device_constructor_propagates(adapter):
    """兼容入口只转换参数，异常直接交给调用方。"""
    def fail(*, devices):
        raise TypeError("construction failed")

    with pytest.raises(TypeError, match="construction failed"):
        adapter(fail).FlagReranker(device="cpu")
