"""一次检索内的证据身份、来源与任务局部排名。"""
import json
import re
from collections import defaultdict
from hashlib import sha256

from .contracts import CHANNELS, Evidence, EvidencePool, Hit, RetrievalRequest, ToolResult


# 连续感叹号整体分隔标题，后接问号时保留原句，避免把“已作废！？”当成声明。
_TITLE_PARTS = re.compile(r"[\[\]()（）【】,，:：;；。·|/—-]+|(?<![!！])[!！]+(?![!！]|\s*[?？])")
_TITLE_STATE = re.compile(r"(?:^|手册|章节|说明|文档|本章|本节)"
                          r"(?:(?:已经?)?(?:失效|无效|作废|撤销|撤回)|错误示例)$")


def excluded_title(title: str) -> bool:
    """只认独立状态或明确的章节声明，不按子串排除“未作废”和“作废记录”。"""
    for part in _TITLE_PARTS.split(title):
        words = part.split()
        if _TITLE_STATE.search("".join(words)):
            return True
        # 空格也能分隔“D1 已作废”，但不能把“如何 撤回”当作标签。
        if (len(words) > 1 and words[-1].startswith(("已", "错误示例"))
                and not words[-2].endswith(("未", "非", "不是", "是否"))
                and _TITLE_STATE.fullmatch(words[-1])):
            return True
    return False


def _evidence(request, channel, candidate):
    if channel == "web":
        from ..nodes.rrf import RrfNode
        web = RrfNode._normalize_web_docs([{
            "snippet": candidate.content, "title": candidate.title, "url": candidate.url,
        }])[0]
        return Evidence(source="web", **web)
    return Evidence(source="local", chunk_id=candidate.chunk_id, content=candidate.content,
                    title=candidate.title, item_name=candidate.item_name,
                    snapshot=candidate.snapshot or request.snapshot, version=candidate.version)


def source_key(run_ref: str, doc: Evidence) -> str:
    return json.dumps([run_ref, doc.source, doc.snapshot, doc.version, doc.chunk_id],
                      ensure_ascii=False, separators=(",", ":"))


def retained_candidates(request, result, pool):
    """同一图谱位次可能回查出多个版本，按原片身份过滤旧字段。"""
    return tuple(
        candidate for candidate in result.candidates
        if source_key(request.run_ref, _evidence(request, result.attempt.channel, candidate)) in pool.evidence
    )


def _candidate_order(c):
    # 位次并列时，不能依赖存储层返回顺序或让同一来源的元数据漂移。
    return (c.rank, c.snapshot, c.version, c.chunk_id, c.url, c.content, c.title,
            c.item_name, c.score is None, c.score)


def build_pool(request: RetrievalRequest, results) -> EvidencePool:
    return build_pool_with_owners(request, results)[0]


def build_pool_with_owners(request: RetrievalRequest, results) -> tuple[EvidencePool, tuple[Hit, ...]]:
    """同一尝试最多结算一次。离线复用时允许多任务与多轮，仍限当前运行。"""
    events = {}
    for result in results:
        result = ToolResult.model_validate(result.model_dump())
        a = result.attempt
        if a.run_ref != request.run_ref:
            raise ValueError("event_scope")
        event = (a.round, a.task, CHANNELS.index(a.channel), a.attempt)
        if event in events and events[event] != result:
            raise ValueError("event_conflict")
        events[event] = result

    documents, hits, owned = {}, [], []
    fingerprints = defaultdict(set)
    owners = defaultdict(set)
    missing = 0
    for event in sorted(events):
        result = events[event]
        a = result.attempt
        query_ref = f"q:{a.round}:" + sha256(a.task.encode()).hexdigest()[:16]
        for candidate in sorted(result.candidates, key=_candidate_order):
            doc = _evidence(request, a.channel, candidate)
            key = source_key(request.run_ref, doc)
            if doc.source == "local" and not doc.snapshot:
                missing += 1
            digest = sha256(doc.content.encode()).hexdigest()
            fingerprints[key].add(digest)
            hit = Hit(key=key, channel=a.channel, query_ref=query_ref, task=a.task,
                      round=a.round, attempt=a.attempt, rank=candidate.rank,
                      score=candidate.score, digest=digest)
            hits.append(hit)
            # 合并后的原片可能补全商品名，不能把归属借给此前无型号的命中。
            if doc.source == "local" and doc.item_name:
                owned.append(hit)
            first = documents.setdefault(key, doc)
            if first.source == "local":
                if doc.item_name:
                    owners[key].add(doc.item_name)
                title = first.title or doc.title
                if title != doc.title and excluded_title(doc.title):
                    title = doc.title
                documents[key] = first.model_copy(update={
                    "title": title,
                    "item_name": first.item_name or doc.item_name,
                })

    conflicts, variants = {}, {}
    for key, values in fingerprints.items():
        # 同一定位不得归属于两个不同商品。保留原始正文指纹与各次命中供排查。
        if len(values) > 1 or len(owners[key]) > 1:
            if documents[key].source == "local":
                conflicts[key] = tuple(sorted(values))
                del documents[key]
            else:
                variants[key] = tuple(sorted(values))
    pool = EvidencePool(run_ref=request.run_ref, evidence=documents, hits=tuple(hits),
                        conflicts=conflicts, variants=variants, missing_snapshot=missing)
    return pool, tuple(owned)


def fuse(pool: EvidencePool, config) -> dict:
    """任务内按原始位次取最优票，渠道求和顺序与分支到达顺序无关。"""
    tasks = defaultdict(dict)
    for hit in pool.hits:
        if hit.key not in pool.evidence:
            continue
        ranks = tasks[hit.task].setdefault(hit.key, {})
        ranks[hit.channel] = min(hit.rank, ranks.get(hit.channel, hit.rank))

    tables = {}
    for task, buckets in sorted(tasks.items()):
        ordered = []
        for key, ranks in buckets.items():
            contributions = {}
            score = 0.
            for name in CHANNELS:
                if name in ranks:
                    rank = ranks[name]
                    weight = getattr(config, f"rrf_{name}_weight")
                    value = weight / (config.rrf_k + rank)
                    contributions[name] = {"rank": rank, "weight": weight, "score": value}
                    score += value
            first = next(iter(contributions))
            order = (-score, CHANNELS.index(first), ranks[first], key)
            ordered.append((order, {"key": key, "rrf_score": score, "contributions": contributions}))
        tables[task] = [row for _, row in sorted(ordered)[:config.rrf_max_results]]
    return tables


def materialize(pool: EvidencePool, ranking: list) -> list[dict]:
    """把排名对正文的引用还原为兼容的融合字段。"""
    docs = []
    for row in ranking:
        doc = pool.evidence[row["key"]]
        data = doc.model_dump(exclude_defaults=True)
        if doc.source == "web":
            data.update(title=doc.title, url=doc.url)
        data.update(rrf_score=row["rrf_score"], contributions=row["contributions"])
        docs.append(data)
    return docs


def select(ordered, limit, *, labels=None, required=(), decisive=(), conflicts=None):
    """仅消费各任务保留集与显式标注。每层轮转，单片只占一个名额。"""
    if type(limit) is not int or limit < 0:
        raise ValueError("invalid_limit")
    labels = labels or {}
    conflicts = conflicts or {}
    tables = [tuple(ordered[task]) for task in sorted(ordered)]
    available = {key for rows in tables for key in rows}
    uncovered = set(required)
    protected = {key for pair in conflicts.values() for key in pair}
    selected = {}

    def take(predicate):
        while len(selected) < limit:
            before = len(selected)
            for rows in tables:
                if len(selected) == limit:
                    break
                for key in rows:
                    if key not in selected and predicate(key):
                        selected[key] = None
                        uncovered.difference_update(labels.get(key, ()))
                        break
            if len(selected) == before:
                break

    take(set(decisive).__contains__)
    take(protected.__contains__)
    take(lambda key: not uncovered.isdisjoint(labels.get(key, ())))
    take(lambda key: True)

    possible = {target for key in available for target in labels.get(key, ())}
    gaps = {target: "budget" if target in possible else "missing" for target in sorted(uncovered)}
    gaps.update({target: "conflict" for target in conflicts})
    omitted = {target: [key for key in keys if key not in selected]
               for target, keys in conflicts.items() if not all(key in selected for key in keys)}
    return {"selected": list(selected), "gaps": gaps, "unselected_conflicts": omitted}
