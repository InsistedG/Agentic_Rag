"""Phase 17 · 原提示只取一张票，经两版实际复核程序独立判读。"""
from types import SimpleNamespace

from knowledge.services import clause_review, live_scope
from knowledge.services.live_scope import Review
from . import field_replay as field, trial_cases as cases


def invalid(job):
    return dict(id=job["id"],method=job["method"],request=None,votes=[],observed={},audit={},failed=True)


def _input(job):
    if (type(job) is not dict or job.keys()!={"method","id","question","lines"}
            or job["method"] not in ("scoped","shared") or type(job["lines"]) is not list
            or not 1<=len(job["lines"])<=3 or not cases.prior._safe(job["question"])
            or not cases.past.clause_policy.trusted(job["question"].rstrip("?？"))
            or not all(cases.prior._safe(t) and cases.past.clause_policy.trusted(t) for t in job["lines"])
            or len(set(job["lines"]))!=len(job["lines"])):
        raise ValueError("invalid_input")
    scoped = job["method"]=="scoped"
    prompt = live_scope.PROMPT if scoped else clause_review.PROMPT
    # 键的插入顺序会影响最终消息，分别保留两个已封存版本的顺序。
    clips = [dict(id=i,slot=1,text=t) if scoped else dict(slot=1,id=i,text=t)
             for i,t in enumerate(job["lines"],11)]
    data = dict(question=job["question"],products=["测试设备"],review=clips)
    return prompt,data


def _ordered(reply,count):
    if type(reply) is not Review:
        raise ValueError("invalid_reply")
    labels = {r.id:r.effect for r in reply.labels}
    if len(labels)!=len(reply.labels) or sorted(labels)!=list(range(11,11+count)):
        raise ValueError("invalid_labels")
    return [labels[k] for k in sorted(labels)]


def replay(job,votes):
    task,data = _input(job)
    if type(votes) is not list or len(votes)!=len(job["lines"]):
        raise ValueError("invalid_votes")
    reply = Review.model_validate(dict(labels=tuple(dict(id=i,effect=v) for i,v in enumerate(votes,11))))
    digest = field.payload(task,data,Review)
    observed,audit = {},{}
    if job["method"]=="scoped":
        calls = []

        def ask(task,data,schema):
            if schema is not Review or calls:
                raise ValueError("unexpected_review")
            calls.append(field.payload(task,data,schema))
            return reply

        # 旧程序附有判分字段，这里只读取实际结论；没有传入任何金标。
        result = cases.past.assess(dict(job,expected=None),SimpleNamespace(ask=ask))
        if calls!=[digest] or result["failed"] or result["votes"]!=votes:
            raise ValueError("different_review")
        observed["scoped"],audit["scoped"] = result["observed"],result["audit"]
    else:
        for mode in ("clause","field"):
            try:
                result = field.review(job["question"],job["lines"],votes,mode=mode)
            except (AttributeError,TypeError,KeyError):
                raise ValueError("unexpected_review") from None
            if result["request"]!=digest or result["calls"]!=1:
                raise ValueError("different_prompt")
            observed[mode],audit[mode] = result["observed"],result["audit"]
    return dict(id=job["id"],method=job["method"],request=digest,votes=votes,
                observed=observed,audit=audit,failed=False)


def assess(job,model):
    # 在唯一网络请求之前用不确定标签走原路径。返回后仍校验本次消息与实际标签。
    prompt,data = _input(job)
    count = len(job["lines"])
    check = replay(job,["unclear"]*count)
    answer = model.ask(prompt,data,Review)
    row = replay(job,_ordered(answer,count))
    if row["request"]!=check["request"] or field.payload(prompt,data,Review)!=check["request"]:
        raise ValueError("input_changed")
    return row
