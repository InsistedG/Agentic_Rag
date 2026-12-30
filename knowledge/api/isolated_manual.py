"""独立问答的可选本地 BGE 隔离入口。不改变默认启动方式。"""
import argparse
from pathlib import Path

from knowledge.tools.bge_process import LocalProcess
from knowledge.tools.bge_runtime import Runtime, use
from knowledge.tools.bge_worker import environment


def session(config, *, factory=None):
    from dotenv import dotenv_values

    # 只保留经校验的模型配置。重建时沿用同一份配置，不再读取配置文件。
    values = dotenv_values(config, interpolate=False)
    keys = ("BGE_M3_PATH", "BGE_RERANKER_LARGE", "BGE_DEVICE", "BGE_RERANKER_DEVICE",
            "BGE_FP16", "BGE_RERANKER_FP16")
    allowed = environment({key: values[key] for key in keys if values.get(key)})
    settings = {key: allowed[key] for key in keys}
    construct = LocalProcess if factory is None else factory
    return use(Runtime(lambda: construct(settings)))


def main():
    from knowledge.api import live_manual

    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--config", type=Path, required=True)
    args, _ = parser.parse_known_args()
    try:
        with session(args.config):
            live_manual.main()
    except Exception as exc:
        raise SystemExit(f"ISOLATED_START_FAILED {type(exc).__name__}") from None


if __name__ == "__main__":
    main()
