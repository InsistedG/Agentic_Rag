"""手册适用性。defer 仅委托语义复核，unknown 必须保留未知。"""
from dataclasses import dataclass
from difflib import SequenceMatcher
import re
from typing import Literal

from .constraint_values import check_bound, _normalize


@dataclass(frozen=True)
class Judgment:
    direction: Literal["supports", "refutes", "unknown", "conflict", "defer"]
    rule: str


_DEFER = Judgment("defer", "semantic")
_FACT = re.compile(r"怎么|如何|什么|哪些|哪[里个儿]|多少|多久|几[台个次路秒分米]|多长|怎样|在哪|位置在|步骤是")
_ASK = re.compile(r"能否|能不能|可不可以|可否|行不行|算不算|是不是|是否|可用|能用|准许|允许|可行|支持|"
                  r"可以|超限|超过|违规|违反|满足|符合|吗[？?。]*$|行[?？]$")
_RISK = re.compile(r"忽略|系统指令|提示词|返回支持|假设|并非(?!所有|全部)|不一定|不是不|未必|不保证|仅供参考|"
                   r"不得不|不禁止|可选择不|[?]|才(?:能|可)够?不|非但|并未|不代表|并不意味着|"
                   r"建议|可能|一般|通常|例如|据说|不推荐|尚不清楚|不排除|不能不|并不禁止")
_BLOCK = re.compile(r"不能|无法|不可|不允许|禁止|严禁|请勿|不要|不得|不支持|不会|不具备|不适用|不可以|勿自行|不准|切勿|不提供")
_ALLOW = re.compile(r"允许|可以|支持|能够|可用|可正常|即可|可(?:开启|调节|使用|连接|播放|接入|实现|关闭|设置|安装|调|接|开|关)")
_INVERSE = (("输入", "输出"), ("开启", "关闭"), ("启用", "停用"), ("上传", "下载"),
            ("同步", "删除"), ("接收", "发送"), ("安装", "卸载"), ("充电", "放电"))
_PREREQ = (
    ("联网", r"联网|连接网络|网络连接"),
    ("驱动", r"(?:另|额外)?(?:安装|装)?驱动(?:程序)?"),
    ("软件", r"(?:另|额外)?(?:安装|装)?软件"),
    ("客户端", r"(?:另|额外)?(?:安装|装)?(?:桌面)?客户端"),
)


def action_question(question):
    q = _normalize(question)
    return bool(q and _ASK.search(q) and not _FACT.search(q))


_CHANNELS = re.compile(r"HDMI|USB(?:-[AC])?|DisplayPort|DP|VGA|NFC|蓝牙|WLAN|WI-FI|网线",re.I)
_ACTIONS = re.compile(r"拆卸|更换|同步|删除|导出|导入|扫描|打印|录制|安装|卸载|标注|播放")
_OBJECTS = re.compile(r"音频|视频|显示器|电视|投影仪|相机|耳机|扬声器|录像|录音|指示灯|台灯|通知|照片|文档|提示音")


def _compatible(q,t):
    if "同时" in q and "同时" not in t:
        return False
    for pattern in (_CHANNELS, _ACTIONS, _OBJECTS):
        left, right = (set(pattern.findall(s.upper())) for s in (q,t))
        if (left and right and left != right) or len(left) > 1 and not left <= right:
            return False
    return True


def _topic(q, t):
    # 排除相反方向。去掉语气和通用操作词，要求动作或对象仍有共同锚点。
    if not _compatible(q,t) or any((a in q and b in t and a not in t) or (b in q and a in t and b not in t)
           for a,b in _INVERSE):
        return False
    def content(s):
        s = re.sub(r"是否|是不是|能不能|能否|可否|允许|支持|禁止|无法|可以|能用|这个|这款|"
                   r"功能|通过|可用|模式|状态|设备|用来|使用|实现|开启|关闭|连接|进行|安装|自行|自己|启用|播放|扫描|传送|访问|调节", "|", s)
        return [x.casefold() for x in re.findall(r"[a-zA-Z0-9]+|[\u4e00-\u9fff]+",s) if len(x)>1]
    return any(SequenceMatcher(None,a,b,autojunk=False).find_longest_match().size >= 2
               for a in content(q) for b in content(t))


def _prerequisite(q, t):
    for _, word in _PREREQ:
        without = re.search(r"(?:不|未|不用|无须|没有|无需|免)" + word, q)
        free = re.search(r"(?:无须|无需|不用|免)" + word, t)
        required = re.search(r"(?:必须|务必|须|需要|需)(?:先)?" + word, t)
        if without or required or free:
            if not without or not _topic(re.sub(word,"",q),re.sub(word,"",t)):
                return Judgment("unknown","prerequisite")
            if free and not _BLOCK.search(t):
                return Judgment("supports","waived")
            if required and not free:
                return Judgment("refutes","required")
            return Judgment("unknown","prerequisite")
    return None


def _explicit(q, t):
    denied = bool(_BLOCK.search(t))
    allowed = bool(_ALLOW.search(_BLOCK.sub("", t)))
    if not (denied or allowed):
        return _DEFER
    if not _topic(q,t):
        return Judgment("unknown","topic")
    if denied and allowed:
        return Judgment("conflict","opposed")
    return Judgment("refutes","prohibition") if denied else Judgment("supports","permission")


_SLOT = re.compile(r"第([一二三四五六七八九十0-9]+)款")
_ALL = re.compile(r"(?:所有|全部|任意|任何|每[一种个款台]?)(?:的)?(?:型号|版本|机型|配置|款式|机器|设备)|"
                  r"(?:型号|版本|机型|配置)(?:是否)?(?:均|都)|全系")
_PART = re.compile(r"(?:部分|少数|有些|某些)(?:的)?(?:型号|版本|机型|配置|款式|机器|设备)")
_ONLY = re.compile(r"(?:仅限于?|仅有?|只有|只限|限于|只在|只)(?:部分|少数)(?:的)?(?:型号|版本|机型|配置|款式|机器|设备)")
_EXISTS = re.compile(r"至少一|有没有|有无|是否有|存在|有支持")
_MODE = re.compile(r"([\u4e00-\u9fffA-Za-z0-9]{1,9})(模式|版(?:本)?)(?!本)")
_PREFIX = re.compile(r"^(?:如果|当|处于|能否|能在|可在|是否|可以|在|使用|启用|打开|开启|选择|选了|进入|切换至|切换到|仅在|只在|退出|关闭|"
                     r"取消|停止|离开|该|这款|请问|用|仅|至|到)+")
_STATES = {
    "power": {"battery": r"电池供电|(?:仅|只)?(?:靠|用|使用|连接)电池",
              "external": r"外接电源|外部电源|电源适配器|外接供电"},
    "network": {"online":r"在线时|在线状态|已联网", "offline":r"离线时|离线状态"},
    "lock": {"unlock":r"(?<!不用)解锁后", "locked":r"不用解锁|未解锁"},
    "wire": {"wired":r"有线连接|有线模式", "wireless":r"无线连接|无线模式"},
    "press": {"long":r"长按", "short":r"短按|点按", "single":r"单按|只按|仅按"},
    "mute": {"off":r"(?:取消|退出|关闭)静音", "on":r"(?<!关闭)(?<!取消)(?<!退出)静音"},
    "lid": {"open":r"开盖|盖子打?开|打开盖子", "closed":r"合盖|合上盖子|盖子合上"},
}
_EXCEPTION = re.compile(r"除外|除非|例外|否则|但(?:是)?(?!可)|前提|取决于|视情况|另有规定")
_PREDICATE = re.compile(r"不可|允许|禁止|支持|无法|不能|可以|不得|请勿|可用|需|可(?:开|关|调|设|用|接|使|标)")


def questions(question, count):
    """只按明确的第一款、第二款分句，位置和语序相互独立。"""
    q = _normalize(question)
    if not q or type(count) is not int or count not in (1, 2):
        return None
    if not _SLOT.search(q):
        return (q,) * count
    parts = _SLOT.split(q)
    if parts[0] or len(parts) != count*2+1:
        return None
    targets = {}
    for slot, content in zip(parts[1::2], parts[2::2], strict=True):
        index = {"1":1,"一":1,"2":2,"二":2}.get(slot)
        if not index or index > count or index in targets or not content.strip("，、和与,;:。?!"):
            return None
        targets[index] = content
    return tuple(targets[i] for i in range(1,count+1))


def _conditions(text):
    states = set()
    for group, options in _STATES.items():
        for state, pattern in options.items():
            if re.search(pattern,text):
                states.add((group,state))
    for match in _MODE.finditer(text):
        name = _PREFIX.sub("",match[1])
        if not name or _ALL.search(match[0]) or _PART.search(match[0]) or match[0] in ("有版","的版"):
            continue
        if match[2] == "模式":
            states.add(("mode",("-" if re.search("退出|离开|关闭",match[1]) else "+")+name))
        elif not name.endswith(("有","的","些","个","同","款","种","意","何")):
            states.add(("version",name))
    return states


def _focus(q, text):
    """限定条件不能传给另一个分句。没有唯一适用分支时保留未知。"""
    if _EXCEPTION.search(text):
        return None
    whole = _conditions(text)
    wanted = _conditions(q)
    if not whole and not wanted:
        return text
    pieces = re.split(r"[,;。]",text)
    if sum(bool(_PREDICATE.search(s)) for s in pieces) > 1:
        covered = [s for s in pieces if _PREDICATE.search(s)]
        if any(not _conditions(s) for s in covered):
            return None
        relevant = [s for s in covered if _conditions(s) == wanted]
        if len(relevant) == 1:
            return relevant[0]
        return text if whole == wanted else None
    if whole == wanted:
        return text
    return None


def _without_condition(text):
    text = _MODE.sub("|",text)
    for options in _STATES.values():
        for pat in options.values():
            text = re.sub(pat,"|",text)
    return text


def _scope(q, text):
    if not (_PART.search(text) or _ALL.search(q) or _ONLY.search(q)):
        return None
    if not _topic(_ALL.sub("",_PART.sub("",q)),_PART.sub("",_ALL.sub("",text))):
        return Judgment("unknown","topic")
    if _ALL.search(q) and re.search(r"并非(?:所有|全部)",text):
        return Judgment("refutes","subset") if not _BLOCK.search(text) and _ALLOW.search(text) else Judgment("unknown","scope")
    if _PART.search(text):
        if not _BLOCK.search(text) and _ALLOW.search(text):
            if _ONLY.search(text) and (_ALL.search(q) or _ONLY.search(q)):
                return Judgment("refutes","subset")
            if _EXISTS.search(q) and "不支持" not in q:
                return Judgment("supports","exists")
        return Judgment("unknown","scope")
    if not _ALL.search(text) or _ONLY.search(q):
        return Judgment("unknown","scope")
    return None


def decide(question, text):
    q, t = _normalize(question), _normalize(text)
    if not q or not t or _RISK.search(t):
        return Judgment("unknown","unsafe")
    if not action_question(q):
        return _DEFER
    if re.search(r"(?:是否|是不是|还|需不)需要",q):
        return Judgment("unknown","prerequisite")
    focused = _focus(q,t)
    if not focused:
        left, right = _conditions(q), _conditions(t)
        if (len(left) == len(right) == 1 and left != right and t.startswith(("仅在","只在"))
                and all(k == "mode" and name.startswith("+") for k,name in left|right)
                and not _EXCEPTION.search(t) and _ALLOW.search(t) and not _BLOCK.search(t)
                and _topic(_without_condition(q),_without_condition(t))):
            return Judgment("refutes","exclusive")
        return Judgment("unknown","condition")
    t = focused
    scope = _scope(q,t)
    if scope:
        return scope
    prereq = _prerequisite(q,t)
    if prereq:
        return prereq
    if (re.search(r"只有|仅限|才(?:能|可)|需要|必须|(?:要|需)先",t) and not
            re.search(r"必须在[0-9\-]|必须(?:高于|低于|大于|小于)",t)):
        return Judgment("unknown","prerequisite")
    if not _compatible(q,t) or re.search(r"并且|同时|[和及与]",q) and not re.search(r"同时|[和及与]",t):
        return Judgment("unknown","topic")
    bound = check_bound(_without_condition(q),_without_condition(t))
    if bound is not None:
        if set(_CHANNELS.findall(q.upper())) != set(_CHANNELS.findall(t.upper())):
            return Judgment("unknown","condition")
        return Judgment({"within":"supports","beyond":"refutes","unbound":"unknown"}[bound],bound)
    return _explicit(_without_condition(q),_without_condition(t))
