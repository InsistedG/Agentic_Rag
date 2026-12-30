"""已确认双款问题的内部检索实验。只在原计划允许时使用独立的原始分问。"""
import re

from knowledge.processor.query_process.agent.context import Budget
from knowledge.processor.query_process.agent.controller import Controller
from knowledge.processor.query_process.agent.graph import _load
from knowledge.processor.query_process.agent.model import StructuredModel
from knowledge.processor.query_process.agent.planning import Plan, validate_plan
from knowledge.processor.query_process.agent.routing import Goal, Intent
from . import clause_policy, precision_review
from .constraint_values import _normalize
from .live_agent import LiveGraph, LiveRun, prepare, publish
from .live_manual_service import private_agent_text


_TWO = re.compile(r"\s*第\s*[一二12１２]\s*款[^?？。！!；;]+[?？]\s*"
                  r"第\s*[一二12１２]\s*款[^?？。！!；;]+[?？]\s*")
_LINKED = re.compile(
    r"另一|另外一|前者|后者|上面那|上述|上一款|前一款|后一款|此时|这样|这种|该(?:信号|接口|设备|方式|配件)|"
    r"相同|一样|同样|同时|一起|共同|这套|两款|两者|两台|彼此|互相|串联|互联|共用|搭配|组合|"
    r"相比|比较|比这|哪个更|哪款更|基于此|在此基础|如果可以|也可以吗|^也|它|这台|这个|同一|"
    r"与之|与其|前一台|后一台|对方|^其[也能可]"
)


def split_questions(question):
    """返回按选品顺序排列的完整分句。只作识别，任一分句不确定时保留原路径。"""
    if (type(question) is not str or len(question)>300 or not question.isprintable()
            or not _TWO.fullmatch(question) or private_agent_text(question)
            or clause_policy._COMMAND.search(_normalize(question))):
        return None
    parts = precision_review._parts(question, 2)
    if not parts:
        return None
    texts = tuple(text.strip() for text in parts)
    for text in texts:
        normalized = _normalize(text)
        if (not 4 <= len(text) <= 80 or not re.search(r"[\u4e00-\u9fffA-Za-z]", normalized)
                or _LINKED.search(normalized) or private_agent_text(text)):
            return None
    return texts


def bind(intent, plan, limit):
    """无论是否替换，都先验证原计划。保留原模型对工具和依赖的选择。"""
    validate_plan(plan, intent, limit)
    if (len(intent.items)!=2 or len(intent.goals)!=2 or intent.conditions
            or any(step.tool!="embedding" or step.after for step in plan.steps)
            or any(g.condition for g in intent.goals)):
        return intent
    parts = split_questions(intent.question)
    if not parts:
        return intent
    # 明示型号可能是对当前选品的纠正，也可能在引用另一款，不将其解释为本槽参数。
    normalized = _normalize(intent.question).casefold()
    # USB 版本名中的 Gen 2 和机型代际标记可能同形。
    identifiers = re.sub(r"usb(?:-[ac])?[0-9]+(?:\.[0-9]+)?gen[0-9]+", " ", normalized)
    for item in intent.items:
        codes = re.findall(r"[a-z][a-z0-9_-]{3,}", item.casefold())
        if (_normalize(item).casefold() in normalized or
                any(re.search(r"\d", code) and code in identifiers for code in codes)):
            return intent
    goals = []
    for slot, (item,goal,text) in enumerate(zip(intent.items,intent.goals,parts,strict=True),1):
        if item!=goal.item or goal.key!=f"g{slot}":
            raise ValueError("inconsistent_slot")
        goals.append(Goal(key=goal.key, item=item, attribute="手册 "+text))
    updated = intent.model_copy(update={"goals":tuple(goals)})
    validate_plan(plan, updated, limit)
    return updated


class IndividualGraph(LiveGraph):
    def _dynamic(self, state):
        patch = super()._dynamic(state)
        intent, plan = _load(Intent,patch["intent"]), _load(Plan,patch["plan"])
        updated = bind(intent,plan,self.run.remaining)
        if updated is not intent:
            self._check_actions(plan,updated,1)
            patch["intent"] = updated.model_dump(mode="json")
        return patch


def query(service, items, question, *, progress=lambda _:None, cancelled=None, observer=None, audit=None):
    """独立受控入口。其他问法沿用原有澄清、权限、预算和复核流程。"""
    if type(items) not in (list,tuple) or len(items)!=2 or not split_questions(question):
        return precision_review.query(service,items,question,progress=progress,cancelled=cancelled,
                                      observer=observer,audit=audit)
    if audit is not None and (type(audit) is not list or audit):
        raise ValueError("invalid_audit")
    intent = prepare(service, items, question, progress)
    if isinstance(intent, dict):
        return intent
    run = LiveRun(service,cancelled)
    budget = Budget(limit=12)
    run.bind_model_budget(budget)
    model = StructuredModel(service.client,budget=budget,reply=1024,check=run.check)
    graph = IndividualGraph(run,model,question,None,progress)
    evidence = precision_review.PrecisionEvidence(graph,service.confirm)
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
