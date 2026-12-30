"""本机独立表格实验，保留旧问法、合成归属及片号。仅在显式测试进程使用。"""
import math
from numbers import Real
from unittest.mock import patch

from knowledge.processor.import_process.nodes.document_split_node import DocumentSplitNode
from knowledge.processor.query_process.agent.planning import search_text
from .bge_cases import cases, corpus, gold, summarize
from .bge_replay import replay, replay_config


# 原语料内的零基位置、表格第一列、第二列。句末标点由表格转换器添加。
_TABLES = {
    "A1": (1, "USB-A", "2"),
    "B2": (1, "USB-C", "2"),
    "D1": (2, "注意", "D1 在 1080p 75Hz 下支持 HDMI 与 VGA 同时输出"),
    "D2": (2, "注意", "D2 在 1080p 75Hz 下不支持 HDMI 与 VGA 同时输出"),
    "D3": (2, "接口", "HDMI 和 VGA"),
    "D5": (2, "注意", "D5 在 1080p 60Hz 下不支持 HDMI 与 VGA 同时输出"),
}
_EXPECTED = {"D1": "unknown", "D2": "unknown", "D3": "unknown", "D5": "conflict", "compare": "unknown"}


def _sources():
    docs = corpus()
    if len(docs) != 45 or len({d["chunk_id"] for d in docs}) != 45:
        raise ValueError("invalid_table_sources")
    for item, (index, key, value) in _TABLES.items():
        doc = [d for d in docs if d["item_name"] == item][index]
        file = doc["title"]
        doc.update(title=f"# {file}", content=f"# {file}\n\n- {key}：{value}。",
                   file_title=file, parent_title=file, part=0)
    return docs


def table_corpus():
    """不提供备份目录。按冻结行逐一核对实际切片，再绑定合成型号和片号。"""
    split = DocumentSplitNode()
    docs = _sources()
    for doc in docs:
        if "file_title" not in doc:
            continue
        _, key, value = _TABLES[doc["item_name"]]
        html = f"{doc['title']}\n\n<table><tr><td>{key}</td><td>{value}</td></tr></table>"
        chunk, = split.process({"md_content": html, "file_title": doc["file_title"]})["chunks"]
        chunk.setdefault("part", 0)
        if (chunk != {k: v for k, v in doc.items() if k not in ("item_name", "chunk_id")}
                or type(chunk["part"]) is not int):
            raise ValueError("invalid_table_chunk")
        doc.update(chunk)
    return docs


def _selection_size(order, config):
    """独立按回放配置和原始模型分数核算截断点，不信任上报的入选数量。"""
    limit = min(len(order), config.rerank_max_top_k)
    for size in range(config.rerank_min_top_k, limit):
        score = order[size - 1][1]
        gap = score - order[size][1]
        if gap >= config.rerank_gap_abs or gap / (abs(score) + 1e-6) >= config.rerank_gap_ratio:
            return size
    return limit


def table_summary(docs, results, batches):
    """原计分器仅校验通用结果结构和 ID 归属。表格版有独立的结论、引用和名次。"""
    sources = _sources()
    for actual, frozen in zip(docs, sources, strict=True):
        if any(type(actual.get(k)) is not type(v) or actual[k] != v for k, v in frozen.items()):
            raise ValueError("table_source_drift")
    summarize(results)
    texts = {row["chunk_id"]: row["content"] for row in sources}
    tables = {row["item_name"]: row for row in sources if "file_title" in row}
    goals = [(case, goal) for case, q in cases().items() for goal in q.goals]
    refs, ranks = gold(), {}
    config = replay_config()
    for (case, goal), (pairs, scores) in zip(goals, batches, strict=True):
        item = goal.item
        target = results[case]["targets"][item]
        fused, selected = target["fused"], target["selected"]
        if (pairs != [[search_text(goal), texts[k]] for k in fused]
                or len(scores) != 5 or any(not isinstance(s, Real) or isinstance(s, bool)
                                           or not math.isfinite(s) for s in scores)):
            raise ValueError("invalid_table_scores")
        order = sorted(zip(fused, map(float, scores), strict=True), key=lambda pair: -pair[1])
        ranked = [key for key, _ in order]
        if selected != ranked[:_selection_size(order, config)]:
            raise ValueError("table_selection_drift")
        expected_refs = refs[item] if item in ("H1", "S1", "S2", "D5") else []
        if results[case]["verdict"] != _EXPECTED[case] or target["citations"] != expected_refs:
            raise ValueError("invalid_table_decision")
        if item in tables:
            doc = tables[item]
            key = doc["chunk_id"]
            ranks[item] = dict(doc, case=case, fused_rank=fused.index(key) + 1,
                               reranked_rank=ranked.index(key) + 1,
                               selected_rank=selected.index(key) + 1 if key in selected else None,
                               cited=key in target["citations"])
    if ranks.keys() != _TABLES.keys():
        raise ValueError("incomplete_table_coverage")
    return dict(cases=len(results), correct=sum(r["verdict"] == _EXPECTED[k] for k, r in results.items()),
                observations=len(goals), ranks=ranks, selected=sum(v["selected_rank"] is not None for v in ranks.values()))


def replay_tables(documents, queries, model):
    """仅记录本次真实重排的输入和打分，不改变截断和判定。"""
    compute = model.compute_score
    batches = []

    def observe(pairs):
        snapshot = [list(pair) for pair in pairs]
        scores = compute(pairs)
        batches.append((snapshot, list(scores)))
        return scores

    with patch.object(model, "compute_score", observe):
        results = replay(documents, queries)
    return dict(tables=table_summary(documents, results, batches), results=results)
