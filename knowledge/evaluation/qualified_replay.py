"""Phase 22 · 原单次请求的同票复算和独立构造的条件变换，不接入网络。"""
from collections import Counter
from hashlib import sha256
from types import SimpleNamespace

from knowledge.processor.query_process.agent.context import Manifest
from knowledge.processor.query_process.agent.grading import Citation,Grade
from knowledge.processor.query_process.agent.routing import Goal
from knowledge.processor.query_process.retrieval.contracts import Evidence,RetrievalRequest
from knowledge.processor.query_process.retrieval.evidence import source_key
from knowledge.services import clause_policy, live_scope, precision_review, qualified_review
from . import field_replay, precision_replay as prior, qualified_cases as cases
from .bge_reliability import _json


MATRIX_DIGEST="c856cf8afa97e64377d77d7581154e8bc3b1a48d8bb92c49aa405bbbffdb09a0"


def _check(ok):
    if not ok:
        raise ValueError("invalid_qualified_replay")


def _material(question,lines,prior_signs,heading):
    _check(type(question) is str and question.strip() and question.isprintable()
           and type(heading) is str and (not heading or heading.isprintable() and heading.startswith("#"))
           and type(lines) is type(prior_signs) is list and 1<=len(lines)==len(prior_signs)<=3
           and all(type(t) is str and t.isprintable() and clause_policy.trusted(t) for t in lines)
           and len(set(lines))==len(lines) and all(s in ("supports","refutes") for s in prior_signs))
    request=RetrievalRequest(run_ref="synthetic",snapshot="offline",deadline=100)
    goal=Goal(key="g1",item="测试设备",attribute="手册条件")
    prefix=heading+"\n" if heading else ""
    body=prefix+"\n".join(lines)
    doc=Evidence(source="local",chunk_id="1",content=body,snapshot=request.snapshot,item_name=goal.item)
    start=len(prefix)
    clips=[]
    for text,sign in zip(lines,prior_signs,strict=True):
        clips.append(Citation(key=source_key(request.run_ref,doc),goal=goal.key,chunk_id=doc.chunk_id,text=text,
                              start=start,end=start+len(text),digest=sha256(body.encode()).hexdigest(),
                              semantic=True,polarity=sign))
        start+=len(text)+1
    return Grade(goal=goal,citations=tuple(clips)),{(goal.item,doc.chunk_id):doc},request


def _run(cls,question,grade,docs,request,votes):
    calls=[]
    clips=grade.citations
    def ask(task,data,schema):
        _check(not calls and schema is live_scope.Review and task==live_scope.PROMPT)
        calls.append(field_replay.payload(task,data,schema))
        return schema.model_validate(dict(labels=tuple(dict(id=i,effect=v) for i,v in enumerate(votes,11))))

    run=SimpleNamespace(request=request,manual_versions={},check=lambda:None)
    graph=SimpleNamespace(question=question,model=SimpleNamespace(ask=ask),run=run)
    judge=cls(graph,None)
    judge.docs=docs.copy()
    (updated,),refs,_=judge._assess((grade,),Manifest(clips=clips),"yes")
    _check(not judge.invalid and len(calls)==1 and updated.goal==grade.goal
           and [c["model"] for c in judge.audit]==votes
           and [c["id"] for c in judge.audit]==list(range(11,11+len(clips))))
    accepted=[c for c in updated.citations if c.ref in refs]
    _check(len(accepted)==len(refs) and (not refs or len(accepted)==len(updated.citations)))
    # 同片不同句不能按片号合并。修正只允许方向变化，全部已批准引用必须回到唯一原句。
    seen=set()
    for clip,card in zip(clips,judge.audit,strict=True):
        match=[c for c in accepted if c.model_copy(update={"polarity":clip.polarity})==clip]
        _check(len(match)<=1 and card["final"]==(match[0].polarity if match else "unknown"))
        if match:
            _check(match[0].ref not in seen)
            seen.add(match[0].ref)
    _check(seen==refs)
    return dict(request=calls[0],status=updated.status if refs else "rejected",audit=list(judge.audit))


def compare_sources(question,grade,docs,request,votes):
    _check(type(votes) is list and 1<=len(votes)==len(grade.citations)<=3
           and all(type(v) is str and v in ("fact","allow","block","unclear","outside") for v in votes))
    raw=dict(question=question,products=[grade.goal.item],
             review=[dict(id=i,slot=1,text=c.text) for i,c in enumerate(grade.citations,11)])
    expected=field_replay.payload(live_scope.PROMPT,raw,live_scope.Review)
    before,after=(_run(cls,question,grade,docs,request,votes) for cls in
                  (precision_review.PrecisionEvidence,qualified_review.QualifiedEvidence))
    _check(before["request"]==after["request"]==expected)
    return dict(request=expected,calls=0,votes=votes.copy(),before=before["status"],after=after["status"],
                audit=after["audit"])


def compare(*,question,lines,votes,prior,heading):
    grade,docs,request=_material(question,lines,prior,heading)
    return compare_sources(question,grade,docs,request,votes)


def historical(phase):
    """真实旧票仅用于重放，同题同消息。第 15 期原始请求摘要未保存，单列可核实数。"""
    source=prior.load(phase)
    records=[]
    jobs=[job for job in prior.cases(phase).counterfactuals() if job["method"]=="scoped"]
    for job,old in zip(jobs,source["rows"],strict=True):
        pair=compare(question=job["question"],lines=job["lines"],votes=old["votes"],
                     prior=["supports"]*len(job["lines"]),heading="")
        _check(job["id"]==old["id"] and pair["before"]==old["after"] and pair["request"]==old["request"])
        records.append(dict(id=job["id"],target=old["target"],**pair))
    _check(len(records)==48)
    before,after=(field_replay.summarize(records,k) for k in ("before","after"))
    _check(before==source["after"] and before["correct"]=={15:47,17:48}[phase])
    gains=[r["id"] for r in records if r["before"]!=r["target"]==r["after"]]
    losses=[r["id"] for r in records if r["after"]!=r["target"]==r["before"]]
    passed=not losses and after["correct"]>=before["correct"] and not any(
        after[k] for k in ("false_allow","false_block","split_conflict"))
    return dict(phase=phase,before=before,after=after,records=records,gains=gains,losses=losses,same=len(records),
                unresolved=[r["id"] for r in records if r["target"]!=r["after"]],
                verified_messages=source["historical_messages"],requests=0,passed=passed)


def input_digest():
    return sha256(_json(cases.synthetic())).hexdigest()


def matrix():
    examples=cases.synthetic()
    _check(sha256(_json(examples)).hexdigest()==MATRIX_DIGEST)
    groups={}
    scores=Counter()
    errors=[]
    for r in examples:
        pair=compare(**r["test"])
        base,new=pair["before"],pair["after"]
        expected=r["expected"]
        group=groups.setdefault(r["group"],dict(total=0,before=0,correct=0))
        group["total"]+=1
        group["before"]+=int(base==expected)
        group["correct"]+=int(new==expected)
        scores["baseline"]+=base==expected
        scores["converted"]+=base=="rejected" and new=="refutes"
        scores["veto"]+=base=="supports" and new=="rejected"
        scores["false_block"]+=new=="refutes" and expected!="refutes"
        scores["false_allow"]+=new=="supports" and expected!="supports"
        scores["preserved_conflict"]+=base==new==expected=="conflict"
        if new!=expected:
            errors.append(r["number"])
    return dict(total=len(examples),correct=len(examples)-len(errors),requests=0,digest=MATRIX_DIGEST,
                passed=not errors,errors=errors,same=len(examples),groups=groups,**scores)
