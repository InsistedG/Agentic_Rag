"""独立本机双频工作台。只使用已核实的本机 CPU 模型和临时 Lite 实例。"""
import argparse
from collections import deque
from importlib import metadata
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory


def run(root, temp, lifetime, *, manual=False):
    if type(manual) is not bool:
        raise ValueError("invalid_preview_mode")
    if type(lifetime) is not int or not 1 <= lifetime <= 28800:
        raise ValueError("invalid_lifetime")
    required = {"pymilvus": "2.6.12", "milvus-lite": "3.2.2", "faiss-cpu": "1.10.0"}
    if any(metadata.version(name) != version for name, version in required.items()):
        raise RuntimeError("incompatible_lite_runtime")

    from knowledge.test.query import bge_probe

    bge_probe.check_models(root)
    stage = "encode-markdown-delivery" if manual else "encode-scoped-delivery"
    data = bge_probe.worker(stage, root, temp)
    sys.addaudithook(bge_probe._offline)

    from knowledge.test.query import agent_preview, bge_live_preview
    from knowledge.test.query.bge_live_runtime import warmup
    from knowledge.test.query.bge_milvus_index import LiteIndex
    from knowledge.test.query.bge_milvus_probe import verify
    from knowledge.test.query.bge_milvus_store import load_corpus, open_lite
    from knowledge.tools.reranker_utils import get_reranker_model

    model = get_reranker_model()
    warmup(model)
    with open_lite() as client:
        options = {"markdown_delivery": True} if manual else {"scoped_delivery": True}
        index = LiteIndex(data, client, modes=True, **options)
        load_corpus(client, index._documents, **({"markdown": True} if manual else {"distractors": True}))
        # 手册八题每种传输 33 次，原九题每种 35 次，另有同一会话交替 12 次。
        report = verify(index, model, **options)
        if report.get("ok") is not True or len(index.search_log) != (78 if manual else 82):
            raise RuntimeError("scoped_not_eligible")
        index.search_log = deque(maxlen=0)

        def create(patch, origin):
            if manual:
                return bge_live_preview.create_manual_reader(patch, origin, index, model)
            return bge_live_preview.create_scoped_preview(patch, origin, index, model)

        port = bge_live_preview.MANUAL_PORT if manual else bge_live_preview.SCOPED_PORT
        agent_preview.serve(create, port, lifetime)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("root", type=Path, help="本机 BAAI 模型目录")
    parser.add_argument("--packages", type=Path, required=True, help="本机 Lite 插件目录")
    parser.add_argument("--manual", action="store_true", help="仅开启独立手册原文核验页")
    parser.add_argument("--lifetime", type=int, default=28800)
    args = parser.parse_args(argv)
    try:
        if not sys.flags.isolated:
            raise ValueError("invalid_environment")
        sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
        from knowledge.test.query.bge_live_preview import offline_environment
        from knowledge.test.query.preview_launcher import LOCAL, single_start
        from knowledge.test.query.qwen_lite_preview import _local

        if not all(map(_local, (args.root, args.packages))):
            raise ValueError("invalid_directory")
        lock = "manual-service.lock" if args.manual else "scoped-service.lock"
        with single_start(LOCAL / lock) as acquired:
            if not acquired:
                print("双频工作台已在加载或运行。", file=sys.stderr)
                return 1
            with TemporaryDirectory(prefix="scoped-live-") as temp:
                env = offline_environment(args.root, temp, os.environ)
                os.environ.clear()
                os.environ.update(env)
                sys.path.append(str(args.packages))
                run(args.root, temp, args.lifetime, **({"manual": True} if args.manual else {}))
    except Exception as error:
        print("双频工作台未启动，请核对模型、插件、预检和端口。", type(error).__name__, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
