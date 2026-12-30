"""内部候选，仅在原单次语义复核之后处理有完整依据的限定否定。"""
from knowledge.processor.query_process.agent.context import Budget
from knowledge.processor.query_process.agent.controller import Controller
from knowledge.processor.query_process.agent.grading import verdict
from knowledge.processor.query_process.agent.model import StructuredModel
from . import independent_manual, passage_agent, precision_review, qualified_rule
from .live_agent import LiveRun, prepare, publish


def _requests(question,count):
    if count==1:
        return (qualified_rule.parse(question),)
    parts=independent_manual.split_questions(question) if count==2 else None
    return tuple(map(qualified_rule.parse,parts)) if parts else (None,)*count


class QualifiedEvidence(precision_review.PrecisionEvidence):
    def _assess(self,grades,manifest,reason):
        assessed,approved,stop=super()._assess(grades,manifest,reason)
        if not self.audit or self.invalid:
            return assessed,approved,stop
        # 原复核器已验证完整清单和标签集合，审计记录按槽位、原始引文顺序排列。
        requests=_requests(self.graph.question,len(grades))
        if len(grades)==2:
            # 原问允许拆分并不足以证明任务独立。还要有执行图已批准的首轮无依赖计划。
            scope=getattr(self.graph,"scope",None)
            if not scope:
                return assessed,approved,stop
            _,targets,questions=scope
            if any(targets.get(g.goal.key)!=g.goal or qualified_rule.parse(questions.get(g.goal.key))!=query
                   for g,query in zip(grades,requests,strict=True)):
                return assessed,approved,stop
        final=list(assessed)
        audit=list(self.audit)
        accepted=set(approved)
        begin=0
        for i,(grade,query) in enumerate(zip(grades,requests,strict=True)):
            end=begin+len(grade.citations)
            cards=audit[begin:end]
            begin=end
            if not query or not cards or not any(qualified_rule.direct(query,c.text) for c in grade.citations):
                continue
            checked=assessed[i]
            # 不用矛盾的许可发布肯定。保留原有冲突、明确反证和其他槽位结果。
            if checked.status=="supports" and any(c.ref in approved for c in checked.citations):
                accepted.difference_update(c.ref for c in checked.citations)
                audit[end-len(cards):end]=[dict(c,check="qualified_mismatch",final="unknown") for c in cards]
                continue
            if (grade.status!="supports" or any(c["model"]!="fact" or c["check"]!="semantic"
                                                or c["final"]!="unknown" for c in cards)):
                continue
            run=self.graph.run
            run.check()
            primary=qualified_rule.resolve(query,grade,self.docs,run.request,run.manual_versions.get(grade.goal.item,""))
            if primary is None:
                continue
            # 只有这条完整陈述能独立证明结论。旁证不能成为额外反证，不能改变原句的限定。
            clip=primary.model_copy(update={"polarity":"refutes"})
            final[i]=grade.model_copy(update={"citations":(clip,)})
            accepted.add(clip.ref)
            for j,(original,card) in enumerate(zip(grade.citations,cards,strict=True),end-len(cards)):
                audit[j]=(dict(card,check="qualified",final="refutes") if original is primary
                          else dict(card,check="context_only",final="unknown"))
        self.audit=tuple(audit)
        revised=tuple(final)
        return (revised,accepted,verdict(revised)) if revised!=assessed else (assessed,accepted,stop)


def query(service,items,question,*,progress=lambda _:None,cancelled=None,observer=None,audit=None):
    """受控内部入口。非限定问句沿用上期装配，任何情况下都不注册公开路由。"""
    if (type(items) not in (list,tuple) or len(items) not in (1,2)
            or not any(_requests(question,len(items)))):
        return passage_agent.query(service,items,question,progress=progress,cancelled=cancelled,
                                   observer=observer,audit=audit)
    if audit is not None and (type(audit) is not list or audit):
        raise ValueError("invalid_audit")
    intent=prepare(service,items,question,progress)
    if isinstance(intent,dict):
        return intent
    run=LiveRun(service,cancelled)
    budget=Budget(limit=12)
    run.bind_model_budget(budget)
    model=StructuredModel(service.client,budget=budget,reply=1024,check=run.check)
    graph=passage_agent.PassageGraph(run,model,question,None,progress)
    evidence=QualifiedEvidence(graph,graph.confirm)
    evidence.observer=observer
    out=Controller(graph,progress=progress,grader=evidence,reuse_single_step=True).invoke(intent)
    if out.state.get("stop"):
        raise ValueError("plan_rejected")
    result=publish(out,evidence,run,budget)
    if evidence.invalid:
        raise ValueError("invalid_review")
    if audit is not None:
        audit.extend(evidence.audit)
    return result
