"""独立命令。只将冻结合成手册写入本次临时实例，使用本机 CPU 权重。"""
import argparse
from collections import Counter
from contextlib import redirect_stdout
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from time import perf_counter


_DEFAULT_PLANNER = object()


class _Session:
    """仅在交替核验中复用第一题的会话，禁止服务静默换号。"""
    def __init__(self, client):
        self.client = client
        self.sid = None

    def post(self, url, *, json, headers):
        if self.sid is not None:
            json = {**json, "session_id": self.sid}
        response = self.client.post(url, json=json, headers=headers)
        sid = response.json()["session_id"]
        if not sid or (self.sid is not None and sid != self.sid):
            raise ValueError("mode_session_changed")
        self.sid = sid
        return response

    def get(self, url):
        return self.client.get(url)


def _verify_modes(client, index, *, hits_per_search=5):
    from knowledge.processor.query_process.agent.planning import search_text
    from knowledge.test.query.bge_bindings import hyde_text
    from knowledge.test.query.bge_modes import mode_cases
    from knowledge.test.query.bge_terminal import submit

    questions = mode_cases()
    switch = [("D1", False), ("D1-60", True), ("D1", False)]
    groups = {"sync": [(key, False) for key in questions],
              "sse": [(key, True) for key in questions], "switch": switch}
    report = {"ok": True}
    for mode, tests in groups.items():
        target = _Session(client) if mode == "switch" else client
        rows = []
        for case, stream in tests:
            expected = [search_text(g) for g in questions[case].goals]
            if case == "D3":
                expected.append(hyde_text())
            start = len(index.search_log)
            try:
                result = submit(target, case, stream, modes=True)
                row = dict(case=case, outcome=result["outcome"], citations=len(result["citation_origins"]))
            except Exception:
                # 不丢弃失败分母，也不将原始响应或内部异常写入报告。
                row = dict(case=case, outcome=None, citations=0, error="terminal_failed")
            actual = index.search_log[start:]
            row["searches"] = len(actual)
            if Counter(actual) != Counter(expected):
                row["error"] = "target_mismatch"
            rows.append(row)
        n = sum(row["searches"] for row in rows)
        refs = sum(row["citations"] for row in rows)
        totals = (3, 12, 12) if mode == "switch" else (9, 35, 34)
        if (len(rows), n, refs) != totals or any("error" in row for row in rows):
            report["ok"] = False
        report[mode] = dict(rows=rows, searches=n, hits=hits_per_search * n, citations=refs)
    return report


def verify(index, model, *, planner=_DEFAULT_PLANNER, modes=False, scoped_delivery=False, markdown_delivery=False):
    flags = (modes, scoped_delivery, markdown_delivery)
    if (any(type(flag) is not bool for flag in flags) or sum(flags) > 1
            or any(flags) and planner is not _DEFAULT_PLANNER):
        raise ValueError("invalid_lite_mode")
    from fastapi.testclient import TestClient
    from pytest import MonkeyPatch

    from knowledge.processor.query_process.agent.planning import search_text
    from knowledge.test.query.bge_bindings import hyde_text
    from knowledge.test.query.bge_cases import cases
    from knowledge.test.query.bge_live_preview import ORIGIN, create_preview
    from knowledge.test.query.bge_terminal import submit

    report = {}
    options = {} if planner is _DEFAULT_PLANNER else {"planner": planner}
    with MonkeyPatch.context() as patch:
        if markdown_delivery:
            from knowledge.test.query.bge_live_preview import create_markdown_preview
            app = create_markdown_preview(patch, ORIGIN, index, model)
        elif modes or scoped_delivery:
            from knowledge.test.query.bge_live_preview import create_mode_preview
            if scoped_delivery and getattr(index, "_scoped_delivery", None) is not True:
                raise ValueError("wrong_delivery_index")
            app = create_mode_preview(patch, ORIGIN, index, model, scoped_delivery=scoped_delivery)
        else:
            app = create_preview(patch, ORIGIN, index, model, **options)
        with TestClient(app, base_url=ORIGIN, headers={"Origin": ORIGIN}) as client:
            if markdown_delivery:
                from knowledge.test.query.bge_markdown_delivery import verify_groups
                return verify_groups(client, index)
            if modes or scoped_delivery:
                return _verify_modes(client, index, hits_per_search=10 if scoped_delivery else 5)
            for mode, stream in (("sync", False), ("sse", True)):
                searches = citations = 0
                for case, intent in cases().items():
                    start = len(index.search_log)
                    row = submit(client, case, stream)
                    expected = [search_text(g) for g in intent.goals]
                    if case == "D3":
                        expected.append(hyde_text())
                    actual = index.search_log[start:]
                    if Counter(actual) != Counter(expected):
                        raise ValueError("lite_target_mismatch")
                    searches += len(actual)
                    citations += len(row["citation_origins"])
                if searches != 19 or citations != 18:
                    raise ValueError("lite_delivery_counts")
                # 每次登记前逐一核过五个不同的主键与完整正文。
                report[mode] = dict(searches=searches, hits=searches * 5, citations=citations)
    return report


def _run(root, temp, *, modes=False, distractors=False, scoped=False, scoped_delivery=False, markdown=False,
         markdown_delivery=False):
    flags = (modes, distractors, scoped, scoped_delivery, markdown, markdown_delivery)
    if any(type(flag) is not bool for flag in flags) or sum(flags) > 1:
        raise ValueError("invalid_lite_mode")
    from importlib import metadata
    from knowledge.test.query import bge_probe

    required = {"pymilvus": "2.6.12", "milvus-lite": "3.2.2", "faiss-cpu": "1.10.0"}
    versions = {name: metadata.version(name) for name in required}
    if versions != required:
        raise RuntimeError("incompatible_lite_runtime")
    bge_probe.check_models(root)
    start = perf_counter()
    stage = "encode-modes" if modes else "encode-delivery"
    if scoped_delivery:
        stage = "encode-scoped-delivery"
    if markdown:
        stage = "encode-markdown"
    if markdown_delivery:
        stage = "encode-markdown-delivery"
    data = bge_probe.worker("encode-distractors" if distractors or scoped else stage, root, temp)
    encoded = perf_counter()
    sys.addaudithook(bge_probe._offline)

    from knowledge.test.query.bge_live_runtime import warmup
    from knowledge.test.query.bge_milvus_index import LiteIndex
    from knowledge.test.query.bge_milvus_store import load_corpus, open_lite
    from knowledge.tools.reranker_utils import get_reranker_model

    model = get_reranker_model()
    warmup(model)
    if distractors or scoped or markdown:
        if markdown:
            from knowledge.test.query.bge_markdown import compare
        else:
            from knowledge.test.query.bge_distractors import compare

        prepared = perf_counter()
        report = compare(data) if markdown else compare(data, scoped=scoped)
        return dict(backend="milvus-lite", versions=versions, results=report, encode_s=round(encoded - start, 3),
                    setup_s=round(prepared - encoded, 3), comparison_s=round(perf_counter() - prepared, 3))
    with open_lite() as client:
        options = {"modes": True} if modes else {}
        if markdown_delivery:
            index = LiteIndex(data, client, modes=True, markdown_delivery=True)
            load_corpus(client, index._documents, markdown=True)
            options = {"markdown_delivery": True}
        elif scoped_delivery:
            index = LiteIndex(data, client, modes=True, scoped_delivery=True)
            load_corpus(client, index._documents, distractors=True)
            options = {"scoped_delivery": True}
        else:
            index = LiteIndex(data, client, **options)
            load_corpus(client, index._documents)
        prepared = perf_counter()
        report = verify(index, model, **options)
        delivered = perf_counter()
    return dict(backend="milvus-lite", versions=versions, results=report, encode_s=round(encoded - start, 3),
                setup_s=round(prepared - encoded, 3), delivery_s=round(delivered - prepared, 3))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="已核实的本机 BAAI 权重目录")
    parser.add_argument("--packages", type=Path, help="已核实的可选插件安装目录")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--markdown-delivery", action="store_true", help="核对双频原句、同片冲突和完整候选交付")
    group.add_argument("--markdown", action="store_true", help="实际 Markdown 切片首轮双频原句对照")
    group.add_argument("--scoped-delivery", action="store_true", help="扩展手册上核对九题、条件筛选与两种传输")
    group.add_argument("--scoped-distractors", action="store_true", help="在融合前排除手册中条件明确不同的声明")
    group.add_argument("--distractors", action="store_true", help="对照同型号五片与十五片的证据覆盖")
    group.add_argument("--modes", action="store_true", help="独立核对 75Hz 与 60Hz 的目标与原片")
    args = parser.parse_args()
    if not sys.flags.isolated:
        parser.error("请使用独立解释器 -I")
    if args.packages:
        if (not args.packages.is_absolute() or args.packages.drive.startswith("\\")
                or not args.packages.is_dir()):
            parser.error("插件必须在本机绝对目录")
        sys.path.append(str(args.packages))
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
    from knowledge.test.query.bge_live_preview import offline_environment

    try:
        with TemporaryDirectory(prefix="bge-hybrid-") as temp, redirect_stdout(sys.stderr):
            env = offline_environment(args.root, temp, os.environ)
            os.environ.clear()
            os.environ.update(env)
            options = {"distractors": True} if args.distractors else {}
            if args.scoped_distractors:
                options["scoped"] = True
            if args.scoped_delivery:
                options["scoped_delivery"] = True
            if args.markdown:
                options["markdown"] = True
            if args.markdown_delivery:
                options["markdown_delivery"] = True
            result = _run(args.root, temp, modes=args.modes, **options)
    except Exception as error:
        print("本机混合检索未通过", type(error).__name__, file=sys.stderr)
        return 1
    print(json.dumps(result, allow_nan=False))
    checked = args.modes or bool(options)
    return int(checked and result["results"].get("ok") is not True)


if __name__ == "__main__":
    sys.exit(main())
