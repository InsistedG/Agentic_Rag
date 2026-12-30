"""内部手册实验。独立分问仅参与本机短句评分，不改变已批准的原始计划。"""
from knowledge.processor.query_process.agent.context import Budget
from knowledge.processor.query_process.agent.controller import Controller
from knowledge.processor.query_process.agent.graph import _load
from knowledge.processor.query_process.agent.model import StructuredModel
from knowledge.processor.query_process.agent.planning import Plan
from knowledge.processor.query_process.agent.routing import Intent
from knowledge.processor.query_process.retrieval.contracts import EvidencePool
from . import independent_manual, precision_review
from .live_agent import LiveGraph, LiveRun, prepare, publish
from .passage_rank import promote


class PassageGraph(LiveGraph):
    def __init__(self,run,model,question,preferences,progress):
        super().__init__(run,model,question,preferences,progress)
        self.scope=None
        self.promotions={}
        self._ownership={}

    def configure(self,intent,plan):
        """原图和只读探针共用入口，校验后只保存按目标绑定的原始分句。"""
        self.scope=None
        bound=independent_manual.bind(intent,plan,self.run.remaining)
        self._check_actions(plan,intent,1)
        if bound is intent or self.question!=intent.question:
            return
        parts=independent_manual.split_questions(self.question)
        goals={g.key:g for g in intent.goals}
        questions={key:text for key,text in zip(goals,parts,strict=True)}
        self.scope=({step.key:step for step in plan.steps},goals,questions)

    def _dynamic(self,state):
        patch=super()._dynamic(state)
        self.configure(_load(Intent,patch["intent"]),_load(Plan,patch["plan"]))
        return patch

    def rank(self,rows,steps,goals,previous=None):
        original=super().rank(rows,steps,goals,previous)
        if previous is not None:
            return original
        return self.protect(rows,steps,goals,original)

    def protect(self,rows,steps,goals,original):
        if not self.scope:
            return original
        expected,targets,questions=self.scope
        if expected!=steps or targets!=goals or self.promotions:
            raise ValueError("invalid_passage_plan")
        tables=original["rankings"]
        if (set(tables)!=set(steps) or len(rows)!=2 or {r.attempt.task for r in rows}!=set(steps)
                or any(r.attempt.status!="ok" or r.attempt.channel!="embedding" or r.attempt.round!=1
                       or r.attempt.run_ref!=self.run.request.run_ref
                       or r.counts.get("invalid") or r.counts.get("missing") for r in rows)
                or any(table["reason"] or not table["selected"] for table in tables.values())):
            return original
        pool=_load(EvidencePool,original["pool"])
        promotions,ownership,revised={},{},{}
        for key,step in steps.items():
            goal=goals[step.goal]
            self.run.check_action(step,goal,1)
            outcome=promote(self.run,goal,key,questions[step.goal],pool,tables[key],
                            confirm=self.run.service.confirm)
            if outcome.action!="short":
                for entry in tables[key]["fused"]:
                    ref=entry["key"]
                    doc=pool.evidence[ref]
                    ownership[doc.item_name,doc.chunk_id]=ref in outcome.owned
            promotions[key]=outcome
            revised[key]=dict(tables[key],selected=list(outcome.selected))
        self.run.check()
        self.promotions,self._ownership=promotions,ownership
        return dict(original,rankings=revised)

    def confirm(self,keys):
        """原证据节点仍做在线核实。若两次归属变化，禁止用旧授权解释新结果。"""
        confirmed=self.run.service.confirm(keys)
        if self._ownership:
            if (type(confirmed) not in (set,frozenset) or not confirmed<=set(keys)
                    or any((k in confirmed)!=self._ownership[k] for k in keys if k in self._ownership)):
                raise ValueError("changed_passage_ownership")
        return confirmed


def query(service,items,question,*,progress=lambda _:None,cancelled=None,observer=None,audit=None):
    if type(items) not in (list,tuple) or len(items)!=2 or not independent_manual.split_questions(question):
        return precision_review.query(service,items,question,progress=progress,cancelled=cancelled,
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
    graph=PassageGraph(run,model,question,None,progress)
    evidence=precision_review.PrecisionEvidence(graph,graph.confirm)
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
