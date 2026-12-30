"""仅将已核验原片的命中渠道和轮次投影给显式启用的调用方。"""
import json
import re
from typing import Literal

from pydantic import Field, field_validator

from ..retrieval.contracts import CHANNELS, Contract, EvidencePool, ToolResult, decimal_id
from ..retrieval.evidence import _evidence, build_pool, source_key
from .grading import _candidates
from .graph import _load
from .planning import Plan, validate_plan, wave
from .routing import Intent, Name


class OriginHit(Contract):
    channel: Literal["embedding", "hyde", "kg"]
    round: int = Field(ge=1, le=3)


class CitationOrigin(Contract):
    item: Name
    chunk_id: str
    hits: tuple[OriginHit, ...] = Field(min_length=1, max_length=9)

    @field_validator("chunk_id")
    @classmethod
    def canonical_id(cls, value):
        if decimal_id(value) != value:
            raise ValueError("invalid_id")
        return value


def _verified_hits(request, intent, result):
    """从各轮已执行计划重建证据池，防止把其他目标、回执或轮次挂到当前引用。"""
    state = result.state
    rounds = [state, *state["increments"]]
    if (_load(Intent, state["intent"]) != intent or tuple(g.goal for g in result.grades) != intent.goals
            or type(result.rounds) is not int or len(rounds) != result.rounds + 1
            or len(rounds) > 3 or len(result.attempts) > 12):
        raise ValueError("invalid_scope")
    receipts = {(a.round, a.task): a for a in result.attempts}
    if len(receipts) != len(result.attempts):
        raise ValueError("duplicate_receipt")
    goals = {g.key: g for g in intent.goals}
    tasks, rows, owned = {}, [], set()
    for turn, part in enumerate(rounds, 1):
        plan = _load(Plan, part["plan"])
        steps = {s.key: s for s in plan.steps}
        if turn == 1:
            validate_plan(plan, intent, 12)
            tasks = {s.key: s.goal for s in plan.steps}
        elif len(steps) != len(plan.steps) or any(tasks[s.key] != s.goal for s in plan.steps):
            raise ValueError("changed_target")
        statuses = {}
        for key, raw in part["rows"].items():
            step = steps[key]
            row = _load(ToolResult, raw)
            a = row.attempt
            if (a != receipts.pop((turn, key))
                    or (a.channel, a.attempt) != (step.tool, f"{step.tool}-{turn}")):
                raise ValueError("invalid_receipt")
            statuses[key] = a.status
            rows.append(row)
            if a.status != "ok":
                continue
            ranking = state["rankings"].get(key, {})
            selected = ranking.get("selected", [])
            if (not isinstance(selected, list) or len(set(selected)) != len(selected)
                    or set(selected) - {entry["key"] for entry in ranking.get("fused", [])}):
                raise ValueError("invalid_selection")
            for candidate in row.candidates:
                # 合并可能从另一个渠道补齐商品名，不能将其借给本次命中。
                if candidate.item_name == goals[step.goal].item:
                    identity = source_key(request.run_ref, _evidence(request, a.channel, candidate))
                    if identity in selected:
                        owned.add((turn, key, identity))
        ready, blocked = wave(plan, statuses, 4)
        if ready or list(blocked) != part["blocked"]:
            raise ValueError("incomplete_plan")
    pool = build_pool(request, rows)
    if receipts or pool != _load(EvidencePool, state["pool"]):
        raise ValueError("invalid_pool")
    hits = {}
    for hit in pool.hits:
        if (hit.round, hit.task, hit.key) in owned:
            target = (tasks[hit.task], hit.key, hit.digest)
            hits.setdefault(target, set()).add((hit.round, hit.channel))
    return goals, pool, hits


def project_origins(request, intent, result, citations, *, versions=None,
                    read_mode_paragraphs=False) -> tuple[CitationOrigin, ...]:
    """只处理最终采用的引用。任一条无法归属时，整组留空，保留原回答。"""
    try:
        goals, pool, hits = _verified_hits(request, intent, result)
        visible = {}
        for clip in citations:
            goal = goals[clip.goal]
            # 与核验共享同一套快照、版本、属主、正文摘要和原句位置检查。
            version = (versions or {}).get(goal.item, "")
            checked, _ = _candidates(goal, {(clip.key, clip.digest)}, pool, request, version,
                                     read_mode_paragraphs=read_mode_paragraphs)
            if clip not in checked:
                return ()
            pairs = hits[clip.goal, clip.key, clip.digest]
            identity = goal.item, clip.chunk_id
            if visible.setdefault(identity, pairs) != pairs or len(visible) > 64:
                return ()
        return tuple(CitationOrigin(
            item=item, chunk_id=cid,
            hits=tuple(OriginHit(round=turn, channel=channel)
                       for turn, channel in sorted(pairs, key=lambda pair: (pair[0], CHANNELS.index(pair[1])))),
        ) for (item, cid), pairs in sorted(visible.items()))
    except Exception:
        # 来源反查仅用于可选标签，不应使已核验的正文失败或触发重投。
        return ()


def delivery_origins(origins, answer, done):
    """仅公开与交付正文一一对应的本地原片。来源缺失或多出一条均隐藏整组。"""
    if (not isinstance(origins, tuple) or not 1 <= len(origins) <= 64
            or "答案已核验" not in done or "保守退出" in done):
        return None
    refs = set(re.findall(r"^.+〔([A-Z0-9][A-Z0-9_-]{0,63}) · 原片 (-?[0-9]{1,19})〕$", answer, re.M))
    if len(refs) != len(origins) or len({cid for _, cid in refs}) != len(refs):
        return None
    # 只用已完成的核对事件约束上限，不能据此生成命中。
    last = 1
    for turn in (1, 2):
        if f"复核条件 {turn}" not in done:
            break
        last += 1
    rows = []
    for origin in origins:
        if type(origin) is not CitationOrigin or (origin.item, origin.chunk_id) not in refs:
            return None
        refs.remove((origin.item, origin.chunk_id))
        row = CitationOrigin.model_validate(origin.model_dump(warnings="error"))
        if len(set(row.hits)) != len(row.hits) or any(hit.round > last for hit in row.hits):
            return None
        rows.append(row.model_dump(mode="json", warnings="error"))
    return rows


def checked_delivery_origins(projector, origins, answer, done):
    """只交付从本轮核验记录生成的副本。自定义回调可撤下标签，不能扩大公开范围。"""
    rows = delivery_origins(origins, answer, done)
    if rows and projector is not delivery_origins:
        proposed = projector(origins, answer, done)
        # JSON 严格比较，避免布尔值和轮次整数在 Python 中被判为相同。
        if json.dumps(proposed, sort_keys=True, allow_nan=False) != json.dumps(rows, sort_keys=True):
            return None
    return rows
