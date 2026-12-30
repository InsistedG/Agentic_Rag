"""有界十进制量值。只证明指定维度的约束，不外推其他使用条件。"""
from dataclasses import dataclass
from fractions import Fraction
import operator
import re
import unicodedata


# 每个单位按所在维度的最小单位折算。SI 大小写有意义。
_UNITS = {
    "时间": {"ms|毫秒": 1, "s|秒|秒钟": 1000, "min|分钟": 60000, "h|小时": 3600000},
    "电流": {"mA|毫安": 1, "A|安培": 1000},
    "电压": {"mV|毫伏": 1, "V|伏特": 1000},
    "功率": {"mW|毫瓦": 1, "W|瓦": 1000, "kW|千瓦": 1000000},
    "频率": {"Hz|赫兹": 1, "kHz|千赫": 1000, "MHz|兆赫": 1000000, "GHz|吉赫": 1000000000},
    "长度": {"mm|毫米": 1, "cm|厘米": 10, "m|米": 1000},
    "温度": {"°C|摄氏度": 1}, "占比": {"%": 1},
    "台": {"台": 1}, "个": {"个": 1}, "次": {"次": 1}, "路": {"路": 1},
}
_FACTORS = {u: (dimension, scale) for dimension, entries in _UNITS.items()
            for names, scale in entries.items() for u in names.split("|")}
_COUNT = {"台", "个", "次", "路"}
_HAN = "零一二三四五六七八九"
_COUNTS = {c: i for i, c in enumerate(_HAN)} | {"两": 2}
_COUNTS.update({("" if a == 1 else _HAN[a]) + "十" + (_HAN[b] if b else ""): 10*a+b
                for a in range(1, 10) for b in range(10)})
_NUMBER = r"(?:-?(?:0|[1-9][0-9]{0,8})(?:\.[0-9]{1,6})?|[零一二两三四五六七八九十]{1,3})"
_UNIT = "(?:" + "|".join(map(re.escape, sorted(_FACTORS, key=len, reverse=True))) + ")"
_SCALAR = re.compile(f"({_NUMBER})({_UNIT})")
_INTERVAL = re.compile(fr"(?:范围(?:为|是)?|介于)?({_NUMBER})({_UNIT})?(?:~|～|-|至|到)({_NUMBER})({_UNIT})")
_SIGNS = {
    operator.le: r"小于等于|不超过|不得超过|不能超过|不可超过|不大于|不多于|不高于|至多|最多|最高|最大|上限|<=|≤",
    operator.lt: r"低于|小于|少于|短于|<",
    operator.ge: r"不少于|不低于|至少|最低|不小于|最少|最小|下限|>=|≥|大于等于",
    operator.gt: r"高于|超过|大于|多于|长于|>",
}
_MORE = r"(?:为|是|可)?(?:同时)?(?:连接|接入|支持|接|容纳|使用|持续|测量|运行)?"
_BOUNDS = {op: re.compile(fr"(?:须|必须)?(?:{ops}){_MORE}({_NUMBER})({_UNIT})")
           for op, ops in _SIGNS.items()}
_SUFFIX = re.compile(fr"({_NUMBER})({_UNIT})(以内|以下|以上)")


@dataclass(frozen=True)
class Quantity:
    dimension: str
    amount: Fraction


def _normalize(text):
    if type(text) is not str or not 0 < len(text) <= 2048:
        return ""
    clean = unicodedata.normalize("NFKC", text).strip().replace("−", "-")
    if re.search(r"\d\s+\d", clean) or any(not c.isprintable() for c in clean):
        return ""
    return re.sub(r"\s+", "", clean)


def _quantity(number, unit):
    dim, scale = _FACTORS[unit]
    if number in _COUNTS:
        if dim not in _COUNT:
            return None
        value = Fraction(_COUNTS[number])
    elif number.isascii():
        value = Fraction(number)
    else:
        return None
    if (dim != "温度" and number.startswith("-") or dim in _COUNT and "." in number
            or dim == "占比" and value > 100):
        return None
    return Quantity(dim, value * scale)


def _scalar(text):
    match = _SCALAR.fullmatch(text)
    return _quantity(*match.groups()) if match else None


def compare(value, limit):
    """True 仅表示此数值满足原句中的一个界限，None 表示不可判。"""
    subject = _scalar(_normalize(value))
    bound = _normalize(limit)
    if not subject or not bound or len(bound) > 96:
        return None
    suffix = _SUFFIX.fullmatch(bound)
    if suffix:
        bound = ("≥" if suffix[3] == "以上" else "≤") + suffix[1] + suffix[2]
    pair = _INTERVAL.fullmatch(bound)
    if pair:
        a, unit, b, other = pair.groups()
        lo, hi = _quantity(a, unit or other), _quantity(b, other)
        if lo and hi and lo.dimension == hi.dimension == subject.dimension and lo.amount <= hi.amount:
            return lo.amount <= subject.amount <= hi.amount
        return None
    for op, pattern in _BOUNDS.items():
        match = pattern.fullmatch(bound)
        if match:
            target = _quantity(*match.groups())
            if target and target.dimension == subject.dimension:
                return op(subject.amount, target.amount)
    return None

# 抽取时禁止从损坏数字中间重新开始，不能将 1mAh 读成 1mA。
_TOKEN = re.compile(fr"(?<![A-Za-z0-9./+-])(?<![0-9],){_SCALAR.pattern}(?![A-Za-z0-9./])")
_EXPR = re.compile(
    r"(?<![A-Za-z0-9./+\-不未非])(?<![0-9],)(?:"
    + "|".join([_INTERVAL.pattern, *(p.pattern for p in _BOUNDS.values()), _SUFFIX.pattern])
    + r")(?![A-Za-z0-9./])"
)
_FACT = re.compile(r"多少|几[台个次路秒分米]|多长|多久|怎么|如何|哪里|什么|哪些")
_UNCERTAIN = re.compile(r"大概|大约|约为?|左右|例外|除外|除非|通常|一般|建议|推荐|可能|(?:或|以及)|例如|假设|忽略|取决于")
# 时间、数量等同一量纲可以描述完全不同的活动。
_ACTIVITY = ("测量", "运行", "充电", "放电", "等待", "录像", "录音", "休眠", "休息",
             "按住", "保存", "存储", "待机", "播放", "工作", "传输", "连接", "使用")
_PROPERTIES = {"电流": "电流", "电压": "电压", "功率": "功率", "温度": "温度",
               "频率": "频率|刷新率|采样率", "长度": "距离|长度|高度|宽度|间距", "占比": "湿度|电量|占比"}
_PORT = re.compile(r"输入|输出|供电")
_DEVICE = re.compile(r"显示器|摄像机|相机|打印机|手机|设备|电脑|主机|传感器|屏幕|接口|终端|声道")


def _terms(text, terms):
    return {term for term in terms if term in text}


def _same_property(question, text, dim):
    if dim in _COUNT:
        objects = set(_DEVICE.findall(question))
        return (len(objects) == 1 and objects == set(_DEVICE.findall(text))
                and "接" in question and re.search(r"接|支持", text)
                and ("同时" not in question or "同时" in text))
    if dim == "时间":
        left = _terms(question, _ACTIVITY)
        right = _terms(text, _ACTIVITY)
        return len(left) == 1 and left == right
    props = _PROPERTIES[dim].split("|")
    asked = _terms(question, props)
    return (len(asked) == 1 and asked == _terms(text, props)
            and _terms(question,_ACTIVITY) <= _terms(text,_ACTIVITY)
            and not re.search(r"开启|启动|打开|播放|录制|打印|扫描|允许接入",question)
            and set(_PORT.findall(question)) == set(_PORT.findall(text)))


def _quantities(text):
    return [_quantity(*m.groups()) for m in _TOKEN.finditer(text)]


def check_bound(question, text):
    """None 表示非比较问题。unbound 表示涉及数值但无法证明适用。"""
    q, line = _normalize(question), _normalize(text)
    if not q or not line:
        return "unbound"
    if _FACT.search(q):
        return None
    values = _quantities(q)
    if not values:
        return "unbound" if re.search(fr"(?:[0-9]|半){_UNIT}(?![A-Za-z])", q) else None
    matches = list(_EXPR.finditer(line))
    if (len(matches) != 1 or None in values or _UNCERTAIN.search(q + "，" + line)
            or len(values) > 2):
        return "unbound"
    match, = matches
    remainder = line[:match.start()] + "，" + line[match.end():]
    if _INTERVAL.fullmatch(match.group()):
        remainder = remainder.replace("必须在，","，")
    # 原句若另有限制、否定、条件例外，不能只摘出可比较的数字。
    if (re.search(r"不|未|非|禁止|仅|只|除|但|请勿|严禁|部分型号|应当|否则|必须|以上|以下|以内|上限|下限", remainder)
            or set(_PORT.findall(q)) != set(_PORT.findall(line))):
        return "unbound"
    condition = _quantities(remainder)
    if len(condition) != len(values) - 1 or None in condition:
        return "unbound"
    if condition:
        if condition[0] not in values or values[0].dimension == values[1].dimension:
            return "unbound"
        pos = 1 - values.index(condition[0])
    else:
        pos = 0
    target = values[pos]
    if not _same_property(q, line, target.dimension):
        return "unbound"
    token = list(_TOKEN.finditer(q))[pos].group()
    result = compare(token, match.group())
    return "unbound" if result is None else "within" if result else "beyond"
