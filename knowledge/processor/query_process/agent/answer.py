"""核验后发布。草稿不包含自由正文，最终文本完全由通过核验的出处和判定渲染。"""
from typing import Literal

from ..retrieval.contracts import Contract, Ref
from .grading import verdict
from .routing import Goal
from .model import structured_messages


class Claim(Contract):
    target: Goal
    status: Literal["supports", "refutes", "conflict", "missing", "omitted"]
    refs: tuple[Ref, ...]


class AnswerDraft(Contract):
    conclusion: Literal["yes", "no", "unknown", "conflict", "facts"]
    claims: tuple[Claim, ...]


class Review(Contract):
    draft: AnswerDraft | None = None
    answer: str = "资料未通过核验，尚无法确认。"
    corrections: int = 0


class Verification(Contract):
    ref: Ref
    supported: bool


def compose(grades, manifest, statuses=()):
    visible = {c.ref: c for c in manifest.clips}
    conclusion = verdict(grades, statuses)
    claims = []
    omitted = set(manifest.omitted)
    for g in grades:
        clips = tuple(c for c in g.citations if visible.get(c.ref) == c)
        # 独立否决不需要证明其余条件。标注被预算截断的目标，不引用冲突半侧。
        shown_status = g.model_copy(update={"citations": clips}).status
        if (conclusion == "no" and shown_status != g.status
                and all(c.ref in omitted for c in g.citations if visible.get(c.ref) != c)):
            claims.append(Claim(target=g.goal, status="omitted", refs=()))
        else:
            claims.append(Claim(target=g.goal, status=g.status, refs=tuple(c.ref for c in clips)))
    return AnswerDraft(conclusion=conclusion, claims=tuple(claims))


def _matches(draft, expected):
    """只允许同一陈述内换序。逐项排序比较保留重复次数，禁止跨目标挪用。"""
    try:
        draft = AnswerDraft.model_validate(draft.model_dump())
        return (draft.conclusion == expected.conclusion and len(draft.claims) == len(expected.claims)
                and all(a.target == b.target and a.status == b.status and sorted(a.refs) == sorted(b.refs)
                        for a, b in zip(draft.claims, expected.claims, strict=True)))
    except (ValueError, TypeError, AttributeError):
        return False


def verify(draft, grades, manifest, statuses=(), verifier=None):
    """适用条件和前提必须双向一致。核验可见部分时同时比对截断前的完整结论。"""
    try:
        if not grades:
            return False
        expected = compose(grades, manifest, statuses)
        if not _matches(draft, expected):
            return False
        return _verify_claims(expected, grades, verifier)
    except (ValueError, TypeError, AttributeError, RuntimeError, TimeoutError):
        return False


def _claim_evidence(draft, grades):
    """可见原句须能重现分级，未能证明与原本缺少资料分开处理。"""
    if len({g.goal.key for g in grades}) != len(grades):
        return None
    if draft.conclusion == "no" and not any(
            c.status == "refutes" and c.refs for c in draft.claims):
        return None
    visible = []
    for claim, g in zip(draft.claims, grades, strict=True):
        if len(set(claim.refs)) != len(claim.refs):
            return None
        if claim.status == "omitted":
            continue
        clips = tuple(c for c in g.citations if c.ref in claim.refs)
        if g.model_copy(update={"citations": clips}).status != g.status:
            return None
        visible.extend((g.goal, clip) for clip in clips)
    return visible


def _verify_claims(draft, grades, verifier):
    try:
        evidence = _claim_evidence(draft, grades)
        if evidence is None:
            return False
        for goal, clip in evidence:
            if not clip.semantic:
                continue
            if verifier is None:
                return False
            result = verifier.ask("独立检查原句是否证明当前方向和条件。不得添加新事实。",
                                  {"ref": clip.ref, "goal": goal.model_dump(),
                                   "text": clip.text, "polarity": clip.polarity}, Verification)
            if result.ref != clip.ref or result.supported is not True:
                return False
    except (ValueError, TypeError, AttributeError, RuntimeError, TimeoutError):
        return False
    return True


_TITLES = {
    "yes": "指定条件下可行。以下必要条件都有资料支持。",
    "no": "指定接法不可行。至少一个必要条件不满足。",
    "unknown": "资料不足，尚无法确认。",
    "conflict": "资料冲突，尚无法确认。请核对对应版本的手册。",
    "facts": "已核实的接口规格",
}


def _render(draft, manifest, grades):
    unavailable = {g.goal.key for g in grades if g.unavailable}
    visible = {c.ref: c for c in manifest.clips}
    lines = [_TITLES[draft.conclusion]]
    for claim in sorted(draft.claims, key=lambda c: c.status not in ("refutes", "conflict")):
        goal = claim.target
        if goal.key in unavailable:
            lines.append(f"{goal.item} 的资料暂时无法读取，请稍后重试。")
        elif claim.status == "omitted":
            lines.append(f"{goal.item} 的{goal.attribute}受上下文长度限制，本次省略。")
        elif claim.status == "missing":
            condition = f"（{goal.condition}）" if goal.condition else ""
            lines.append(f"{goal.item} 的{goal.attribute}{condition}未找到适用依据。")
        for ref in claim.refs:
            clip = visible[ref]
            lines.append(f"{clip.text}〔{goal.item} · 原片 {clip.chunk_id}〕")
    return "\n\n".join(lines)


def _writer_request(grades, evidence, revision):
    return (
        "根据原句列出全部目标的状态、引用和整体结论。只引用实际提供的 ref。",
        {"goals": [g.goal.model_dump() for g in grades], "evidence": evidence, "revision": revision},
        AnswerDraft,
    )


def writer_capacity(grades, budget, reply):
    """清单按完整 JSON 数组计量。扣除指令、Schema、目标及外层 JSON，保留数组位置。"""
    messages = structured_messages(*_writer_request(grades, [], 0))
    fixed = sum(len(message.content.encode("utf-8")) for message in messages) - len(b"[]")
    return max(0, budget.available(reply) - fixed)


def review(grades, manifest, statuses=(), *, writer=None, verifier=None):
    if not grades or verdict(grades, statuses) == "failed":
        return Review()
    for correction in range(2 if writer else 1):
        try:
            expected = compose(grades, manifest, statuses)
            draft = expected
            if writer is not None:
                if _claim_evidence(expected, grades) is None:
                    return Review(corrections=correction)
                draft = writer.ask(*_writer_request(grades, manifest.payload, correction))
            if not _matches(draft, expected):
                continue
            # 只核验与渲染服务端原序。独立核验失败不能靠改写重试。
            if _verify_claims(expected, grades, verifier):
                return Review(draft=expected, answer=_render(expected, manifest, grades), corrections=correction)
            return Review(corrections=correction)
        except (ValueError, TimeoutError, RuntimeError):
            return Review(corrections=correction)
    return Review(corrections=int(writer is not None))
