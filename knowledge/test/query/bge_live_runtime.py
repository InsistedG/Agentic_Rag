"""仅用于独立工作台。按本次图运行核对合成手册、实时评分与选片。"""
import math
from numbers import Real
from threading import Lock, local

from knowledge.processor.query_process.agent import graph
from knowledge.processor.query_process.agent.planning import search_text
from knowledge.processor.query_process.retrieval.evidence import build_pool
from knowledge.tools import reranker_utils
from .bge_cases import cases, corpus
from .bge_probe import check_runtime
from .bge_tables import _selection_size


def _scores(model, pairs, *, size=5):
    raw = model.compute_score(pairs)
    if hasattr(raw, "tolist"):
        raw = raw.tolist()
    if (not isinstance(raw, (list, tuple)) or len(raw) != size or len(set(raw)) < min(size, 2)
            or any(isinstance(v, bool) or not isinstance(v, Real) or not math.isfinite(v) for v in raw)):
        raise ValueError("invalid_live_scores")
    return tuple(map(float, raw))


def warmup(model):
    """实算五个输入对后检查运行设备，任何故障均阻止监听。"""
    try:
        if model.target_devices != ["cpu"]:
            raise ValueError("unexpected_device")
        _scores(model, [["A1 接口", d["content"]] for d in corpus()[:5]])
        check_runtime(model)
    except Exception:
        raise RuntimeError("live_warmup_failed") from None


def _check_rows(run, rows, steps, goals, previous, texts, sources, *, scoped=False):
    """首轮所有目标各查一次，唯一的增量是 D3 在第二轮执行 HyDE。"""
    questions = {key: search_text(goals[s.goal]) for key, s in steps.items()}
    if (not questions or len(set(questions.values())) != len(goals) or len(questions) != len(goals)
            or any(key != s.key or s.tool != "embedding" or questions[key] != texts[goals[s.goal].item]
                   for key, s in steps.items())):
        raise ValueError("invalid_live_plan")
    pending = {(key, 1, "embedding") for key in steps}
    active = set(steps)
    if previous is not None:
        active = {key for key, s in steps.items() if goals[s.goal].item == "D3"}
        if len(active) != 1 or (not scoped and previous.keys() != steps.keys()):
            raise ValueError("invalid_increment")
        pending.add((next(iter(active)), 2, "hyde"))
    size = 10 if scoped else 5
    for row in rows:
        event = row.attempt
        pending.remove((event.task, event.round, event.channel))
        item = goals[steps[event.task].goal].item
        if (event.run_ref != run.request.run_ref or event.status != "ok" or event.warnings or event.reason
                or not event.started or event.attempt != f"{event.channel}-{event.round}"
                or row.counts != {"valid": size} or len(row.candidates) != size
                or len({c.chunk_id for c in row.candidates}) != size
                or not {c.chunk_id for c in row.candidates} <= sources[item].keys()):
            raise ValueError("invalid_live_receipt")
        for rank, c in enumerate(row.candidates, 1):
            if (c.item_name != item or c.rank != rank or c.url or c.snapshot or c.version
                    or c.score is None or not math.isfinite(c.score)
                    or (c.title, c.content) != sources[item][c.chunk_id]):
                raise ValueError("invalid_live_source")
    if pending:
        raise ValueError("missing_live_task")
    return questions, active


def _same_pool(actual, expected):
    """逐层保留 JSON 值的类型和命中顺序，防止 True、1 和 1.0 相互冒充。"""
    if type(actual) is not type(expected):
        return False
    if isinstance(expected, dict):
        return (actual.keys() == expected.keys() and all(type(k) is str for k in actual)
                and all(_same_pool(actual[k], v) for k, v in expected.items()))
    if isinstance(expected, list):
        return len(actual) == len(expected) and all(_same_pool(a, b) for a, b in zip(actual, expected))
    return actual == expected


class _Scoring:
    """仅持有一轮的输入与本次模型分数，不跨轮次、请求或线程共享结果。"""

    def __init__(self, model, lock, allowed):
        self.model, self.lock, self.allowed = model, lock, allowed
        self.calls = {}

    def compute_score(self, pairs):
        # 先核对实际交给模型的全部内容，禁止将浏览器的自定义问句送入重排器。
        question = pairs[0][0]
        texts = [pair[1] for pair in pairs]
        expected = self.allowed.pop(question)
        ordered = isinstance(expected, list)
        size = len(expected) if ordered else 5
        if (not 1 <= size <= 10 or len(pairs) != size or pairs != [[question, text] for text in texts]
                or (texts if ordered else set(texts)) != expected or not self.lock.acquire(blocking=False)):
            raise ValueError("unexpected_live_pairs")
        try:
            scores = _scores(self.model, pairs, size=size)
            self.calls[question] = (texts, scores)
            return scores
        finally:
            # bounded_call 超时不等于底层推理已结束，必须由实际工作线程释放。
            self.lock.release()

    def verify(self, result, questions, active, previous, config):
        pool, rankings = result["pool"], result["rankings"]
        if (pool["conflicts"] or rankings.keys() != questions.keys() or self.allowed
                or self.calls.keys() != {questions[key] for key in active}):
            raise ValueError("incomplete_live_ranking")
        for key, table in rankings.items():
            if table["reason"]:
                raise ValueError("degraded_live_ranking")
            if key not in active:
                if table != previous[key]:
                    raise ValueError("changed_prior_ranking")
                continue
            texts, scores = self.calls[questions[key]]
            fused = [row["key"] for row in table["fused"]]
            if texts != [pool["evidence"][k]["content"] for k in fused]:
                raise ValueError("live_input_mismatch")
            order = sorted(zip(fused, scores, strict=True), key=lambda pair: -pair[1])
            if table["selected"] != [k for k, _ in order[:_selection_size(order, config)]]:
                raise ValueError("live_selection_mismatch")


def _expected_scoped(pool, config, steps, goals, questions, previous):
    """用冻结语料格式独立确定每次命中是否适用，空集和未变任务不应触发重排。"""
    from knowledge.processor.query_process.retrieval.evidence import fuse
    from .bge_distractors import _fixture_matches

    if pool.conflicts:
        raise ValueError("unexpected_scoped_conflict")
    hits = tuple(h for h in pool.hits if _fixture_matches(
        pool.evidence[h.key].content, goals[steps[h.task].goal]))
    tables = fuse(pool.model_copy(update={"hits": hits}), config)
    active = {key for key, table in tables.items()
              if previous is None or previous.get(key, {}).get("fused") != table}
    targets = {key: questions[key] for key in tables}
    ordered = {questions[key]: [pool.evidence[r["key"]].content for r in tables[key]] for key in active}
    return tables, targets, active, ordered


def install_ranking(patch, model, *, bound_goals=None, scoped_delivery=False, markdown_delivery=False):
    """只在宿主内绑定。图线程创建的本轮记录由排序器实例带到受限工作线程。"""
    contexts, lock = local(), Lock()
    original = graph.AgentGraph.rank
    texts = {g.item: search_text(g) for q in cases().values() for g in q.goals}
    sources = {item: {} for item in texts}
    if scoped_delivery:
        from .bge_distractors import expanded
        if bound_goals is None:
            raise ValueError("missing_scoped_goals")
    if markdown_delivery:
        from .bge_markdown import corpus as markdown_corpus
        if scoped_delivery or bound_goals is None:
            raise ValueError("invalid_markdown_goals")
        docs = markdown_corpus()
    else:
        docs = expanded() if scoped_delivery else corpus()
    for row in docs:
        sources[row["item_name"]][row["chunk_id"]] = row["title"], row["content"]

    class LiveRanker(graph.RerankNode):
        def __init__(self, config):
            super().__init__(config)
            self.scoring = contexts.batch

        def rank_task(self, question, rows):
            contexts.model = self.scoring
            try:
                return super().rank_task(question, rows)
            finally:
                del contexts.model

    def rank(self, rows, steps, goals, previous=None):
        try:
            targets = texts
            if bound_goals is not None:
                # 必须从本次入口取完整目标，不从待验的 goals 猜测刷新率。
                expected = bound_goals(self.run)
                if goals != {g.key: g for g in expected}:
                    raise ValueError("wrong_mode_goals")
                targets = {g.item: search_text(g) for g in expected}
                if previous is not None and targets.get("D3") != texts["D3"]:
                    raise ValueError("unexpected_mode_increment")
            questions, active = _check_rows(self.run, rows, steps, goals, previous, targets, sources,
                                            scoped=scoped_delivery)
            # 先按全部已核对回执独立建池，避免图执行后再取可能已被改动的输入。
            pool = build_pool(self.run.request, rows)
            expected_pool = pool.model_dump(mode="json")
            if scoped_delivery:
                tables, questions, active, allowed = _expected_scoped(
                    pool, self.run.authority.registry.config, steps, goals, questions, previous)
            else:
                allowed = {questions[k]: {v[1] for v in sources[goals[steps[k].goal].item].values()}
                           for k in active}
            contexts.batch = _Scoring(model, lock, allowed)
            try:
                result = original(self, rows, steps, goals, previous)
                if not _same_pool(result["pool"], expected_pool):
                    raise ValueError("live_pool_mismatch")
                if scoped_delivery and any(result["rankings"][key]["fused"] != table
                                           for key, table in tables.items()):
                    raise ValueError("scoped_fusion_mismatch")
                contexts.batch.verify(result, questions, active, previous, self.run.authority.registry.config)
                return result
            finally:
                del contexts.batch
        except TimeoutError:
            raise
        except Exception:
            raise RuntimeError("live_ranking_failed") from None

    patch.setattr(graph, "RerankNode", LiveRanker)
    patch.setattr(graph.AgentGraph, "rank", rank)
    patch.setattr(reranker_utils, "get_reranker_model", lambda: contexts.model)
