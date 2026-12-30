"""单独启动实时规划工作台。只在当前进程使用已准备的本机模型和临时向量库。"""
import argparse
from collections import deque
from importlib import metadata
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory


def run(root, qwen, temp, lifetime):
    if type(lifetime) is not int or not 1 <= lifetime <= 28800:
        raise ValueError("invalid_lifetime")
    required = {"pymilvus": "2.6.12", "milvus-lite": "3.2.2", "faiss-cpu": "1.10.0"}
    if any(metadata.version(name) != version for name, version in required.items()):
        raise RuntimeError("incompatible_lite_runtime")

    from knowledge.test.query import bge_probe

    bge_probe.check_models(root)
    data = bge_probe.worker("encode-delivery", root, temp)
    sys.addaudithook(bge_probe._offline)

    from knowledge.test.query import agent_preview, bge_live_preview, qwen_probe
    from knowledge.test.query.bge_cases import cases
    from knowledge.test.query.bge_live_runtime import warmup
    from knowledge.test.query.bge_milvus_index import LiteIndex
    from knowledge.test.query.bge_milvus_store import load_corpus, open_lite
    from knowledge.test.query.qwen_planner import QwenPlanner, scoped_prompt
    from knowledge.tools.reranker_utils import get_reranker_model

    planner = QwenPlanner.load(qwen)
    with scoped_prompt():
        # 五题在同一模型上各生成一次，未通过时不得启动监听或回退。
        counts = qwen_probe._group(planner, True)["counts"]
        keys = [row["case"] for row in planner.records if row["scoped"] is True]
        if (len(planner.records) != 5 or keys != list(cases())
                or counts.keys() != {"total", "schema", "coverage", "dag", "authorized", "accepted"}
                or any(type(n) is not int or n != 5 for n in counts.values())):
            raise RuntimeError("qwen_not_eligible")
        model = get_reranker_model()
        warmup(model)
        with open_lite() as client:
            index = LiteIndex(data, client)
            load_corpus(client, index._documents)
            # 仅实验命令需要累计日志。常驻预览不保留跨请求的规划和检索记录。
            planner.records = deque(maxlen=0)
            index.search_log = deque(maxlen=0)

            def create(patch, origin):
                return bge_live_preview.create_qwen_preview(patch, origin, index, model, planner=planner)

            agent_preview.serve(create, 18771, lifetime)


def _local(path):
    if not path.is_absolute() or path.drive.startswith("\\"):
        return False
    if path.drive:
        from ctypes import windll

        if windll.kernel32.GetDriveTypeW(path.anchor) not in (2, 3, 5, 6):
            return False
    return path.is_dir() and path.resolve() == path


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("root", type=Path, help="BAAI 模型目录")
    parser.add_argument("--qwen", type=Path, required=True, help="Qwen2.5-1.5B-Instruct 模型目录")
    parser.add_argument("--packages", type=Path, required=True, help="已核对的本机插件目录")
    parser.add_argument("--lifetime", type=int, default=28800)
    args = parser.parse_args(argv)
    try:
        if not sys.flags.isolated or not all(map(_local, (args.root, args.qwen, args.packages))):
            raise ValueError("invalid_environment")
        sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
        from knowledge.test.query.bge_live_preview import offline_environment
        from knowledge.test.query.preview_launcher import LOCAL, single_start

        with single_start(LOCAL / "qwen-service.lock") as acquired:
            if not acquired:
                print("本机规划工作台已在加载或运行。", file=sys.stderr)
                return 1
            with TemporaryDirectory(prefix="qwen-live-") as temp:
                env = offline_environment(args.root, temp, os.environ)
                os.environ.clear()
                os.environ.update(env)
                sys.path.append(str(args.packages))
                run(args.root, args.qwen, temp, args.lifetime)
    except Exception as error:
        print("本机规划工作台未完成，请检查本机环境、模型和端口。", type(error).__name__, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
