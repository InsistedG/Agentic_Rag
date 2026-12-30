"""内部独立问句的保守入口。首批算法仅作为冻结对照，不注册公开路由。"""
import re

from knowledge.processor.query_process.agent.planning import validate_plan
from . import individual_query as frozen, precision_review
from .constraint_values import _normalize


# “应该”和“该怎么”是询问动作，“该输出”“该端口”则不能确定属于本款。
_REFERENCE = re.compile(
    r"(?<!应)该(?!怎么|怎样|如何)|此|其(?!他|余|实)|这|那|所述|前述|以上|刚才|"
    r"前面|上面|前一|上一|上款|前款|后款|同类|同一|与之|由之"
)


def split_questions(question):
    parts = frozen.split_questions(question)
    if not parts or any(_REFERENCE.search(_normalize(text)) for text in parts):
        return None
    return parts


def bind(intent, plan, limit):
    if not split_questions(intent.question):
        validate_plan(plan,intent,limit)
        return intent
    return frozen.bind(intent,plan,limit)


def query(service, items, question, *, progress=lambda _:None, cancelled=None, observer=None, audit=None):
    run = frozen.query if split_questions(question) else precision_review.query
    return run(service,items,question,progress=progress,cancelled=cancelled,observer=observer,audit=audit)
