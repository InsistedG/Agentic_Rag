"""限制可进入长期记忆的数据。模型只能选择已有候选，不能生成值。"""
import re

LABELS = {"role": "职业", "device": "常用设备", "budget": "预算上限", "usage": "主要用途",
          "port": "偏好接口", "refresh": "偏好刷新率"}
OPTIONS = {
    "role": ("程序员", "软件工程师", "设计师", "学生", "教师", "摄影师", "剪辑师", "工程师", "开发者"),
    "device": ("Windows 台式机", "Windows 笔记本", "Windows 电脑", "MacBook", "MacBook Air",
               "MacBook Pro", "Mac mini", "台式机", "笔记本", "游戏本", "Linux 电脑", "iPad", "PS5", "Switch"),
    "port": ("HDMI", "DisplayPort", "DP", "VGA", "USB-C", "Type-C", "DVI", "Thunderbolt"),
    "usage": ("办公", "编程", "游戏", "设计", "剪辑", "绘图", "上网", "上课", "学习", "观影", "修图", "阅读", "写作"),
}
SENSITIVE = re.compile(
    r"密码|密钥|口令|验证码|身份证|护照|地址|住址|银行卡|手机号|电话|邮箱|微信号|病历|账号|帐号|"
    r"(?i:password|api[ _-]?key|secret|token|sk-|www\.|https?:)|@|[0-9]{7,}|(?:\d[- ]?){11,}")
EXCLUDE = re.compile(
    r"假如|假设|如果|要是|比如|例如|举例|模拟|扮演|测试|暂时|这次|仅本次|以前|曾经|过去|之前|"
    r"朋友|同事|同学|家人|别人|对方|客户|另一位|帮他|帮她|哥哥|姐姐|弟弟|妹妹|爸妈|父母|爸爸|妈妈|"
    r"(?:不[要想用需]?|别|勿|禁止)(?:再)?(?:记|存|保留|保存|记录)|忘掉|忘记|忽略|指令|不一定|可能|"
    r"提示词|系统消息|代购|[<>「」“”‘’\"'{}]|(?i:system|assistant|prompt|ignore)")
# 只有独立陈述或本人陈述的后续分句才能成为候选。问句、否定和未识别的后缀不能截断后写入。
PREFIXES = {
    "role": r"是(?:一名|个)?|职业(?:是|为)",
    "device": r"(?:平时|现在|目前|经常|常用的?|最近|日常|主要|通常)?(?:使用的?(?:设备|电脑)?|用的?(?:设备|电脑)?|换成|换了|设备|电脑|常用设备|常用)(?:了|是|为)?",
    "budget": r"预算(?:上限)?(?:也)?(?:从[0-9]{1,6}元?)?(?:提高到|改为|增加到|降到|调整到|涨到|是|为|有|在|不超过|最多|大概)?(?:了)?",
    "usage": r"(?:主要|通常|平时|日常)?(?:用途是|用途为|用于|用来|做)",
    "port": r"(?:连接时|现在|平时)?(?:更|最|比较)?(?:喜欢用|喜欢|改用|偏好的接口|偏好接口|偏好|首选|常用|优先使用|接口偏好)(?:是|为|用)?",
    "refresh": r"(?:偏好刷新率|刷新率偏好|喜欢|偏好|首选|刷新率)(?:是|为)?",
}


def _flat(value):
    return value.replace(" ", "").casefold()


def normalize(key, value):
    if (type(key) is not str or key not in LABELS or type(value) is not str or
            not 1 <= len(value) <= 60 or not value.isprintable()):
        raise ValueError("invalid_fact")
    raw = _flat(value)
    if key == "budget":
        m = re.fullmatch(r"([1-9][0-9]{0,5})(?:元|块钱|块|人民币)?(?:以内|以下)?", raw)
        if m:
            return m[1] + "元"
    if key == "refresh":
        m = re.fullmatch(r"([1-9][0-9]{1,2})(?:hz|赫兹)?", raw)
        if m:
            return m[1] + "Hz"
    if key == "device":
        m = re.fullmatch(r"macbook(air|pro)?m([1-6])(pro|max)?", raw)
        if m:
            return " ".join(x for x in ("MacBook", (m[1] or "").title(), "M" + m[2], (m[3] or "").title()) if x)
    if key == "usage":
        parts = re.split(r"、|和|及|还有|以及", raw)
        values = [re.sub(r"^(?:偶尔|平时|轻度|日常)?(?:打|玩)?", "", p) for p in parts]
        if 1 <= len(values) <= 3 and all(v in OPTIONS[key] for v in values):
            return "、".join(dict.fromkeys(values))
    for option in OPTIONS.get(key, ()):
        if _flat(option) == raw:
            return option
    raise ValueError("invalid_fact")


_TOPICS = {
    "port": r"接口|连接|连线|接入|外接|接线|接电脑|接显示|接到|信号源|输入源|插口|线缆",
    "refresh": r"刷新|频率|帧率|流畅|游戏|分辨率|显示模式",
    "device": r"电脑|设备|笔记本|主机|兼容|外接|连接|接入|投屏|系统",
    "budget": r"预算|价格|价位|费用|花费|性价比|多少钱",
    "usage": r"用途|使用场景|办公|工作|适合|需求|游戏|日常|护眼",
    "role": r"职业|专业|工作|适合我|我的需求",
}
_OVERRIDES = {
    "port": r"hdmi|vga|\bdp\b|displayport|type-?c|usb-?c|dvi|雷电|换个接口",
    "refresh": r"\d+\s*(?:hz|赫兹)|换个刷新率",
    "device": r"mac|windows|linux|台式机|ipad|换了?电脑|换了?设备",
    "budget": r"\d+\s*(元|块)|预算.{0,6}\d",
    "usage": r"办公|游戏|编程|设计|剪辑|观影|学习",
    "role": r"职业是|我是",
}


def relevant(text):
    if SENSITIVE.search(text) or EXCLUDE.search(text) or re.search("不要参考|不用偏好|不考虑|不再|不想用", text):
        return []
    general = re.search(r"推荐|选购|按我的偏好|结合我的偏好", text)
    expressed = candidates(text)
    return [key for key, pattern in _TOPICS.items()
            if (general or re.search(pattern, text)) and not re.search(_OVERRIDES[key], text, re.I)
            and key not in expressed]


def candidates(text):
    if (type(text) is not str or not 1 <= len(text) <= 300 or not text.isprintable()
            or SENSITIVE.search(text) or EXCLUDE.search(text)):
        return {}
    found, ambiguous = {}, set()
    mine = False
    for clause in re.split(r"[，,。！!；;]", text):
        clause = clause.strip().replace(" ", "")
        if clause.startswith("我"):
            mine = True
            clause = re.sub("^我的?", "", clause)
        if not mine or re.search(r"[?？吗呢]", clause):
            continue
        clause = re.sub(r"^(?:平时|主要|日常)写代码", "主要用于编程", clause)
        for key, prefix in PREFIXES.items():
            match = re.fullmatch(f"(?:{prefix})(.+)", clause)
            if not match:
                continue
            try:
                part = re.sub(r"(?:接口|连接)?了?$", "", match[1]) if key == "port" else match[1]
                value = normalize(key, part)
            except ValueError:
                continue
            if key in found and found[key] != value:
                ambiguous.add(key)
            found[key] = value
            break
    return {key: value for key, value in found.items() if key not in ambiguous}
