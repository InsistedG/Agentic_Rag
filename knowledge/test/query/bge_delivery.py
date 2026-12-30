"""在显式的离线实验进程内逐题运行工作台，禁止与业务服务共享补丁。"""
from collections import Counter
from copy import deepcopy
import math
from numbers import Real
import os
import secrets
from unittest.mock import patch

from fastapi.testclient import TestClient

from knowledge.api.app import create_agent_app
from knowledge.processor.query_process.agent import controller
from knowledge.processor.query_process.agent.catalog import B1Catalog
from knowledge.processor.query_process.agent.controller import Controller
from knowledge.processor.query_process.agent.origins import _verified_hits
from knowledge.processor.query_process.agent.planning import search_text
from knowledge.processor.query_process.nodes.rerank import RerankNode
from knowledge.processor.query_process.retrieval.registry import Registry
from knowledge.services.agent_query_service import AgentQueryService
from knowledge.tools import embedding_utils, llm_utils, milvus_utils, reranker_utils
from .agent_samples import SamplePlanner
from .bge_bindings import Bindings
from .bge_cases import cases, gold
from .bge_replay import replay_config
from .bge_terminal import submit


def _receipts(intent, result, expected):
    """检查全部取证，尤其是没有进入最终引文的五条 D3 补查结果。"""
    state = result.state
    goals = {g.key: g.item for g in intent.goals}
    tasks = {s["key"]: goals[s["goal"]] for s in state["plan"]["steps"]}
    if (set(tasks.values()) != set(intent.items) or len(tasks) != len(intent.items)
            or state["rankings"].keys() != tasks.keys() or state["pool"]["conflicts"]
            or len(result.attempts) != len(expected) or len(state["increments"]) != result.rounds
            or any(a.status != "ok" or a.warnings or not a.started for a in result.attempts)):
        raise ValueError("incomplete_tool_execution")
    pending = expected.copy()
    for turn, part in enumerate([state, *state["increments"]], 1):
        for key, row in part["rows"].items():
            item = tasks[key]
            event = row["attempt"]
            channel = "embedding" if turn == 1 else "hyde"
            hits = [(d["chunk_id"], d["content"], d["title"], d["score"]) for d in row["candidates"]]
            if (event["channel"] != channel or event["round"] != turn or event["task"] != key
                    or any(d["item_name"] != item for d in row["candidates"])
                    or hits != pending.pop((item, channel), None)):
                raise ValueError("wrong_tool_result")
    if pending:
        raise ValueError("missing_tool_result")
    return tasks


def _table_rank(history, item, key, rows, ranked, kept):
    """逐轮记录表格位置。原方向片丢失时不能证明异议确实起作用。"""
    fused = [r["chunk_id"] for r in rows]
    order = [r["chunk_id"] for r, _ in ranked]
    selected = [r["chunk_id"] for r in kept]
    if item in ("D1", "D2") and not set(gold()[item]) <= set(selected):
        raise ValueError("direction_missing")
    turns = history.setdefault(item, [])
    turns.append(dict(round=len(turns) + 1, chunk_id=key, fused=fused.index(key) + 1,
                      reranked=order.index(key) + 1, kept=len(kept),
                      selected=selected.index(key) + 1 if key in selected else None))


def _verify_rankings(rankings, tasks, latest):
    if rankings.keys() != tasks.keys() or latest.keys() != set(tasks.values()):
        raise ValueError("incomplete_rankings")
    for key, item in tasks.items():
        ranking = rankings[key]
        if ranking["reason"] or latest[item] != ([h["key"] for h in ranking["fused"]], ranking["selected"]):
            raise ValueError("ranking_drift")


def _selections(intent, state, tasks, ranks, expected, scores, table_ids, snapshots):
    """检查每一次重排，避免 D3 补查重算后覆盖首轮失败。"""
    from .bge_tables import _selection_size

    config = replay_config()
    history = {}
    goals = {search_text(g): g.item for g in intent.goals}
    if Counter(goals.get(q) for q, *_ in ranks) != Counter(item for item, channel in expected):
        raise ValueError("missing_rerank")
    latest = {}
    pool = state["pool"]["evidence"]
    for number, ((question, rows, kept, reason), (pairs, raw)) in enumerate(zip(ranks, scores, strict=True), 1):
        item = goals[question]
        source = {key: (text, title) for key, text, title, _ in expected[item, "embedding"]}
        if (pairs != [[question, r["content"]] for r in rows] or len(raw) != 5
                or any(isinstance(s, bool) or not isinstance(s, Real) or not math.isfinite(s) for s in raw)):
            raise ValueError("wrong_score_inputs")
        ranked = sorted(zip(rows, map(float, raw), strict=True), key=lambda pair: -pair[1])
        if (reason or len(rows) != 5 or len(kept) != _selection_size(ranked, config)
                or any(type(r.get("score")) is not float for r in kept)
                or {r["chunk_id"] for r in rows} != source.keys()
                or len({r["_key"] for r in kept}) != len(kept)
                or [(r["_key"], r.get("score")) for r in kept]
                != [(r["_key"], s) for r, s in ranked[:len(kept)]]):
            raise ValueError("invalid_rerank")
        for row in [*rows, *kept]:
            if (row["item_name"] != item or (row["content"], row["title"]) != source.get(row["chunk_id"])
                    or pool[row["_key"]]["chunk_id"] != row["chunk_id"]):
                raise ValueError("rerank_document_drift")
        if item in table_ids:
            _table_rank(history, item, table_ids[item], rows, ranked, kept)
        latest[item] = [r["_key"] for r in rows], [r["_key"] for r in kept]
        if number in snapshots:
            _verify_rankings(snapshots[number], tasks, latest)
    _verify_rankings(state["rankings"], tasks, latest)
    selected = {item: [pool[k]["chunk_id"] for k in latest[item][1]] for item in tasks.values()}
    return selected, history


def _one(client, case, intent, stream, documents, queries, *, tables=False):
    bindings = Bindings(intent, documents, queries, tables=tables)
    results, ranks, scores = [], [], []
    grades = []
    grade = controller.grade
    invoke, rerank = Controller.invoke, RerankNode.rank_task
    model = reranker_utils.get_reranker_model()
    if model is None:
        raise ValueError("missing_reranker")
    compute = model.compute_score

    def observe_scores(pairs):
        # 保存模型实际接收的每一对输入和返回分数，独立于节点的排序与截断。
        inputs = [list(pair) for pair in pairs]
        raw = compute(pairs)
        scores.append((inputs, list(raw)))
        return raw

    def observe(self, request):
        result = invoke(self, request)
        results.append((self.graph.run.request, result))
        return result

    def observe_grade(intent, plan, pool, rankings, *args, **kwargs):
        # 补查会替换同一任务的排序。这里保存每次证据核验真正收到的快照。
        grades.append((len(ranks), deepcopy(rankings)))
        return grade(intent, plan, pool, rankings, *args, **kwargs)

    def record(self, question, rows):
        kept, reason = rerank(self, question, rows)
        ranks.append((question, rows, kept, reason))
        return kept, reason

    with patch.object(embedding_utils, "generate_hybrid_embeddings", bindings.embed), \
            patch.object(milvus_utils, "get_milvus_client", return_value=bindings), \
            patch.object(llm_utils, "get_llm_client", return_value=bindings), \
            patch.object(model, "compute_score", observe_scores), \
            patch.object(Controller, "invoke", observe), patch.object(RerankNode, "rank_task", record), \
            patch.object(controller, "grade", observe_grade):
        terminal = submit(client, case, stream, tables=tables)
    expected = bindings.check()
    (request, result), = results
    retry = case != "D5" if tables else case == "D3"
    if (result.rounds != int(retry)
            or result.stop != ("no_progress" if retry else terminal["outcome"])):
        raise ValueError("wrong_stop")
    tasks = _receipts(intent, result, expected)
    table_ids = {}
    if tables:
        # 零引文不会触发公开来源投影。仍须逐项核对计划、回执和重建的证据池。
        _verified_hits(request, intent, result)
        table_ids = {d["item_name"]: d["chunk_id"] for d in documents if "file_title" in d}
    checkpoints = [len(tasks), len(expected)] if retry else [len(tasks)]
    if [count for count, _ in grades] != checkpoints:
        raise ValueError("unexpected_grading")
    selected, history = _selections(intent, result.state, tasks, ranks, expected, scores, table_ids, dict(grades))
    if any(ref["chunk_id"] not in selected[ref["item"]] for ref in terminal["citation_origins"]):
        raise ValueError("unselected_citation")
    report = dict(outcome=terminal["outcome"], origins=terminal["citation_origins"], answer=terminal["answer"],
                  selected=selected, stop=result.stop, rounds=result.rounds,
                  attempts=len(result.attempts), reranks=len(ranks))
    if tables:
        report["table_ranks"] = history
    return report


def deliver(documents, queries, *, tables=False):
    questions = cases()
    catalog = B1Catalog(interfaces=questions["compare"].items,
                        layouts=tuple(q.items for q in questions.values() if q.conditions))
    service = AgentQueryService(catalog=catalog, registry=Registry(replay_config()),
                                snapshot="bge-probe", planner=SamplePlanner())
    origin = "https://testserver"
    with patch.dict(os.environ, QUERY_ORIGIN=origin, QUERY_SIGNING_KEY=secrets.token_urlsafe(48)):
        app = create_agent_app(service=service, public_catalog=catalog, simulated=True, show_origins=True)
        with TestClient(app, base_url=origin, headers={"Origin": origin}) as client:
            output = {mode: {case: _one(client, case, intent, mode == "sse", documents, queries,
                                        tables=tables)
                             for case, intent in questions.items()} for mode in ("sync", "sse")}
    if output["sync"] != output["sse"]:
        raise ValueError("transport_drift")
    return output
