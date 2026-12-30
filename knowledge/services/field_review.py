"""沿用已封存的单次复核，新增可证明的属性与单句条件检查。"""
from knowledge.processor.query_process.agent.context import Budget
from knowledge.processor.query_process.agent.controller import Controller
from knowledge.processor.query_process.agent.grading import verdict
from knowledge.processor.query_process.agent.model import StructuredModel
from . import field_action, field_facts
from .clause_policy import judge
from .clause_review import ClauseEvidence
from .constraint_rules import questions
from .live_agent import LiveGraph,LiveRun,prepare,publish


def _adjust(question,clip,row,single):
    # 原反证绝不重写为支持。多条证据只允许收紧，避免删去旁证来换取许可。
    if clip.polarity=="refutes":
        return
    if row["intent"]=="fact":
        if row["final"]=="supports":
            row["check"] = field_facts.check(question,clip.text)
            if row["check"] in ("invalid","missing"):
                row["final"] = "unknown"
        return
    rule = judge(question,clip.text)
    change = field_action.adjustment(question,clip.text,row["model"],rule)
    if not change:
        return
    if change.direction=="unknown" or single:
        row.update(check=change.rule,final=change.direction)


class FieldEvidence(ClauseEvidence):
    def _assess(self,grades,manifest,reason):
        reviewed,accepted,original = super()._assess(grades,manifest,reason)
        if not self.audit:
            return reviewed,accepted,original
        targets = questions(self.graph.question,len(grades))
        rows = {r["id"]:dict(r,before=r["final"],check="unchanged") for r in self.audit}
        updated = list(reviewed)
        for slot,(q,grade,base) in enumerate(zip(targets,grades,reviewed,strict=True),1):
            clips = grade.citations
            checks = [rows[slot*10+i] for i in range(1,len(clips)+1)]
            for clip,entry in zip(clips,checks,strict=True):
                _adjust(q,clip,entry,len(clips)==1)
            if not any(r["final"]!=r["before"] for r in checks):
                continue
            accepted.difference_update(c.ref for c in base.citations)
            if len(clips)==1 and checks[0]["final"]!="unknown":
                kept = clips[0].model_copy(update={"polarity":checks[0]["final"]})
                updated[slot-1] = grade.model_copy(update={"citations":(kept,)})
                accepted.add(kept.ref)
            else:
                # 保留整槽原证据供发布器执行缺证与冲突处理，不留下半个结论。
                updated[slot-1] = grade
                for entry in checks:
                    entry["final"] = "unknown"
        self.audit = tuple(rows.values())
        result = tuple(updated)
        if result==reviewed:
            return reviewed,accepted,original
        return result,accepted,verdict(result)


def query(service,items,question,*,progress=lambda _:None,cancelled=None,observer=None,audit=None):
    """内部候选复用手册图和发布器，不为已封存版本增加分支。"""
    if audit is not None and (type(audit) is not list or audit):
        raise ValueError("invalid_audit")
    intent = prepare(service,items,question,progress)
    if isinstance(intent,dict):
        return intent
    run = LiveRun(service,cancelled)
    budget = Budget(limit=12)
    run.bind_model_budget(budget)
    model = StructuredModel(service.client,budget=budget,reply=1024,check=run.check)
    graph = LiveGraph(run,model,question,None,progress)
    evidence = FieldEvidence(graph,service.confirm)
    evidence.observer = observer
    output = Controller(graph,progress=progress,grader=evidence,reuse_single_step=True).invoke(intent)
    if output.state.get("stop"):
        raise ValueError("plan_rejected")
    result = publish(output,evidence,run,budget)
    if evidence.invalid:
        raise ValueError("invalid_review")
    if audit is not None:
        audit.extend(evidence.audit)
    return result
