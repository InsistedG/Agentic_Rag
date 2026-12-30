"""明确的范围错配只触发拒绝。没有命中时交回原语义复核。"""
import re

from .constraint_values import _normalize


_PART = re.compile(r"(?:单(?:个|一)?|每(?:个|一)?|一个)(?:卡槽|插槽|槽位?|端口|接口|机架|托盘|通道|路|盘位|插孔)")
_TOTAL = re.compile(r"整台|整套|整机|全机|合计|总共|一共|总量|总容量|加起来|总上限|全部通道")
_COUNT = re.compile(r"几|多少|数量|总量|容量|[一二两三四五六七八九十0-9]+(?:个|块|张|条|台|件|路|支)")
_CERTAIN = re.compile(r"一定(?!要|得|需)|必然|保证|确保|肯定|绝对|唯一(?:的)?原因|百分之百|100%|只要.{1,40}就")
_WEAK = re.compile(r"可能|也许|建议|推荐|有时|通常|偶尔|或许|一般|未必")
_PURPOSE = re.compile(r"为(?:了)?(?:确保|保证)")
_DIRECTIVE = re.compile(r"(?:禁止|请勿|切勿|严禁|不得)")
_ASKS_BAN = re.compile(r"(?:绝对|一定)(?:禁止|不能|不得|不允许)")
_NECESSARY = re.compile(r"必须|务必|需(?:要)?|只有.{1,40}才|不能同时|"
                        r"(?:禁止|请勿|切勿|严禁).{0,12}(?:未|没有)|"
                        r"(?:未|没有).{1,30}(?:不允许|禁止|不可|不能|无法)")


def scope_gap(question, lines):
    q = _normalize(question)
    texts = tuple(_normalize(t) for t in lines)
    clauses = [part for t in texts for part in re.split(r"[,;。]", t)]
    if (_TOTAL.search(q) and _COUNT.search(q) and not _PART.search(q)
            and any(_PART.search(t) for t in clauses)
            and not any(_TOTAL.search(t) and not _PART.search(t) for t in clauses)):
        return "part_total"
    if _ASKS_BAN.search(q) and any(_DIRECTIVE.search(t) for t in texts):
        return None
    if (_CERTAIN.search(_PURPOSE.sub("", q))
            and any(_WEAK.search(t) or _NECESSARY.search(t) for t in texts)
            and not any(_CERTAIN.search(_PURPOSE.sub("", t)) for t in texts)):
        return "certainty"
    return None


_OPPOSITES = (
    (re.compile("录音|音频录制|录制(?:声音|音频)"), re.compile("录像|视频录制|录制(?:画面|视频)")),
    (re.compile("上传"), re.compile("下载")),
    (re.compile("(?:音频|图像|视频|信号)输入"), re.compile("(?:音频|图像|视频|信号)输出")),
)
_MEDIA_OBJECT = re.compile("播放|回看|预览|拷贝|上传|下载|传输|删除|导出|文件")
_TARGET = r"(移动硬盘|硬盘|存储卡|内存卡|U盘|SD卡|相机|电脑|手机|主机|终端|服务器)"
_FROM = re.compile(fr"(?:从|自){_TARGET}", re.I)
_TO = re.compile(fr"(?:向|往|写入|到|至){_TARGET}", re.I)
_TRANSFER = re.compile("复制|拷贝|拷|传输|传到|导入|导出|写入|读取|转存")
_EXCLUSIVE = re.compile(r"只(?:能|可|允许)|仅(?:可|允许|限)|唯一")


def _opposite(q, t):
    for i, (a, b) in enumerate(_OPPOSITES):
        if i == 0 and _MEDIA_OBJECT.search(q + "，" + t):
            continue  # 录制动作不能与播放或复制的媒体对象混同。
        left = {pattern for pattern in (a, b) if pattern.search(q)}
        right = {pattern for pattern in (a, b) if pattern.search(t)}
        if len(left) == len(right) == 1 and left.isdisjoint(right):
            return True
    return False


def _directions(text):
    if not _TRANSFER.search(text):
        return {}
    ends = {}
    for kind, pattern in ((1, _FROM), (-1, _TO)):
        for item in pattern.findall(text):
            ends.setdefault(item.casefold(), set()).add(kind)
    return ends


def motion_gap(question, lines):
    q = _normalize(question)
    texts = tuple(_normalize(t) for t in lines)
    if not texts or any(_EXCLUSIVE.search(t) for t in texts):
        return None
    if all(_opposite(q, t) for t in texts):
        return "action"
    # 只有明确指定同一端点且全部原句均为反向时才拦截。
    sources = [_directions(t) for t in texts]
    for end, signs in _directions(q).items():
        if len(signs) == 1 and all(doc.get(end) == {-sign for sign in signs} for doc in sources):
            return "direction"
    return None
