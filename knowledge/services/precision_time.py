"""只判断同一动作的时长界限。不会从时长合格推断动作成功。"""
import operator
import re

from . import constraint_values as units


_ACTION = r"(待机|等待|采样|检测|测量|充电|放电|录音|录像|播放|运行|休眠|传输|扫描|采集)"
_NUMBER = r"(?:[0-9]{1,9}(?:\.[0-9]{1,6})?|[零一二两三四五六七八九十]{1,3})"
_UNIT = r"(?:毫秒|秒钟?|分钟|小时|ms|s|min|h)"
_SCALAR = re.compile(fr"({_NUMBER})({_UNIT})")
_HALF = re.compile(fr"(?:半(秒钟?|分钟|小时)|({_NUMBER})(分半钟?|秒半|个半小时))")
_LOWER = "|".join(units._SIGNS[op] for op in (operator.ge, operator.gt))
_UPPER = "|".join(units._SIGNS[op] for op in (operator.le, operator.lt))
_LOWER_Q = r"够长吗|够不够|够吗|(?:能否?|是否)?达到(?:规定的)?最短时间吗?|是否满足时长下限"
_UPPER_Q = r"是不是太久了|是否满足时长上限|会不会超过上限|有没有超出时限|是否超时|超时了吗"
_BOTH_Q = r"(?:是否)?(?:合规|符合规定|符合要求|满足要求|满足时长要求|在规定内)吗?"
_QUERY = re.compile(fr"(?:请问)?(连续|每次|每段)?{_ACTION}(.{{1,24}}?)({_BOTH_Q}|{_LOWER_Q}|{_UPPER_Q})[?。]?")
_LINE = re.compile(fr"(连续|每次|每段)?{_ACTION}(?:时间|时长)?(?:必须|须)?(.{{1,54}}?)[。.]?")
_BOUND = re.compile(fr"({_LOWER}|{_UPPER})(?:为|是)?([^.].{{0,23}})")
_RANGE = re.compile(r"(?:范围)?(?:为|是)?(.{1,24}?)(?:至|到|-|~)(.{1,24})")


def _text(raw):
    if type(raw) is not str or len(raw) > 160 or re.search(
        r"(?<=[A-Za-z0-9.])\s+(?=[0-9.])|(?<=[A-Za-z])\s+(?=[A-Za-z])", raw
    ) or any(c.isdigit() and c not in "0123456789０１２３４５６７８９" for c in raw):
        return ""
    return units._normalize(raw)


def _number(raw):
    if raw.isascii():
        return raw if re.fullmatch(r"(?:0|[1-9][0-9]{0,8})(?:\.[0-9]{1,6})?", raw) else ""
    return str(units._COUNTS.get(raw, ""))


def _scalar(raw):
    match = _SCALAR.fullmatch(raw)
    if match:
        value = _number(match[1])
        return value + match[2] if value else ""
    half = _HALF.fullmatch(raw)
    if not half:
        return ""
    if half[1]:
        return "0.5" + half[1]
    value = _number(half[2])
    if not value or "." in value or value == "0":
        return ""
    return value + ".5" + {"分": "分钟", "秒": "秒", "个": "小时"}[half[3][0]]


def asks_limit(question):
    """识别明确在问是否达标的问句。仅有时长数字不能作出达标判断。"""
    return _QUERY.fullmatch(units._normalize(question)) is not None


def duration(question, statement):
    """True/False 只表示范围是否满足。没有唯一可比条件时返回 None。"""
    q = _QUERY.fullmatch(_text(question))
    line = _LINE.fullmatch(_text(statement))
    if not q or not line or q[2] != line[2]:
        return None
    if (q[1] and q[1] != line[1]) or (line[1] == "连续" and q[1] != line[1]):
        return None
    value = _scalar(q[3])
    if not value:
        return None
    limit = _BOUND.fullmatch(line[3])
    if limit:
        if ((re.fullmatch(_LOWER_Q, q[4]) and not re.fullmatch(_LOWER, limit[1]))
                or (re.fullmatch(_UPPER_Q, q[4]) and not re.fullmatch(_UPPER, limit[1]))):
            return None
        bound = _scalar(limit[2])
        return units.compare(value, limit[1] + bound) if bound else None
    interval = _RANGE.fullmatch(line[3])
    if not interval or not re.fullmatch(_BOTH_Q, q[4]):
        return None
    lower, upper = map(_scalar, interval.groups())
    if not lower and (num := _number(interval[1])) and (unit := _SCALAR.fullmatch(interval[2])):
        lower = num + unit[2]
    return units.compare(value, lower + "至" + upper) if lower and upper else None
