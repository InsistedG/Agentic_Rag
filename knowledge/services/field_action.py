"""只调整能定位到同一个谓词的单句动作。保持模型、初选反证和原文可追溯。"""
import re

from . import clause_limits as limits, clause_policy as policy, constraint_values as units
from .constraint_rules import Judgment


# 未识别的问法只能经窄语法恢复。含另一动作、例外和“是否安全”等承诺的提问不在其内。
_DIAL = fr"(?:在|用|使用)?({units._NUMBER}(?:mA|A|mV|V|毫安|安培|伏特|毫伏))(?:档|挡)"
_ACT = r"(检测|测量|运行|录音|录像|播放|充电|放电|传输|采样|采集|等待|待机|扫描|休眠)"
_DURATION = fr"{units._NUMBER}(?:秒钟?|分钟|毫秒|小时|ms|min|s|h)"
_REQUEST = re.compile(fr"(?:请问)?(?:{_DIAL},?)?(?:持续|连续)?{_ACT}({_DURATION})"
                      r"(?:合规吗|合不合规|是否合规|达不达标|在规定内吗|符合规定吗|"
                      r"这样算超时吗|有没有超出时限|是否满足时长要求)[?。]?")
_STATEMENT = re.compile(fr"(?:{_DIAL},?)?(?:每次|每段|连续)?{_ACT}(?:时间|时长)?(.+?)[。]?")
_EXTENSION = re.compile(r"保证|肯定|安全|充满|损坏|危险|一定|必然|成功|无论|任何(?:情况|条件)|即使|"
                        r"不用|不戴|不插|不接|跳过|绕过|此外|无需|免于|之?后|还(?:能|可)|并且|同时开启|"
                        r"录制成功|完成|触发|生效|省略|(?:以上|以下|左右|以内|之外)[^?]*[吗?]")


def _duration(q,t):
    ask = _REQUEST.fullmatch(q)
    statement = _STATEMENT.fullmatch(t)
    if not ask or not statement or ask[2]!=statement[2]:
        return None
    if bool(ask[1])!=bool(statement[1]):
        return None
    if ask[1] and (not units._scalar(ask[1]) or units._scalar(ask[1])!=units._scalar(statement[1])):
        return None
    result = units.compare(ask[3],statement[3])
    if result is not None and limits.compare_action(q,t)==("within" if result else "beyond"):
        return result
    return None


_ALL = r"(?:所有|全部|每一?[款个种台]?)("+policy._FAMILY+r")"
_FEATURE = r"([\w-]{2,24}?)"
_ALL_ASK = re.compile(r"(?:请问)?(?:是否)?"+_ALL+r"(?:是否)?(?:均|都)?(?:支持|能(?:够)?使用|可以使用)"+_FEATURE+r"吗?[?。]?")
_PART_LINE = re.compile(r"(?:仅|只有|仅有)(?:部分|少数)("+policy._FAMILY+r")支持"+_FEATURE+r"。?")
_ALL_LINE = re.compile(_ALL+r"(?:均|都)?(?:支持|可以使用)"+_FEATURE+r"。?")
_KEY = r"(短按|长按|点按)([\w+\-]{1,8}?(?:按键|按钮|键))"
_KEY_ASK = re.compile(r"(?:请问)?"+_KEY+r"(?:能否|能不能|是否可以|可以|能|可否)"+_FEATURE+r"吗?[?。]?")
_KEY_LINE = re.compile(_KEY+r"(可以|允许|不能|禁止|不允许|不得)"+_FEATURE+r"。?")
_COMPLEX = re.compile(r"或|并|同时|以及|但是|无须|无需|不用|保证|肯定|例外|不|当|如果|可能|需要|再|然后|其他|才|若|必须")


def _same_family(q,t,pattern):
    asked = _ALL_ASK.fullmatch(q)
    stated = pattern.fullmatch(t)
    return bool(asked and stated and asked.groups()==stated.groups() and not _COMPLEX.search(asked[2]))


def _same_button(q,t):
    asked = _KEY_ASK.fullmatch(q)
    if not asked or _COMPLEX.search(asked[3]):
        return False
    # 区分按法、具体键名与操作对象。短按与点按不相互替换，也不算两个互斥分支。
    selected = False
    seen = set()
    for piece in re.split("[,;]",t):
        statement = _KEY_LINE.fullmatch(piece)
        if not statement or statement[2]!=asked[2] or _COMPLEX.search(statement[4]):
            return False
        mode = "长" if statement[1]=="长按" else "短"
        if mode in seen:
            return False
        seen.add(mode)
        if statement[1]==asked[1]:
            selected = statement[3] in ("可以","允许") and statement[4]==asked[3]
    return selected


def _adjust(q,t,model,rule):
    if rule.rule in ("within","beyond") and limits._TIME.search(q) and _EXTENSION.search(q):
        return Judgment("unknown","extra_claim")
    if rule.rule=="ambiguous" and model in ("fact","allow","block"):
        inside = _duration(q,t)
        if inside is False:
            return Judgment("refutes","exact_limit")
        if inside and model!="block":
            return Judgment("supports","exact_limit")
    if policy._WHOLE.search(q) and rule.rule in ("permission","topic"):
        # “扫描”等短谓词可能没有额外宾语。完整匹配量词、对象和谓词才可补足。
        if model in ("allow","fact","block") and _same_family(q,t,_PART_LINE):
            return Judgment("refutes","limited_family")
        if model in ("allow","fact") and _same_family(q,t,_ALL_LINE):
            return Judgment("supports","same_family")
        return Judgment("unknown","scope_mismatch")
    if rule.rule=="permission" and model in ("allow","fact") and limits._PRESS.search(q):
        if _same_button(q,t):
            return Judgment("supports","same_button")
        return Judgment("unknown","button_mismatch")
    return None


def adjustment(question,text,model,rule):
    q,t = units._normalize(question),units._normalize(text)
    if not q or policy._COMMAND.search(q) or not policy.trusted(text):
        return Judgment("unknown","untrusted")
    return _adjust(q,t,model,rule)
