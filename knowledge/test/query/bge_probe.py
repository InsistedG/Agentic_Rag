"""显式启动本机 BGE 实验。普通测试与导入模块均不加载权重。"""
import argparse
from contextlib import redirect_stdout
import json
import math
import os
from pathlib import Path
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter


def check_models(root):
    """只接收已准备好的两个本机模型目录，避免缺头时随机初始化。"""
    if not root.is_absolute() or root.drive.startswith("\\"):
        raise ValueError("local_directory_required")
    for folder, weights in (("bge-m3", ("pytorch_model.bin", "sparse_linear.pt", "colbert_linear.pt")),
                            ("bge-reranker-large", ("model.safetensors",))):
        for name in (*weights, "config.json", "tokenizer.json", "tokenizer_config.json", "sentencepiece.bpe.model"):
            path = root / folder / name
            if not path.is_file() or not path.stat().st_size:
                raise ValueError("incomplete_model:" + folder + "/" + name)


def _validate(dense, sparse):
    def normal(values):
        return (all((type(x) is int or isinstance(x, float)) and math.isfinite(x) for x in values)
                and math.isclose(math.hypot(*values), 1., abs_tol=1e-3))

    if (not isinstance(dense, list) or len(dense) != 1024 or not normal(dense)
            or not isinstance(sparse, dict) or not sparse or not normal(sparse.values())
            or any(type(k) is not int or k < 0 or v < 0 for k, v in sparse.items())):
        raise ValueError("invalid_vector")


def collect(docs, texts, node, encode):
    """导入节点会重建切片，先核对内容和归属，再绑定冻结的原片号。"""
    rows = node.process({"chunks": [dict(row) for row in docs]})["chunks"]
    documents, queries = [], {}
    for original, row in zip(docs, rows, strict=True):
        if any(type(row.get(k)) is not type(v) or row[k] != v
               for k, v in original.items() if k != "chunk_id"):
            raise ValueError("misaligned_document")
        dense, sparse = row.get("dense_vector"), row.get("sparse_vector")
        _validate(dense, sparse)
        documents.append(dict(original, dense_vector=dense, sparse_vector=sparse))
    for text in texts:
        encoded = encode([text])
        dense, = encoded["dense"]
        sparse, = encoded["sparse"]
        _validate(dense, sparse)
        queries[text] = dict(dense=dense, sparse=sparse)
    return dict(documents=documents, queries=queries)


def restore(data, docs, texts):
    """JSON 只传递本次进程产生的向量，读取端重新核对清单和稀疏维号。"""
    def restored(sparse):
        if any(not str(k).isascii() or not str(k).isdecimal() or str(int(k)) != str(k) for k in sparse):
            raise ValueError("invalid_dimension")
        return {int(k): v for k, v in sparse.items()}

    documents, queries = data["documents"], data["queries"]
    if set(queries) != set(texts):
        raise ValueError("query_mismatch")
    for row, original in zip(documents, docs, strict=True):
        if any(type(row.get(k)) is not type(v) or row[k] != v for k, v in original.items()):
            raise ValueError("case_mismatch")
        row["sparse_vector"] = restored(row["sparse_vector"])
        _validate(row["dense_vector"], row["sparse_vector"])
    for query in queries.values():
        query["sparse"] = restored(query["sparse"])
        _validate(query["dense"], query["sparse"])
    return documents, queries


def restore_manifest(data, frozen, texts, error):
    from copy import deepcopy

    try:
        if type(data) is not dict or data.keys() != {"documents", "queries"}:
            raise ValueError
        docs, queries = data["documents"], data["queries"]
        if (type(docs) is not list or len(docs) != len(frozen)
                or type(queries) is not dict or tuple(queries) != texts):
            raise ValueError
        for rows, fields, key in (
            (docs, set(frozen[0]) | {"dense_vector", "sparse_vector"}, "sparse_vector"),
            (queries.values(), {"dense", "sparse"}, "sparse"),
        ):
            for row in rows:
                if (type(row) is not dict or row.keys() != fields or type(row[key]) is not dict
                        or any(type(k) is not str or len(k) > 10 or int(k) >= 2**32 - 1 for k in row[key])):
                    raise ValueError
        return restore(deepcopy(data), frozen, texts)
    except (TypeError, ValueError, OverflowError, KeyError):
        raise ValueError(error) from None


def _unique_fields(pairs, stage):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise RuntimeError(f"{stage}: duplicate_field")
    return fields


def worker(stage, root, temp, data=None):
    env = {k: v for k, v in os.environ.items()
           if k.upper() in {"SYSTEMROOT", "PATH", "WINDIR", "COMSPEC", "SYSTEMDRIVE", "PATHEXT"}}
    env.update(TEMP=str(temp), TMP=str(temp), HOME=str(temp), USERPROFILE=str(temp),
               HF_HOME=str(temp), HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1",
               PYTHON_DOTENV_DISABLED="1", LANGSMITH_TRACING="false", TOKENIZERS_PARALLELISM="false",
               OMP_NUM_THREADS="3", MKL_NUM_THREADS="3", BGE_M3_PATH=str(root / "bge-m3"),
               BGE_RERANKER_LARGE=str(root / "bge-reranker-large"), BGE_DEVICE="cpu",
               BGE_RERANKER_DEVICE="cpu", BGE_FP16="False", BGE_RERANKER_FP16="0")
    try:
        p = subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", str(Path(__file__).resolve()),
                            "--worker", stage, str(root)], cwd=temp, env=env, capture_output=True,
                           input=json.dumps(data, allow_nan=False), encoding="utf-8", timeout=240)
        if p.returncode:
            # 不回显第三方异常和子进程日志。
            allowed = {"PROBE_ERROR " + name for name in ("ValueError", "RuntimeError", "ModuleNotFoundError",
                                                         "ImportError", "OSError", "TimeoutError", "MemoryError")}
            error = next((s for s in p.stderr.splitlines() if s in allowed), "worker_failed")
            raise RuntimeError(f"{stage}: {error}")
        if stage in ("encode-modes", "encode-distractors", "encode-scoped-delivery",
                     "encode-markdown", "encode-markdown-delivery"):
            return json.loads(p.stdout, object_pairs_hook=lambda pairs: _unique_fields(pairs, stage))
        return json.loads(p.stdout)
    except (subprocess.TimeoutExpired, json.JSONDecodeError, UnicodeError) as exc:
        raise RuntimeError(stage + ": " + type(exc).__name__) from None


def _offline(event, args):
    # Windows 的 asyncio 依靠标准库回环 socketpair 唤醒。普通回环连接仍禁止。
    if (event == "socket.connect" and len(args) == 2
            and sys._getframe(1).f_code is getattr(socket.socketpair, "__code__", None)
            and args[1][0] in ("127.0.0.1", "::1")):
        return
    if event == "subprocess.Popen":
        # 保持系统拒绝启动的语义，NumPy 等可选 CPU 探测才能按 OSError 回退。
        raise PermissionError("offline_only")
    if event in {"socket.connect", "socket.getaddrinfo", "socket.sendto", "os.system"}:
        raise RuntimeError("offline_only")
    if event == "open" and isinstance(args[0], (str, bytes)) and Path(os.fsdecode(args[0])).name.lower() == ".env":
        raise RuntimeError("configuration_forbidden")


def check_runtime(handle):
    weight = next(handle.model.parameters())
    if (handle.target_devices != ["cpu"] or weight.device.type != "cpu"
            or str(weight.dtype) != "torch.float32"):
        raise RuntimeError("unexpected_runtime")


def _measure(stage, data):
    from knowledge.processor.query_process.agent.planning import search_text
    from knowledge.test.query.bge_cases import cases, corpus
    texts = list(dict.fromkeys(search_text(g) for q in cases().values() for g in q.goals))
    tables = stage.endswith(("-tables", "-table-delivery"))
    if tables:
        from knowledge.test.query.bge_tables import table_corpus
        docs = table_corpus()
    else:
        docs = corpus()
    delivery = stage in ("encode-delivery", "rank-delivery", "encode-table-delivery", "rank-table-delivery")
    if delivery:
        from knowledge.test.query.bge_bindings import hyde_text, table_hyde_texts
        texts.extend(table_hyde_texts() if tables else [hyde_text()])
    if stage == "encode-scoped-delivery":
        from knowledge.test.query.bge_distractors import expanded
        docs = expanded()
    if stage in ("encode-modes", "encode-scoped-delivery"):
        from knowledge.test.query.bge_live_index import query_texts
        texts = query_texts(modes=True)
    if stage in ("encode-markdown", "encode-markdown-delivery"):
        from knowledge.test.query import bge_markdown
        docs = bge_markdown.corpus()
        texts = tuple(bge_markdown.delivery_goals()) if stage.endswith("-delivery") else bge_markdown.query_texts()
    if stage == "encode-distractors":
        from knowledge.test.query.bge_distractors import expanded, query_texts
        docs, texts = expanded(), query_texts()
    if stage in ("encode", "encode-delivery", "encode-tables", "encode-table-delivery",
                 "encode-modes", "encode-distractors", "encode-scoped-delivery", "encode-markdown",
                 "encode-markdown-delivery"):
        from knowledge.processor.import_process.nodes.bge_embedding import BgeEmbeddingNode
        from knowledge.tools.embedding_utils import generate_hybrid_embeddings, get_bge_m3_model
        model = get_bge_m3_model()
        result = collect(docs, texts, BgeEmbeddingNode(), generate_hybrid_embeddings)
        check_runtime(model.model)
        return result

    from knowledge.test.query.bge_cases import summarize
    from knowledge.test.query.bge_replay import replay
    from knowledge.tools.reranker_utils import get_reranker_model
    documents, queries = restore(data, docs, texts)
    model = get_reranker_model()
    if model is None or model.target_devices != ["cpu"]:
        raise RuntimeError("reranker_device")
    scores = model.compute_score([[texts[0], d["content"]] for d in documents[:5]])
    check_runtime(model)
    if len(scores) != 5 or not all(map(math.isfinite, scores)) or len(set(scores)) < 2:
        raise RuntimeError("invalid_scores")
    report = dict(device="cpu", documents=len(documents), queries=len(queries),
                  warmup_scores=scores, precision="float32", release=False)
    if delivery:
        from knowledge.test.query.bge_delivery import deliver
        return dict(report, delivery=deliver(documents, queries, tables=tables))
    if tables:
        from knowledge.test.query.bge_tables import replay_tables
        return dict(report, **replay_tables(documents, queries, model))
    result = replay(documents, queries)
    return dict(report, summary=summarize(result), results=result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="包含两套已核实本机权重的绝对目录")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--delivery", action="store_true", help="经工作台同步与 SSE 核对原片及终态")
    mode.add_argument("--tables", action="store_true", help="核对独立单行表格语料的切分、排序与判断")
    mode.add_argument("--table-delivery", action="store_true", help="核对手册异议经补查后的同步与 SSE 交付")
    mode.add_argument("--worker", choices=("encode", "rank", "encode-delivery", "rank-delivery",
                                           "encode-tables", "rank-tables",
                                           "encode-table-delivery", "rank-table-delivery", "encode-modes",
                                           "encode-distractors", "encode-scoped-delivery", "encode-markdown",
                                           "encode-markdown-delivery"),
                      help=argparse.SUPPRESS)
    args = parser.parse_args()
    check_models(args.root)
    if args.worker:
        if not sys.flags.isolated or os.getenv("PYTHON_DOTENV_DISABLED") != "1":
            parser.error("worker_requires_isolation")
        sys.addaudithook(_offline)
        sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
        try:
            with redirect_stdout(sys.stderr):
                result = _measure(args.worker, json.load(sys.stdin))
        except Exception as error:
            print("PROBE_ERROR", type(error).__name__, file=sys.stderr)
            return 1
    else:
        with TemporaryDirectory(prefix="bge-local-") as folder:
            start = perf_counter()
            suffix = "-tables" if args.tables else "-delivery" if args.delivery else ""
            if args.table_delivery:
                suffix = "-table-delivery"
            vectors = worker("encode" + suffix, args.root, folder)
            middle = perf_counter()
            result = worker("rank" + suffix, args.root, folder, vectors)
            result.update(encode_seconds=round(middle - start, 3), rank_seconds=round(perf_counter() - middle, 3))
    print(json.dumps(result, ensure_ascii=False, allow_nan=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
