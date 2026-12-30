"""只供独立离线进程串行调用。内存内积均值不模拟 Milvus 的索引和分数归一化。"""
from collections import Counter
import math
from unittest.mock import patch

from knowledge.processor.query_process.agent.grading import grade, verdict
from knowledge.processor.query_process.agent.graph import AgentGraph, _load
from knowledge.processor.query_process.agent.planning import Plan, Step, search_text
from knowledge.processor.query_process.agent.tools import ToolRun
from knowledge.processor.query_process.config import QueryConfig
from knowledge.processor.query_process.retrieval.contracts import EvidencePool
from knowledge.processor.query_process.retrieval.registry import Registry
from knowledge.tools import embedding_utils, milvus_utils
from .bge_cases import cases


_FIELDS = ["chunk_id", "content", "item_name", "title"]
_COLLECTION = "bge_replay"


class _Memory:
    """实例只持有一项任务的查询与该型号的文档。"""

    def __init__(self, goal, documents, queries, *, text=None):
        self.item = goal.item
        self.text = search_text(goal) if text is None else text
        self.vector = queries[self.text]
        self.expected = []
        self.rows = [d for d in documents if d["item_name"] == self.item]

    def embed(self, texts):
        if texts != [self.text]:
            raise ValueError("wrong_search_text")
        return {"dense": [self.vector["dense"].copy()], "sparse": [self.vector["sparse"].copy()]}

    def check_request(self, *, collection_name, reqs, ranker, limit, output_fields, timeout=None):
        if (collection_name != _COLLECTION or output_fields != _FIELDS or limit != 10
                or len(reqs) != 2 or ranker.dict() != {
                    "strategy": "weighted", "params": {"weights": [.5, .5], "norm_score": True}}):
            raise ValueError("wrong_hybrid_request")
        for req, kind in zip(reqs, ("dense", "sparse"), strict=True):
            if (req.anns_field != kind + "_vector" or req.expr != f'item_name in ["{self.item}"]'
                    or req.limit != limit or req.param != {"metric_type": "IP"}
                    or req.data != [self.vector[kind]]):
                raise ValueError("wrong_ann_request")

    def hybrid_search(self, *, collection_name, reqs, ranker, limit, output_fields, timeout=None):
        self.check_request(collection_name=collection_name, reqs=reqs, ranker=ranker, limit=limit,
                           output_fields=output_fields, timeout=timeout)
        dense, sparse = reqs[0].data[0], reqs[1].data[0]
        hits = []
        for row in self.rows:
            a = sum(x * y for x, y in zip(dense, row["dense_vector"], strict=True))
            b = sum(x * row["sparse_vector"].get(i, 0.) for i, x in sparse.items())
            doc = {key: row[key] for key in _FIELDS}
            doc["chunk_id"] = int(doc["chunk_id"])
            score = (a + b) / 2
            if not math.isfinite(score):
                raise ValueError("invalid_distance")
            hits.append({"entity": doc, "distance": score})
        ranked = sorted(hits, key=lambda hit: -hit["distance"])[:limit]
        self.expected = [(str(h["entity"]["chunk_id"]), h["entity"]["content"], h["entity"]["title"],
                          h["distance"]) for h in ranked]
        return [ranked]


def replay_config():
    return QueryConfig(chunks_collection=_COLLECTION, use_search_limits=False,
                       rrf_embedding_weight=1., rrf_k=60, rrf_max_results=10,
                       rerank_min_top_k=3, rerank_max_top_k=10, rerank_gap_ratio=.25, rerank_gap_abs=.5)


class _LiteTarget(_Memory):
    """对照实验仍用真实工具构造请求。只把取向量和数据库客户端绑定到本次隔离资源。"""

    def __init__(self, goal, documents, queries, client):
        super().__init__(goal, documents, queries)
        self.client = client
        if len(self.rows) not in (5, 15):
            raise ValueError("invalid_target_size")

    def hybrid_search(self, **options):
        from .bge_milvus_index import _check_hits
        from .bge_probe import _validate

        self.check_request(**options)
        dense, sparse = options["reqs"]
        _validate(dense.data[0], sparse.data[0])
        timeout = options.get("timeout")
        if type(timeout) not in (int, float) or not 0 < timeout < math.inf:
            raise ValueError("invalid_lite_timeout")
        options["timeout"] = min(10, timeout)
        groups = self.client.hybrid_search(**options)
        _check_hits(groups, self, expected_count=min(10, len(self.rows)))
        self.expected = [(str(h["chunk_id"]), h["entity"]["content"], h["entity"]["title"], h["distance"])
                         for h in groups[0]]
        return groups


def _ranked(intent, documents, queries, *, lite=None, filter_display_modes=False):
    if type(filter_display_modes) is not bool or filter_display_modes and lite is None:
        raise ValueError("invalid_display_filter")
    size = 10 if lite is not None and len(documents) == 135 else 5
    run = ToolRun(Registry(replay_config()), isolated=True, snapshot="bge-probe")
    goals = {g.key: g for g in intent.goals}
    plan = Plan(version=1, steps=tuple(Step(key=k, goal=k) for k in goals))
    rows = []
    for step in plan.steps:
        goal = goals[step.goal]
        memory = (_Memory(goal, documents, queries) if lite is None
                  else _LiteTarget(goal, documents, queries, lite))
        with patch.object(embedding_utils, "generate_hybrid_embeddings", memory.embed), \
                patch.object(milvus_utils, "get_milvus_client", return_value=memory):
            row = run.perform(step, goal)
        if (row.attempt.status != "ok" or row.attempt.warnings or len(row.candidates) != size
                or any(c.item_name != goal.item for c in row.candidates)
                or [(c.chunk_id, c.content, c.title, c.score) for c in row.candidates] != memory.expected):
            raise ValueError("incomplete_retrieval")
        rows.append(row)
    steps = {s.key: s for s in plan.steps}
    if filter_display_modes:
        from .bge_distractors import scoped_rank
        state = scoped_rank(AgentGraph(run, width=1, filter_display_modes=True), rows, steps, goals)
    else:
        state = AgentGraph(run, width=1).rank(rows, steps, goals)
    pool = _load(EvidencePool, state["pool"])
    if pool.conflicts or (not filter_display_modes and (
            state["rankings"].keys() != goals.keys()
            or any(t["reason"] or len(t["fused"]) != size or not t["selected"]
                   for t in state["rankings"].values()))):
        raise ValueError("incomplete_rerank")
    if lite is not None and not filter_display_modes:
        # 仅首轮单渠道，RRF 应保留实际命中顺序，才能据此定位首次漏证。
        for step, row in zip(plan.steps, rows, strict=True):
            fused = state["rankings"][step.key]["fused"]
            if [pool.evidence[h["key"]].chunk_id for h in fused] != [c.chunk_id for c in row.candidates]:
                raise ValueError("lite_ranking_mismatch")
    return plan, pool, state["rankings"], run.request, rows


def _one(intent, documents, queries, *, lite=None, filter_display_modes=False):
    plan, pool, rankings, request, rows = _ranked(
        intent, documents, queries, lite=lite, filter_display_modes=filter_display_modes)
    grades = grade(intent, plan, pool, rankings, request, attempts=[r.attempt for r in rows])
    targets = {}
    for result, row in zip(grades, rows, strict=True):
        table = rankings.get(result.goal.key, {"fused": [], "selected": []})
        targets[result.goal.item] = {
            "fused": [pool.evidence[h["key"]].chunk_id for h in table["fused"]],
            "selected": [pool.evidence[k].chunk_id for k in table["selected"]],
            "citations": [c.chunk_id for c in result.citations],
        }
        if filter_display_modes:
            targets[result.goal.item]["retrieved"] = [c.chunk_id for c in row.candidates]
    return {"verdict": verdict(grades), "targets": targets}


def replay(documents, queries):
    """复用预先核对过的同批次向量，每一道题独立建立预算和证据池。"""
    questions = cases()
    goals = [g for intent in questions.values() for g in intent.goals]
    if (set(queries) != {search_text(g) for g in goals}
            or Counter(d["item_name"] for d in documents) != {g.item: 5 for g in goals}
            or len({d["chunk_id"] for d in documents}) != len(documents)):
        raise ValueError("invalid_replay_inputs")
    return {name: _one(intent, documents, queries) for name, intent in questions.items()}
