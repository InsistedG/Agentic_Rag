"""BGE-Reranker 模型工具

交叉编码器精排模型，单例模式加载。
"""

from __future__ import annotations

import os
import logging
from typing import TYPE_CHECKING, Optional

if TYPE_CHECKING:
    from FlagEmbedding import FlagReranker
else:
    def FlagReranker(*args, **kwargs):
        """保留可替换的构造入口，仅在实际加载模型时引入可选依赖。"""
        from inspect import Parameter, signature

        from FlagEmbedding import FlagReranker as constructor

        # 新版通过 devices 选设备，误传 device 会被 **kwargs 静默接收。
        try:
            params = signature(constructor).parameters
        except (TypeError, ValueError):
            params = {}  # 无可读签名时保留旧约定，不试构造。
        devices = params.get("devices")
        if ("device" in kwargs and "devices" not in kwargs
                and "device" not in params and devices is not None
                and devices.kind in (Parameter.POSITIONAL_OR_KEYWORD, Parameter.KEYWORD_ONLY)):
            kwargs["devices"] = kwargs.pop("device")
        return constructor(*args, **kwargs)

logger = logging.getLogger("import.reranker")

_reranker: Optional[FlagReranker] = None


def get_reranker_model() -> Optional[FlagReranker]:
    """获取 BGE-Reranker 模型单例。

    Returns:
        FlagReranker 实例，加载失败返回 None。
    """
    global _reranker
    from knowledge.tools.bge_runtime import current
    runtime = current()
    if runtime is not None:
        return runtime
    if _reranker is not None:
        return _reranker

    model_path = os.getenv("BGE_RERANKER_LARGE", "")
    device = os.getenv("BGE_RERANKER_DEVICE", "cuda:0")
    use_fp16 = os.getenv("BGE_RERANKER_FP16", "1") == "1"

    if not model_path:
        logger.warning("BGE_RERANKER_LARGE 未配置，重排序将降级")
        return None

    try:
        logger.info("加载 Reranker 模型")
        _reranker = FlagReranker(
            model_name_or_path=model_path,
            device=device,
            use_fp16=use_fp16,
        )
        logger.info("Reranker 模型加载完成")
        return _reranker
    except Exception:
        logger.error("Reranker 模型加载失败")
        return None
