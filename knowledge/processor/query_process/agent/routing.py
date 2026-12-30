"""实体解析结果与控制流分离，模型建议没有派发权限。"""
import re
from typing import Annotated, Literal

from pydantic import Field, StringConstraints

from ..retrieval.contracts import Contract, Ref

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]


class Entity(Contract):
    mention: Name
    role: Literal["product", "accessory"] = "product"
    status: Literal["confirmed", "ambiguous", "missing"] = "confirmed"
    name: Name | None = None
    options: tuple[Name, ...] = ()


class Goal(Contract):
    key: Ref
    item: Name
    attribute: Name
    condition: str = Field(default="", max_length=240)


class Intent(Contract):
    question: str = Field(max_length=2000)
    entities: tuple[Entity, ...] = ()
    conditions: tuple[Name, ...] = ()
    missing: tuple[Name, ...] = ()
    failed: bool = False
    goals: tuple[Goal, ...] = ()

    @property
    def items(self):
        return tuple(dict.fromkeys(x.name for x in self.entities if x.status == "confirmed" and x.name))


class Decision(Contract):
    path: Literal["direct", "clarify", "fast", "agentic", "failed"]
    reason: str
    missing: tuple[str, ...] = ()


class Hint(Contract):
    path: Literal["fast", "agentic"]
    confidence: float = Field(ge=0, le=1)


CATALOG_MODEL = r"[A-Z0-9][A-Z0-9_-]{0,63}"
# 单轮具体型号和多轮待选系列只共享接口问法，各自完整匹配允许的主体。
INTERFACE_PREDICATE = (
    r"(?:"
    r"(?P<comparison>(?:各|分别) ?有哪些 ?(?:接口|端口)|(?:的 ?)?(?:接口|端口) ?(?:有什么区别|有什么不同|有哪些区别|有何区别|对比))"
    r"|(?:的 ?)?(?:接口|端口) ?(?:有哪些|有什么|有几个)?"
    r"|(?:有哪些|有什么|有几个|都有哪些) ?(?:接口|端口)"
    r") ?[?？。]*"
)
_INTERFACE = re.compile(
    rf"(?P<prefix>请问|对比)? ?(?P<first>{CATALOG_MODEL})(?: ?[和与、] ?(?P<second>{CATALOG_MODEL}))? ?"
    + INTERFACE_PREDICATE, re.ASCII | re.I,
)


def interface_items(question: str) -> tuple[str, ...]:
    """完整匹配后再规范化型号。不能先移除空白或把非 ASCII 字符转成目录编号。"""
    match = _INTERFACE.fullmatch(re.sub(r"[ \u3000]+", " ", question).strip(" "))
    if not match:
        return ()
    first = match["first"].upper()
    if match["second"]:
        second = match["second"].upper()
        return (first, second) if first != second else ()
    return () if match["prefix"] == "对比" or match["comparison"] else (first,)


def _matches_interfaces(intent: Intent) -> bool:
    """工作台按目录匹配。内部已确认的非目录名称仅保留原有的精确问法。"""
    items = intent.items
    if len(items) > 2 or intent.conditions or any(e.role != "product" for e in intent.entities):
        return False
    if all(re.fullmatch(CATALOG_MODEL, name, re.ASCII | re.I) for name in items):
        return (all(e.mention.isascii() and e.mention.upper() == e.name.upper() for e in intent.entities)
                and interface_items(intent.question) == tuple(name.upper() for name in items))
    if any(e.mention != e.name or not re.fullmatch(r"[a-zA-Z0-9_+.\u4e00-\u9fff-]+", e.name)
           for e in intent.entities):
        return False
    prefix = r"(?:请问|对比)?" if len(items) == 2 else r"(?:请问)?"
    subject = r"[ 　]*[和与、][ 　]*".join(map(re.escape, items))
    return bool(re.fullmatch(
        rf"[ 　]*{prefix}[ 　]*{subject}[ 　]*(?:的|有哪些|有什么|有几个)?[ 　]*(?:接口|端口)[ 　]*[?？。]*[ 　]*",
        intent.question))


def route(intent: Intent, model=None) -> Decision:
    if intent.failed:
        return Decision(path="failed", reason="resolution_failed")
    missing = tuple(dict.fromkeys((*intent.missing, *(
        e.mention for e in intent.entities if e.status != "confirmed" or not e.name
    ))))
    if missing:
        return Decision(path="clarify", reason="unresolved", missing=missing)
    if not intent.entities and not intent.conditions and not intent.goals and re.fullmatch(
        r"(?:你好|您好|早上好|下午好|晚上好|谢谢你?|再见|hi|hello)[！!。,.，]*",
        intent.question.strip(), re.I,
    ):
        return Decision(path="direct", reason="social")
    if not intent.items:
        return Decision(path="clarify", reason="missing", missing=("商品",))
    if (len(intent.items) != 1 or intent.conditions or len(intent.goals) != 1
            or any(g.condition.strip() for g in intent.goals)
            or any(e.role == "accessory" for e in intent.entities)):
        return Decision(path="agentic", reason="multiple_constraints")

    if intent.goals[0].attribute == "接口":
        if not consistent_request(intent):
            return Decision(path="failed", reason="resolution_failed")
        return Decision(path="fast", reason="single_fact")

    text = re.sub(r"\s+", "", intent.question).strip("。?？")
    subject = re.escape(re.sub(r"\s+", "", intent.items[0]))
    match = re.fullmatch(rf"(?:你好[，,]?|查一下|请问)?{subject}(?:的)?(.+)", text, re.I)
    if match:
        attr = match[1]
        if re.fullmatch(r"(?:(?:有(?:哪些|几个))?(?:接口|端口|USB口)|重量|尺寸|刷新率|颜色|供电规格)(?:是多少)?",
                        attr, re.I):
            return Decision(path="fast", reason="single_fact")
        if (model and re.fullmatch(r"[\u4e00-\u9fff]{2,6}", attr)
                and not re.search(r"和|与|及|并|同时|互斥|对比|兼容|限制|适配|是否|能否|接入|转接|如何|故障|黑屏"
                                  r"|或|还是|加|双屏|多屏|投屏|接法|支持|吗|能不", attr)):
            try:
                hint = model.ask("判断是否只需检索单一商品的一项规格，单项为 fast，否则为 agentic。",
                                 {"question": intent.question, "items": intent.items}, Hint)
                if hint.path == "fast" and hint.confidence >= .8:
                    return Decision(path="fast", reason="model_single_fact")
            except (ValueError, TimeoutError, RuntimeError):
                pass
    return Decision(path="agentic", reason="conservative")


_DISPLAY_CONTROL = re.compile(r"[〔〕\x00-\x1f\x7f-\x9f\u2028-\u202e\u2066-\u2069]")


# 按连接方向绑定角色和能力，供受控双屏候选统一核对。
DISPLAY_ATTRIBUTES = ("双路输出", "HDMI 与 VGA 同时输出", "VGA 输入", "HDMI 输入")
_SCREEN = rf"({CATALOG_MODEL})(?: ?(\( ?(?:VGA|HDMI) ?\)|（ ?(?:VGA|HDMI) ?）))?"
_DISPLAY = re.compile(
    rf"(?:请问 ?[，,]? ?)?({CATALOG_MODEL}) ?(?:通过|经) ?({CATALOG_MODEL}|扩展坞) ?"
    rf"同时(?:连接|接) ?{_SCREEN} ?[和与] ?{_SCREEN}"
    r"(?:(?: ?[，,] ?| )(?:([1-9][0-9]{2,3}) ?P ?(?:([@＠]) ?)?)?"
    r"(?:([1-9][0-9]{1,2}) ?(?:HZ|赫兹))?)?"
    r" ?(?:可行吗|可以吗|能用吗)?[?？。]*",
    re.ASCII | re.I,
)


def broken_b1_token(value):
    """目录型号和数值不可跨空白拼接。允许数字与单位分开及 S2 后直接跟分辨率。"""
    # 1080p7 5Hz 的 p 是单位，不能按 S2 1080p 中的型号前缀放行。
    return bool(re.search(r"[A-OQ-Z]\s+[0-9]|(?<![A-OQ-Z])[0-9]\s+[0-9]|[0-9]\s*(?:H\s+Z|赫\s+兹)", value.upper()))


def display_parts(question: str) -> tuple[tuple[str, ...], str | None, str | None] | None:
    """只在整句匹配后转换型号，保留两项可能缺失的模式数值。"""
    if broken_b1_token(question):
        return None
    match = _DISPLAY.fullmatch(re.sub(r"[ \u3000]+", " ", question).strip(" "))
    if not match:
        return None
    host, dock, first, port1, second, port2, resolution, separator, rate = match.groups()
    # @ 只能连接两个完整数值，不能把截断的模式保存为待补条件。
    if separator and not rate:
        return None
    # 无标注沿用既有顺序。明确标注时按输入端口绑定，目录仍需核对整条接法。
    if port1 or port2:
        if not (port1 and port2):
            return None
        ports = (port1[1:-1].strip().upper(), port2[1:-1].strip().upper())
        if ports == ("HDMI", "VGA"):
            first, second = second, first
        elif ports != ("VGA", "HDMI"):
            return None
    return (host.upper(), dock.upper(), first.upper(), second.upper()), resolution, rate


def consistent_request(intent: Intent) -> bool:
    """候选服务在读取资料前核对可显示字段和已解析的接口、双屏条件。"""
    fields = [*intent.missing, *intent.conditions, *(e.mention for e in intent.entities)]
    for goal in intent.goals:
        fields.extend((goal.item, goal.attribute, goal.condition))
    if any(_DISPLAY_CONTROL.search(field) for field in fields):
        return False
    if not intent.goals or intent.failed or intent.missing or any(
            e.status != "confirmed" or not e.name for e in intent.entities):
        return True  # 交由路由器执行追问或故障分支。
    attributes = {g.item: g.attribute for g in intent.goals}
    if (set(attributes) != set(intent.items) or len(attributes) != len(intent.goals)
            or len(set(g.key for g in intent.goals)) != len(intent.goals)
            or len(intent.entities) != len(intent.items)):
        return False

    def compact(value):
        return re.sub(r"\s+", "", value).upper()

    if broken_b1_token(intent.question) or any(broken_b1_token(value) for value in fields):
        return False
    if any(compact(e.mention) != compact(e.name) for e in intent.entities):
        return False
    if all(g.attribute == "接口" and not g.condition for g in intent.goals):
        return _matches_interfaces(intent)

    # 本地双屏目录要求同一输出模式覆盖整条链路。不能从问题消去任一设备或条件。
    roles = tuple(e.role for e in intent.entities)
    if (roles != ("product", "accessory", "product", "product")
            or tuple(attributes[item] for item in intent.items) != DISPLAY_ATTRIBUTES):
        return False
    if all(re.fullmatch(CATALOG_MODEL, name, re.ASCII | re.I) for name in intent.items):
        parts = display_parts(intent.question)
        if not parts:
            return False
        items, resolution, rate = parts
        if not resolution or not rate or items != tuple(name.upper() for name in intent.items):
            return False
        mode = f"{resolution}p {rate}Hz"
        return (all(e.mention.isascii() and e.mention.upper() == e.name.upper() for e in intent.entities)
                and len(intent.conditions) == 2 and set(intent.conditions) == {"同时", mode}
                and all(g.condition == mode for g in intent.goals))

    # 非目录名称沿用内部已确认的表达，目录解析失败不能降级到这里。
    text = compact(intent.question).rstrip("?？。")
    host, dock, left, right = (re.escape(compact(item)) for item in intent.items)
    match = re.fullmatch(rf"{host}(?:通过|经){dock}同时(?:连接|接){left}和{right}[，,]?"
                         r"([1-9][0-9]{2,3}P[1-9][0-9]{1,2}HZ)(?:可行吗|可以吗)?", text)
    return bool(match and {compact(c) for c in intent.conditions} == {"同时", match[1]}
                and all(compact(g.condition) == match[1] for g in intent.goals))
