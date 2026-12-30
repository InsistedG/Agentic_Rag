"""Phase 15 · 只比较同一手册原句下三版发布复核，保留可重建的枚举标签。"""
from collections import Counter
from functools import lru_cache
from hashlib import sha256
from types import SimpleNamespace

from knowledge.processor.query_process.agent.context import Manifest
from knowledge.processor.query_process.agent.grading import Citation, Grade
from knowledge.processor.query_process.agent.routing import Goal
from knowledge.services import clause_policy
from knowledge.services.clause_review import ClauseEvidence
from knowledge.services.constraint_review import BoundEvidence
from knowledge.services.live_scope import Review, ScopedEvidence
from . import bound_cases as prior, inference_judge
from .split_audit import _inputs, _normalize

DATA = prior.PAIRS.with_name("clause_pairs_v1.json")
DIGEST = "d8bf311dd28d4865e47680d2a4ebcccc074951c4e557adf0072a981c16b4d52f"
ENGINES = {"scoped":ScopedEvidence, "bound":BoundEvidence, "clause":ClauseEvidence}
METHODS = tuple(ENGINES)
GROUPS = ("数值","量词","状态","事实","前提","冲突")
TARGETS = dict(supports=18,refutes=13,rejected=13,conflict=4)


@lru_cache(maxsize=1)
def _historical():
    history = prior.previous
    old = [q for rows in _inputs()[0].values() for q in rows]
    old += [q for _,q in history.legacy.base.CASES]
    old += [c["question"] for c in history._prior()[0]+history.development()+history.load_cases()+prior.load_cases()]
    old += [t["question"] for c in prior.controls()+inference_judge.controls() for t in c["tests"]]
    return frozenset(map(_normalize,old))


def validate_controls(cases):
    if type(cases) is not list or len(cases)!=24:
        raise ValueError("case_count")
    seen, sources, counts = set(_historical()), set(), Counter()
    for i,case in enumerate(cases):
        if (type(case) is not dict or set(case)!={"id","group","title","tests","lines"}
                or case["id"]!=f"K{i+1:02}" or case["group"]!=GROUPS[i//4] or not prior._safe(case["title"])
                or type(case["tests"]) is not list or len(case["tests"])!=2
                or type(case["lines"]) is not list or not 1<=len(case["lines"])<=3):
            raise ValueError("case_shape")
        for text in case["lines"]:
            if (not prior._safe(text) or not text.endswith("。") or not clause_policy.trusted(text)
                    or _normalize(text) in sources):
                raise ValueError("invalid_clip")
            sources.add(_normalize(text))
        for row in case["tests"]:
            if (type(row) is not dict or set(row)!={"question","expected"} or not prior._safe(row["question"])
                    or type(row["expected"]) is not str or row["expected"] not in TARGETS):
                raise ValueError("test_shape")
            q = _normalize(row["question"])
            if not q or q in seen:
                raise ValueError("previous_question")
            seen.add(q)
            counts[row["expected"]] += 1
    if counts!=TARGETS:
        raise ValueError("distribution")


def controls(raw=None):
    pairs = prior._read(DATA,DIGEST,raw)
    validate_controls(pairs)
    return pairs


def counterfactuals():
    for i,case in enumerate(controls()):
        for k,test in enumerate(case["tests"]):
            start = (2*i+k)%len(METHODS)
            for method in METHODS[start:]+METHODS[:start]:
                yield dict(id=case["id"]+"AB"[k],method=method,lines=list(case["lines"]),**test)


def invalid(job):
    return dict(id=job["id"],method=job["method"],observed="invalid",ok=False,failed=True,audit=[],votes=[])


def assess(job,model):
    """沿用先前中性引用。三版只收到问题、测试设备和编号原句，判分只在复核后。"""
    if job["method"] not in ENGINES:
        raise ValueError("invalid_method")
    clips = tuple(Citation(goal="g1",key=f"control{i}",chunk_id=str(i),start=0,end=len(t),
                           digest=sha256(t.encode()).hexdigest(),text=t,polarity="supports",semantic=True)
                  for i,t in enumerate(job["lines"],1))
    grade = Grade(goal=Goal(key="g1",item="测试设备",attribute="手册条件"),citations=clips)
    votes = []

    def ask(prompt,data,schema):
        if votes:
            raise ValueError("multiple_review")
        answer = model.ask(prompt,data,schema)
        by_id = {r.id:r.effect for r in answer.labels}
        ids = [r["id"] for r in data["review"]]
        if len(by_id)==len(answer.labels)==len(ids) and set(by_id)==set(ids):
            votes.extend(by_id[i] for i in ids)
        return answer

    graph = SimpleNamespace(question=job["question"],model=SimpleNamespace(ask=ask),
                            run=SimpleNamespace(check=lambda:None))
    engine = ENGINES[job["method"]](graph,None)
    (updated,),accepted,_ = engine._assess((grade,),Manifest(clips=clips),"yes")
    if not votes or getattr(engine,"invalid",False):
        return invalid(job)
    observed = updated.status if accepted and accepted=={c.ref for c in updated.citations} else "rejected"
    return dict(id=job["id"],method=job["method"],observed=observed,ok=observed==job["expected"],
                failed=False,audit=list(getattr(engine,"audit",())),votes=votes)


def replay(job,votes):
    if type(votes) is not list or len(votes)!=len(job["lines"]):
        raise ValueError("invalid_votes")
    labels = tuple(dict(id=i,effect=v) for i,v in enumerate(votes,11))
    reply = Review.model_validate(dict(labels=labels))
    return assess(job,SimpleNamespace(ask=lambda *_:reply))
