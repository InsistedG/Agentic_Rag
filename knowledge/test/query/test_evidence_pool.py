"""单运行内的证据唯一性、独立命中、局部排序和全局候选选择。"""
import json
from pathlib import Path

import pytest

from knowledge.processor.query_process.retrieval.contracts import (
    Attempt, Candidate, EvidencePool, RetrievalRequest, ToolResult, decimal_id,
)
from knowledge.processor.query_process.retrieval.evidence import build_pool


def scope(**kw):
    return RetrievalRequest(**dict({"run_ref": "run", "deadline": 10.}, **kw))


def local(cid, content="原片", rank=1, **kwargs):
    return Candidate(rank=rank, chunk_id=decimal_id(cid), content=content, **kwargs)


def web(content, rank=1, url="", title=""):
    return Candidate(rank=rank, content=content, url=url, title=title)


def result(channel, *docs, task="root", turn=1, attempt="one", run="run", extras=None):
    event = Attempt(run_ref=run, channel=channel, task=task, round=turn, attempt=attempt,
                    status="ok" if docs else "empty", started=True, elapsed_ms=1.)
    return ToolResult(attempt=event, candidates=docs, extras=extras or {})


def test_identity_snapshots():
    """SC-058 / TEST-058 同一快照的命中合并，未知域与其他运行不串用。"""
    rows = [result(channel, local(cid, snapshot="A", score=.5))
            for channel, cid in zip(("embedding", "hyde", "kg"), (41, "0041", "41"))]
    rows += [result("kg", local(41, snapshot="B"), turn=2),
             result("kg", local(41), turn=3), result("hyde", local("41"), turn=3)]
    pool = build_pool(scope(), rows + rows[:1])
    assert len(pool.evidence) == 3 and len(pool.hits) == 6
    assert pool.missing_snapshot == 2
    assert {d.snapshot for d in pool.evidence.values()} == {"A", "B", ""}
    assert all(d.chunk_id == "41" and d.source == "local" for d in pool.evidence.values())
    assert all(h.query_ref and h.attempt == "one" and h.task == "root" for h in pool.hits)
    assert pool == build_pool(scope(), rows[::-1])
    assert EvidencePool.model_validate_json(pool.model_dump_json()) == pool
    other = build_pool(scope(run_ref="other"), [result("kg", local(41), run="other")])
    assert not pool.evidence.keys() & other.evidence.keys()
    with pytest.raises(ValueError, match="event_scope"):
        build_pool(scope(run_ref="other"), rows)
    known = build_pool(scope(snapshot="X"), [result("kg", local(41))])
    assert known.missing_snapshot == 0 and next(iter(known.evidence.values())).snapshot == "X"


def test_identity_precision():
    """SC-041、SC-058 / TEST-041、TEST-058 原始 ID 在 JSON 中均为十进制字符串。"""
    data = json.loads(Path("knowledge/evaluation/data/testset_mixed.json").read_bytes())
    ids = [x for row in data for x in row["expected_chunk_ids"]]
    assert (len(ids), len(set(ids))) == (35, 32)
    expected = [*ids, -(2 ** 63), 2 ** 63 - 1, 0]
    docs = [local(cid, rank=i) for i, cid in enumerate(expected, 1)]
    pool = build_pool(scope(), [result("embedding", *docs)])
    obj = json.loads(pool.model_dump_json())
    assert {d["chunk_id"] for d in obj["evidence"].values()} == {str(cid) for cid in expected}
    assert len(obj["hits"]) == 38 and len(obj["evidence"]) == 35
    for bad in (True, 0., 2 ** 63, -(2 ** 63) - 1, "1.0", "1e3", "+1", "-", "１２", " 1", "", None):
        with pytest.raises(ValueError):
            local(bad)


def test_identity_web():
    """SC-059 / TEST-059 同地址保留异文指纹，无地址按标题和正文定位。"""
    url = "https://example.invalid/p?k=1"
    pages = result("web", web("摘要", 2, " " + url, "甲"), web("不同", 3, url),
                   web("摘要", 4, title="乙"), web("摘要", 5, title="丙"),
                   web("摘要", 6, title="乙"), web("摘要", 7, url + "&x"))
    pool = build_pool(scope(), [pages, result("embedding", local(41, "摘要"))])
    assert len(pool.evidence) == 5 and len(pool.hits) == 7 and not pool.conflicts
    assert len(pool.variants) == 1
    key = next(iter(pool.variants))
    assert len(pool.variants[key]) == 2
    assert (pool.evidence[key].url, pool.evidence[key].content) == (url, "摘要")
    assert sum(d.source == "web" and not d.url for d in pool.evidence.values()) == 2
    assert [h.rank for h in pool.hits if h.key == key] == [2, 3]
    with pytest.raises(ValueError):
        result("web", web("  "))


def test_identity_conflict():
    """SC-060 / TEST-060 同号异文隔离，版本分开，调试字段永不参与投票。"""
    broken = [result("embedding", local(1, "支持")),
              result("hyde", local("01", "不支持"), extras={"hyde_doc": "假设"})]
    good = result("kg", local(2, "一", version="v1"), local(2, "二", rank=2, version="v2"),
                  extras={"kg_triples": ["无出处的关系"]})
    pool = build_pool(scope(), broken + [good])
    assert len(pool.conflicts) == 1 and len(next(iter(pool.conflicts.values()))) == 2
    assert len(pool.hits) == 4 and len(pool.evidence) == 2
    assert {e.version for e in pool.evidence.values()} == {"v1", "v2"}
    assert not any(x in pool.model_dump_json() for x in ("支持", "假设", "无出处的关系"))
    assert pool == build_pool(scope(), [good] + broken[::-1])
    conflict = build_pool(scope(), broken)
    assert not conflict.evidence and conflict.conflicts
    with pytest.raises(ValueError, match="event_conflict"):
        build_pool(scope(), [broken[0], result("embedding", local(1, "替换"))])
    with pytest.raises(ValueError):
        result("kg", local(1), extras={"history": [], "memory_profile": {}})


def test_ranking_repeated():
    """SC-061 / TEST-061 每一路只按最佳原位投一票，重复轮次不叠加。"""
    from knowledge.processor.query_process.config import QueryConfig
    from knowledge.processor.query_process.retrieval.evidence import fuse, materialize
    cfg = QueryConfig(rrf_kg_weight=.5, rrf_web_weight=.25)
    rows = [
        result("embedding", local(1, rank=4), local(1, rank=7)),
        result("embedding", local(1), turn=2), result("kg", local(1, rank=2)),
        result("web", web("W", 3, "X"), web("W", 4, "X")),
    ]
    pool = build_pool(scope(), rows)
    ranking = fuse(pool, cfg)["root"]
    assert len(ranking) == 2 and len(pool.hits) == 6
    assert abs(ranking[0]["rrf_score"] - (1/61 + .5/62)) <= 1e-12
    assert abs(ranking[1]["rrf_score"] - .25/63) <= 1e-12
    assert ranking[0]["contributions"]["kg"] == {"rank": 2, "weight": .5, "score": .5/62}
    assert ranking[0]["contributions"]["embedding"] == {"rank": 1, "weight": 1., "score": 1/61}
    assert ranking == fuse(build_pool(scope(), rows[::-1]), cfg)["root"]
    docs = materialize(pool, ranking)
    assert [d["source"] for d in docs] == ["local", "web"]
    assert docs[0]["chunk_id"] == "1" and docs[1]["url"] == "X"


def test_ranking_tasks():
    """SC-062 / TEST-062 跨任务共享正文，分数与同分顺序相互独立。"""
    from knowledge.processor.query_process.config import QueryConfig
    from knowledge.processor.query_process.retrieval.evidence import fuse, materialize
    cfg = QueryConfig(rrf_kg_weight=1.)
    rows = [
        result("hyde", local(3), task="A"), result("embedding", local(1), task="A"),
        result("embedding", local(2), task="A", turn=2), result("kg", local(4), task="A"),
        result("embedding", local(1, rank=3), local(4), task="B"),
    ]
    pool = build_pool(scope(), rows)
    tables = fuse(pool, cfg)
    assert len(pool.evidence) == 4
    assert [x["chunk_id"] for x in materialize(pool, tables["A"])] == ["1", "2", "3", "4"]
    assert [x["chunk_id"] for x in materialize(pool, tables["B"])] == ["4", "1"]
    assert abs(tables["B"][1]["rrf_score"] - 1/63) <= 1e-12
    assert tables["A"][0]["key"] == tables["B"][1]["key"]
    assert tables == fuse(build_pool(scope(), rows[::-1]), cfg)


@pytest.mark.parametrize("scores,order,reason", [
    ([.1, .9], ["2", "1"], ""), ([.7, .7], ["1", "2"], ""),
    ([], ["1", "2"], "rerank_failed"), ([.9], ["1", "2"], "rerank_failed"),
    (None, ["1", "2"], "rerank_failed"), ("error", ["1", "2"], "rerank_failed"),
    ([.9, float("inf")], ["1", "2"], "rerank_failed"),
    ([float("nan"), .5], ["1", "2"], "rerank_failed"),
])
def test_ranking_rerank(isolated, monkeypatch, scores, order, reason):
    """SC-063 / TEST-063 真重排消费者与受控模型，截断的 Web 无入口。"""
    from knowledge.processor.query_process.config import QueryConfig
    from knowledge.processor.query_process.retrieval.evidence import fuse, materialize
    from knowledge.processor.query_process.nodes.rerank import RerankNode
    from knowledge.tools import reranker_utils
    from types import SimpleNamespace
    seen = []

    def score(pairs):
        seen.append(pairs)
        if scores == "error":
            raise RuntimeError("synthetic")
        return scores

    monkeypatch.setattr(reranker_utils, "get_reranker_model",
                        lambda: SimpleNamespace(compute_score=score) if scores is not None else None)
    cfg = QueryConfig(rrf_max_results=2, rerank_max_top_k=2, rerank_min_top_k=2)
    pool = build_pool(scope(), [
        result("embedding", local(1, "甲"), local(2, "乙", rank=2)),
        result("web", web("不应进入重排", 3)),
    ])
    ordered = fuse(pool, cfg)["root"]
    assert len(ordered) == 2
    docs, code = RerankNode(cfg).rank_task("子问 A", materialize(pool, ordered))
    assert [doc["chunk_id"] for doc in docs] == order
    assert code == reason
    assert all(doc["contributions"] and doc["source"] == "local" for doc in docs)
    assert seen == ([] if scores is None else [[["子问 A", "甲"], ["子问 A", "乙"]]])
    if reason:
        assert all(doc["score"] is None for doc in docs)


def test_ranking_boundary(isolated, monkeypatch):
    """SC-063 / TEST-063 空、单项、断崖等号与最大保留数。"""
    from knowledge.processor.query_process.config import QueryConfig
    from knowledge.processor.query_process.nodes.rerank import RerankNode
    from knowledge.tools import reranker_utils
    from types import SimpleNamespace
    calls = []

    def score(pairs):
        calls.append(pairs)
        return [1., .5, .4][:len(pairs)]

    monkeypatch.setattr(reranker_utils, "get_reranker_model", lambda: SimpleNamespace(compute_score=score))
    rows = [{"content": str(i), "chunk_id": str(i)} for i in range(3)]
    cfg = QueryConfig(rerank_min_top_k=1, rerank_max_top_k=2, rerank_gap_abs=.5, rerank_gap_ratio=1.)
    node = RerankNode(cfg)
    assert node.rank_task("Q", []) == ([], "") and not calls
    assert len(node.rank_task("Q", rows[:1])[0]) == 1
    assert len(node.rank_task("Q", rows)[0]) == 1
    cfg.rerank_gap_abs = .51
    assert len(node.rank_task("Q", rows)[0]) == 2
    assert len(calls) == 3


def screens(limit, *, dock=True, reverse=False, include_combo=False):
    """SC-064 / TEST-064 先固定保留集与外部条件，限制不由程序推测。"""
    from knowledge.processor.query_process.retrieval.evidence import select
    ordered = {"A": ["A1", "A2", "A3"], "B": ["B1"], "D": ["D0", "D1"] if dock else ["D0"]}
    if reverse:
        ordered = dict(reversed(ordered.items()))
    labels = {"A1": ["A"], "A2": ["A"], "A3": ["A"], "B1": ["B"], "D1": ["并用限制"]}
    if include_combo:
        labels["D1"] += ["A"]
        ordered["B"].insert(0, "D1")
    return select(ordered, limit, labels=labels, required=("A", "B", "并用限制"), decisive=("D1",))


@pytest.mark.parametrize("limit,selected", [
    (0, []), (1, ["D1"]), (2, ["D1", "A1"]), (3, ["D1", "A1", "B1"]),
])
def test_coverage_screens(limit, selected):
    """SC-064、SC-065 / TEST-064、TEST-065 在全部名额边界核对固定顺序与缺口。"""
    output = screens(limit)
    assert output["selected"] == selected and len(output["selected"]) <= limit
    assert screens(limit, reverse=True) == output
    required = ["并用限制", "A", "B"]
    assert output["gaps"] == {target: "budget" for target in required[limit:]}


def test_coverage_missing():
    """SC-065 / TEST-065 未进入保留集的标签不提供来源，缺候选与预算分开。"""
    from knowledge.processor.query_process.retrieval.evidence import select
    missing = screens(3, dock=False)
    assert missing["gaps"] == {"并用限制": "missing"}
    assert "D1" not in missing["selected"]
    assert screens(2, include_combo=True)["selected"] == ["D1", "B1"]
    assert screens(2, include_combo=True)["gaps"] == {}
    for limit in (None, -1, True, 1.5):
        with pytest.raises(ValueError):
            select({}, limit)
    assert select({}, 3, required=["A"])["gaps"] == {"A": "missing"}


def test_coverage_conflict():
    """SC-065 / TEST-065 冲突无法由单侧分数消解。"""
    from knowledge.processor.query_process.retrieval.evidence import select
    for limit in (1, 2, 3):
        output = select({"D": ["D1", "D2"], "A": ["A1"]}, limit,
                        labels={"D1": ["X"], "D2": ["X"], "A1": ["A"]},
                        required=["X", "A"], decisive=["D1"], conflicts={"X": ("D1", "D2")})
        assert output["selected"] == ["D1", "D2", "A1"][:limit]
        assert output["gaps"]["X"] == "conflict"
        assert output["unselected_conflicts"] == ({"X": ["D2"]} if limit == 1 else {})


def test_coverage_isolation():
    """SC-066 / TEST-066 两轮并发使用同一 ID，单任务不改序、不扩召。"""
    from concurrent.futures import ThreadPoolExecutor
    from knowledge.processor.query_process.retrieval.evidence import select

    def ask(name):
        pool = build_pool(scope(run_ref=name), [result(
            "kg", local(2, name), local(1, name, rank=2), run=name)])
        keys = list(pool.evidence)
        chosen = select({"root": keys}, 10)["selected"]
        assert chosen == keys
        return [(pool.evidence[key].chunk_id, pool.evidence[key].content) for key in chosen]

    with ThreadPoolExecutor(2) as threads:
        for _ in range(2):
            assert list(threads.map(ask, ("A", "B"))) == [
                [("2", "A"), ("1", "A")], [("2", "B"), ("1", "B")]]
    assert select({"A": ["a", "b"], "B": ["a", "c"]}, 5)["selected"] == ["a", "c", "b"]


def test_identity_all_orders():
    """SC-041、SC-043、SC-044 / TEST-041、TEST-043、TEST-044 24 种完成顺序与重放不改来源及贡献。"""
    from itertools import permutations
    from knowledge.processor.query_process.config import QueryConfig
    from knowledge.processor.query_process.retrieval.evidence import fuse
    inputs = [result("embedding", local(41), local(42, rank=2)),
              result("hyde", local("0041", rank=2)),
              result("kg", local(42), local(43, rank=3)),
              result("web", web("甲", 2, "https://example.invalid/a"))]
    config = QueryConfig()
    expected = build_pool(scope(), inputs)
    assert len(expected.evidence) == 4 and len(expected.hits) == 6
    rankings = fuse(expected, config)
    for order in permutations(inputs):
        pool = build_pool(scope(), [*order, order[0], order[-1]])
        assert pool.model_dump_json() == expected.model_dump_json()
        assert json.loads(json.dumps(fuse(pool, config), allow_nan=False)) == rankings


@pytest.mark.parametrize("first,second", [("D1", "D2"), ("D2", "D1"), ("D1", "D1"), ("", "D1")])
def test_identity_owner(first, second):
    """TEST-060 / SC-060 相同 ID 和片段出现相斥归属时不借用先到的型号。"""
    from knowledge.processor.query_process.retrieval.evidence import fuse
    from knowledge.processor.query_process.config import QueryConfig
    docs = [result("embedding", local(91, "正文", item_name=first), task="a"),
            result("kg", local(91, "正文", item_name=second), task="b")]
    pool = build_pool(scope(snapshot="A"), docs)
    assert pool == build_pool(scope(snapshot="A"), docs[::-1])
    assert len(pool.hits) == 2
    if first and first != second:
        assert len(pool.conflicts) == 1 and not pool.evidence
        assert not fuse(pool, QueryConfig())
    else:
        assert not pool.conflicts and next(iter(pool.evidence.values())).item_name == "D1"
