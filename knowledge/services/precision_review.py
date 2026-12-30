"""内部候选。复用 Phase 13 的单次结构化判断，只在可证明的范围内改变判读。"""
from itertools import combinations
import re

from knowledge.processor.query_process.agent.context import Budget
from knowledge.processor.query_process.agent.controller import Controller
from knowledge.processor.query_process.agent.grading import verdict
from knowledge.processor.query_process.agent.model import StructuredModel
from . import clause_policy, live_scope
from .constraint_rules import questions
from .constraint_values import _normalize
from .live_agent import LiveGraph, LiveRun, prepare, publish
from .live_manual_service import _context, private_agent_text
from .precision_scope import motion_gap, scope_gap
from .precision_time import asks_limit, duration


_RULES = frozenset({"scope", "motion", "duration", "conflict"})
_SIGN = re.compile("不允许|不可以|不支持|禁止|不能|允许|可以|支持")
_DENY = {"不允许", "不可以", "不支持", "禁止", "不能"}


def _loses_opposition(texts, votes):
    """仅约束同条件、相同动作、正反谓词各一个的原文对。"""
    entries = []
    for text, vote in zip(texts, votes, strict=True):
        line = _normalize(text).strip("。.")
        parts = _SIGN.split(line)
        if len(parts) == 2 and parts[1]:
            sign = "block" if _SIGN.search(line)[0] in _DENY else "allow"
            entries.append((parts, sign, vote))
    for (left, a, x), (right, b, y) in combinations(entries, 2):
        if left == right and a != b and (x, y) not in ((a, b), ("outside", "outside")):
            return True
    return False


def _decide(question, grade, ids, effects, rules):
    clips = grade.citations
    texts = tuple(c.text for c in clips)
    votes = [effects[ids[c.ref]] for c in clips]
    active = [t for t, vote in zip(texts, votes, strict=True) if vote != "outside"]
    gap = None
    if "conflict" in rules and _loses_opposition(texts, votes):
        gap = "lost_opposition"
    if not gap and "scope" in rules:
        gap = scope_gap(question, active)
    if not gap and "motion" in rules:
        gap = motion_gap(question, active)
    if gap:
        return grade, set(), gap

    check = "semantic"
    if "duration" in rules and "fact" in votes and asks_limit(question) and len(clips) != 1:
        return grade, set(), "incomplete_limit"
    if "duration" in rules and len(clips) == 1 and votes[0] in ("allow", "block", "fact"):
        fits = duration(question, texts[0])
        if fits is None and votes[0] == "fact" and asks_limit(question):
            return grade, set(), "incomplete_limit"
        if fits is not None:
            expected = "allow" if fits else "block"
            if votes[0] not in ("fact", expected) or (fits and clips[0].polarity == "refutes"):
                return grade, set(), "inconsistent_limit"
            # 初选反证只能经原语义 block 通过，不能由中性事实改写。
            if votes[0] == "fact" and clips[0].polarity == "supports":
                effects = {ids[clips[0].ref]: expected}
                check = "within" if fits else "beyond"
    updated, accepted = live_scope._apply(grade, ids, effects,
                                          live_scope._CAPABILITY.search(question) is not None)
    return updated, accepted, check


def _rows(grades, manifest):
    rows, ids, seen = [], {}, set()
    if (manifest.omitted or len({g.goal.key for g in grades}) != len(grades)
            or len({g.goal.item for g in grades}) != len(grades)):
        return [], {}
    for slot, grade in enumerate(grades, 1):
        for n, c in enumerate(grade.citations, 1):
            origin = c.goal, c.chunk_id, c.start, c.end
            if (n > 3 or grade.unavailable or c.goal != grade.goal.key or c.ref in ids or origin in seen
                    or c not in manifest.clips or c.start < 0 or c.end - c.start != len(c.text)
                    or not clause_policy.trusted(c.text)):
                return [], {}
            seen.add(origin)
            ids[c.ref] = 10 * slot + n
            rows.append(dict(id=ids[c.ref], slot=slot, text=c.text))
    return (rows, ids) if len(rows) == len(manifest.clips) else ([], {})


def _parts(question, count):
    """沿用槽位完整性校验，只切去标签，保留数值中的空格和原始字符供严格判定。"""
    targets = questions(question, count)
    if not targets:
        return None
    parts = re.split(r"第\s*([一二12１２])\s*款", question)
    if len(parts) == 1:
        raw = (question,) * count
    else:
        pairs = zip(parts[1::2], parts[2::2], strict=True)
        by_slot = {1 if number in "一1１" else 2: text for number,text in pairs}
        if set(by_slot) != set(range(1, count+1)):
            return None
        raw = tuple(by_slot[i] for i in range(1, count+1))
    return raw if tuple(map(_normalize, raw)) == targets else None


class PrecisionEvidence(live_scope.ScopedEvidence):
    def __init__(self, graph, confirm, *, rules=_RULES):
        super().__init__(graph, confirm)
        if type(rules) is not frozenset or not rules <= _RULES:
            raise ValueError("invalid_rules")
        self.rules = rules
        self.audit, self.invalid = (), False

    def _assess(self, grades, manifest, reason):
        self.audit, self.invalid = (), False
        graph = self.graph
        q = graph.question
        parts = _parts(q, len(grades))
        if (not parts or clause_policy._COMMAND.search(_normalize(q))
                or private_agent_text(q)):
            return grades, set(), reason
        rows, ids = _rows(grades, manifest)
        if not rows:
            return grades, set(), reason
        data = _context([g.goal.item for g in grades], q, None)
        try:
            result = graph.model.ask(live_scope.PROMPT, {**data, "review": rows}, live_scope.Review)
            if type(result) is not live_scope.Review:
                raise ValueError("invalid_review")
            effects = {r.id: r.effect for r in result.labels}
            if len(effects) != len(result.labels) or effects.keys() != set(ids.values()):
                raise ValueError("invalid_labels")
        except ValueError:
            graph.run.check()
            self.invalid = True
            return grades, set(), reason
        revised, approved, audit = [], set(), []
        for grade, question in zip(grades, parts, strict=True):
            updated, accepted, check = _decide(question, grade, ids, effects, self.rules)
            revised.append(updated)
            approved.update(accepted)
            for clip in grade.citations:
                key = ids[clip.ref]
                final = next((c.polarity for c in updated.citations if c.ref in accepted
                              and c.model_copy(update={"polarity": clip.polarity}) == clip), "unknown")
                audit.append(dict(id=key, model=effects[key], check=check, final=final))
        self.audit = tuple(audit)
        final_grades = tuple(revised)
        if final_grades == grades:
            return grades, approved, reason
        return final_grades, approved, verdict(final_grades)


_OTHER = re.compile(r"(?:另(?:外)?一(?:台|部|个型号)|两台|两部)")
_COMPARE = re.compile(r"相比|差异|区别|异同|不同(?:吗|[?。]|$)|哪(?:个|台|部)更|一样吗|比(?:这|本|它|另)|"
                      r"比较(?:一下)?(?:这|本|它|另|两)|"
                      r"(?:和|与|跟)另(?:外)?一(?:台|部)(?:电脑|手机|设备|平板)?比(?!例|特|率|重|较好)")


def query(service, items, question, *, progress=lambda _: None, cancelled=None, observer=None, audit=None):
    """仅供受控实验。先执行原入口校验，缺少被比较的商品时不请求任何模型。"""
    if audit is not None and (type(audit) is not list or audit):
        raise ValueError("invalid_audit")
    intent = prepare(service, items, question, progress)
    if isinstance(intent, dict):
        return intent
    q = _normalize(question)
    if len(intent.items) == 1 and _OTHER.search(q) and _COMPARE.search(q):
        return dict(path="clarify", answer="请在“对比商品”中选中第二款商品。", eligible=False,
                    sources=[], missing=[], retrieved=0, checked=0, rounds=0, steps=[], usage=Budget().chat_usage())
    run = LiveRun(service, cancelled)
    budget = Budget(limit=12)
    run.bind_model_budget(budget)
    model = StructuredModel(service.client, budget=budget, reply=1024, check=run.check)
    graph = LiveGraph(run, model, question, None, progress)
    evidence = PrecisionEvidence(graph, service.confirm)
    evidence.observer = observer
    out = Controller(graph, progress=progress, grader=evidence, reuse_single_step=True).invoke(intent)
    if out.state.get("stop"):
        raise ValueError("plan_rejected")
    result = publish(out, evidence, run, budget)
    if evidence.invalid:
        raise ValueError("invalid_review")
    if audit is not None:
        audit.extend(evidence.audit)
    return result
