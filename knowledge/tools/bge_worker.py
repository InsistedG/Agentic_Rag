"""本机 BGE 子进程。协议独占原 stdout，单请求失败即退出。"""
import os
from pathlib import Path
import re
import sys

from . import bge_protocol as protocol


def environment(settings):
    """不继承应用配置，也不向模型库提供在线下载和追踪开关。"""
    env = {name: os.environ[name] for name in (
        "SYSTEMROOT", "WINDIR", "COMSPEC", "PATH", "PATHEXT", "TEMP", "TMP", "TMPDIR",
        "USERPROFILE", "HOME", "LOCALAPPDATA", "APPDATA", "PROGRAMDATA", "CUDA_VISIBLE_DEVICES",
        "NUMBER_OF_PROCESSORS", "PROCESSOR_ARCHITECTURE",
    ) if name in os.environ}
    for key in ("BGE_M3_PATH", "BGE_RERANKER_LARGE"):
        value = settings.get(key)
        if (type(value) is not str or "\0" in value or value.startswith(("//", "\\\\"))
                or not Path(value).is_absolute() or not Path(value).is_dir()):
            raise ValueError("missing_local_bge")
        env[key] = value
    for key in ("BGE_DEVICE", "BGE_RERANKER_DEVICE"):
        value = settings.get(key, "cuda:0")
        if type(value) is not str or not re.fullmatch(r"cpu|cuda(?::[0-9]{1,3})?", value):
            raise ValueError("invalid_device")
        env[key] = value
    for key, default, valid in (("BGE_FP16", "True", {"true", "false"}),
                                ("BGE_RERANKER_FP16", "1", {"0", "1"})):
        value = settings.get(key, default)
        if type(value) is not str or value.lower() not in valid:
            raise ValueError("invalid_precision")
        env[key] = value
    env.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", PYTHON_DOTENV_DISABLED="1",
               HF_HUB_DISABLE_TELEMETRY="1", DO_NOT_TRACK="1", PYTHONUTF8="1",
               TOKENIZERS_PARALLELISM="false")
    return env


def serve(source, sink, embed, rank):
    def compute(seq, op, args):
        try:
            value = (rank if op == "rank" else embed)(args)
        except Exception:
            raise RuntimeError("inference_failed") from None
        if op == "rank" and len(args) == 1 and type(value) in (int, float):
            value = [value]
        frame = protocol.packet(seq, op, value)
        protocol.response(frame, seq, op, len(args))
        return frame

    compute(1, "embed", ["显示器 HDMI 连接"])
    compute(2, "rank", [["连接", "显示器"], ["连接", "键盘"]])
    sink.write(protocol.packet(0, "ready", True))
    sink.flush()
    previous = 0
    while frame := source.readline(protocol.MAX_FRAME + 1):
        seq, op, args = protocol.unpack(frame)
        if seq <= previous:
            raise ValueError("invalid_sequence")
        previous = seq
        sink.write(compute(seq, op, args))
        sink.flush()


def main():
    with os.fdopen(os.dup(sys.stdout.fileno()), "wb") as sink:
        os.dup2(sys.stderr.fileno(), sys.stdout.fileno())
        from .embedding_utils import generate_hybrid_embeddings
        from .reranker_utils import get_reranker_model

        def rank(pairs):
            return get_reranker_model().compute_score(pairs)

        serve(sys.stdin.buffer, sink, generate_hybrid_embeddings, rank)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        raise SystemExit(1) from None
