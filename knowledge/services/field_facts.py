"""手册事实的必要条件。类型和原句相符只能保留语义判定，不能单独赋予许可。"""
import re

from . import clause_policy as policy, constraint_values as units, constraint_rules as scope


# 先分辨用户要的是值还是查询这个值的方法。仅在明确的属性族内增加保护。
_HOW = re.compile("如何|怎样|怎么|步骤|操作方法")
_DRIVE = re.compile(r"盘符|哪(?:个|一[个块]?|块)?(?:磁盘|硬盘|盘)(?!符)")
_PATH = re.compile("路径|目录|文件夹")
_WHERE = re.compile("哪里|哪儿|何处|什么地方|(?:什么|哪个|何|具体|哪个具体)位置|位置在")
_KEY = re.compile("按(?:下|住)?(?:哪[一颗个只枚种]*|什么)(?:按键|按钮|键)|(?:哪[一颗个只枚种]*|什么)(?:按键|按钮|键)")
_COUNT = re.compile(r"(?:多少|几)(台|个|路|次|条|只|枚|部|块)")
_TIME = re.compile(r"多久|多长时间|时长|多少(?:分钟|秒|小时|毫秒)|几(?:秒|分钟|小时)|(?:时间|时限).{0,6}(?:多少|几|多长)")
_CARD = re.compile("存储卡|内存卡|(?:什么|哪[一类种个些]*)(?:类型|种类)?(?:的)?卡")
_PORT = re.compile("接口|端口")
_PARAMETERS = {
    "电压":"电压","电流":"电流","功率":"功率","长度":"长度","宽度":"长度","间距":"长度","高度":"长度",
    "温度":"温度","湿度":"占比","电量":"占比","刷新率":"频率","采样率":"频率","采样频率":"频率","频率":"频率",
}
_PARAMETER = re.compile("|".join(_PARAMETERS))
_RESOLUTION = re.compile("分辨率|像素")
_NEGATIVE = re.compile(r"并非|不一定|不适用|不应|未(?:知|给出|列出|指定|确定|提供|公布|说明|标明)|无(?:法|须|需|明确)|"
                       r"没有|不(?:支持|允许|能(?!超过)|可|得(?!超过)|提供|在|是)|禁止|请勿|严禁|除非|"
                       r"示例|例如|假如|假设|取决于|另行|见图|尚待|不详|尚无|请参阅|之外|除外|以外|之前请|前请|需查看|见下|多出|增加了|降低了|设置后|完成后|仅供参考")
# 同一句中，目标对象、动作、方向和限定语均不可跨分句借用。
_OBJECT = re.compile(r"主机|控制器|摄像头|投影仪|耳机|手柄|电池|充电盒|扳手|读卡器|接收器|发射器|升级包|终端|打印机|显示器|电脑|摄像机|电缆|天线|屏幕|"
                     r"复位|电源|开关|驱动|客户端|安装程序|缓存|硬盘|日志|附件|蓝灯|绿灯|黄灯|红灯|"
                     r"音频|视频|图片|录像|录音|记录|规则|相片|照片|[A-Za-z]+[0-9]+")
_OPERATION = re.compile(r"连接|配对|添加|删除|接入|配网|开机|关机|切换|调节|存储(?!卡|路径)|保存|读取|打印|供电|上传|下载|"
                        r"取消|暂停|播放|启动|重启|工作|待机|测量|检测|扫描|采样|使用|充电|放电|安装|输入|输出")
_STRICT = (r"必须|务必|须(?!要)",r"默认|出厂",r"同时|并发",r"额定",r"峰值",r"推荐|建议",
           r"最长|最大|最高|最多|上限|至多|不超过|不能超过|不得超过|以下|以内|≤",
           r"最短|最小|最低|最少|下限|至少|不低于|不少于|以上|≥")
_PORT_NAME = re.compile(r"(?<![A-Za-z0-9])(?:HDMI|USB(?:-?[ABC])?|DP|DisplayPort|VGA|"
                        r"Type-?[AC]|RJ-?45|Thunderbolt|DVI|RS-?232|SATA|PCIe)(?![A-Za-z])|"
                        r"雷电|网线|耳机插孔|光纤|同轴",re.I)
_CONTACT = re.compile(r"电源键|开关键|复位键|返回键|确认键|菜单键|方向键|音量键|功能键|"
                      r"(?:按住|长按|短按|按下|按|点击|点按|使用)(?!下|任意|这个|此|该)([\w+\-]{1,9}?)(?:按钮|按键|键)")
_DIRECTION = re.compile("抽屉里|抽屉内|背面|正面|侧面|底部|顶部|背部|上方|下方|前方|后方|旁边|内部|外侧|内侧|"
                        "前面板|后面板|左侧|右侧|后侧|前侧|右上角|左上角|右下角|左下角|中间|中央|下侧|上侧")
_DISK = r"(?:[A-Za-z](?:盘|:)|系统盘|启动盘|数据盘|非系统盘|本地磁盘[A-Za-z])"
_ABSOLUTE = re.compile(r"(?:[A-Za-z]:[\\/]|/)(?:[\w.-]+[\\/]?)+|(?:根|主|用户|安装|数据|工作)目录|桌面")
_NOUN = re.compile(r"^(?:请问|这?两(?:款|台|个|者)(?:商品|产品|设备)?的?|这款|该款|请告诉我|本机的|具体的|这个|设备的|设备|产品的|机身|一般|每次|"
                   r"约|最长|最短|最低|最高|最大|最小|额定|峰值|外部|默认|输入|输出|采样|工作|存储|充电|支持)+")
_WORD = re.compile(r"安装在|装在|位于|位置|放在|装于|在|的|哪里|何处|哪|路径|持有|是|所用|有|使用|需要|多大|多长|多少|分别|各自|应|须|必须|默认|保存|存在|存储|应该")
_RATE = re.compile("转速|帧率|帧数|多少帧|几帧")
_SIZE = re.compile("尺寸|直径|多粗|多厚")
_SLOT = re.compile("哪(?:个|一|种|号)(?:卡|插)?槽|槽位")
_ACCESSORY = re.compile("手柄|遥控器|耳机|电池|充电盒|控制器|电源适配器")
_MULTI = re.compile(r"分别.*和|和|以及|、|与|并且|(?<!涉)及")
_BOUND = re.compile(r"上限|下限|最多|最少|最长|最短|最大|最小|不得超过|不能超过|不超过|不少于|"
                    r"高于|低于|小于|大于|至少|至多|以下|以内|以上|[<>≤≥]")


def _kind(q):
    if _HOW.search(q) and not re.search(r"多久|多少|哪[个种些里]|何处",q):
        return None
    for kind,pattern in (("drive",_DRIVE),("path",_PATH),("place",_WHERE),("key",_KEY),
                         ("count",_COUNT),("time",_TIME),("resolution",_RESOLUTION),
                         ("measure",_PARAMETER),("size",_SIZE),("rate",_RATE),("slot",_SLOT),("card",_CARD),("port",_PORT)):
        if pattern.search(q):
            return kind
    return None


def _related(q,t):
    if any(re.search(p,q) and not re.search(p,t) for p in _STRICT):
        return False
    if scope._conditions(q)!=scope._conditions(t):
        return False
    if any(not set(pattern.findall(q))<=set(pattern.findall(t)) for pattern in (_OBJECT,_PORT_NAME)):
        return False
    # “使用什么接口”里的“使用”是问法，不是一个可独立匹配的条件。
    left,right = (set(_OPERATION.findall(s))-{"使用"} for s in (q,t))
    if not left<=right:
        return False
    if any(len(set(pair)&(left|right))>1 for pair in (("输入","输出"),("充电","放电"),
            ("上传","下载"),("连接","配对"),("启动","重启"))):
        return False
    return True


def _has_quantity(q,t,property_name,dimension):
    if property_name and property_name not in t:
        return False
    if "或" in t or _BOUND.search(t) and not _BOUND.search(q):
        return False
    interval = None
    if "范围" in q:
        bounds = list(units._EXPR.finditer(t))
        if len(bounds)!=1:
            return False
        interval = units._INTERVAL.fullmatch(bounds[0].group())
        if (not interval or units._FACTORS[interval[4]][0]!=dimension
                or units.compare(interval[1]+(interval[2] or interval[4]),interval.group()) is not True):
            return False
    values = []
    for m in units._TOKEN.finditer(t):
        number,unit = m.groups()
        if units._FACTORS[unit][0]!=dimension:
            continue
        number = str(units._COUNTS.get(number,number))
        if units._quantity(number,unit) is None:
            return False
        values.append(m)
    if not values:
        return False
    if property_name:
        # 量值必须直接陈述所问的参数，不取同句中的其他数字。
        prefix = t[:bounds[0].start() if interval else values[0].start()]
        if not re.search(re.escape(property_name)+r"(?:范围|上限|下限|值|为|是|约|大约|规定|最大|最高|最低|"
                         r"最小|额定|不得超过|不超过|不能超过|介于|:|[<>=≤≥])*$",prefix):
            return False
        if any(units._FACTORS[x[1]][0]!=dimension for x in units._TOKEN.findall(t)):
            return False
    if "范围" not in q and len(values)!=1:
        return False
    if dimension=="时间":
        # 同一分句中，后续等待、文件留存和主体动作的用时不是同一个量。
        activities = re.compile("录音|录像|充电|放电|待机|保存|存储|等待|采样|检测|打印|重启|运行|扫描|预约")
        if set(_ACCESSORY.findall(t))-set(_ACCESSORY.findall(q)):
            return False
        if set(activities.findall(t))-set(activities.findall(q)):
            return False
    return True


def _count(q,t):
    unit = _COUNT.search(q)[1]
    number = re.compile(fr"(?<![0-9./+\-])({units._NUMBER}){unit}")
    hits = list(number.finditer(t))
    if len(hits)!=1:
        return False
    hit, = hits
    if not units._quantity(hit[1],"个"):
        return False
    if _PORT.search(q):
        channel = _PORT_NAME.search(q)
        name = re.escape(channel[0]) if channel else "(?:"+_PORT_NAME.pattern+")?"
        prefix = next((v for v in ("视频","音频","输入","输出") if v in q),"")
        return bool(re.match(prefix+name+r"(?:接口|端口)",t[hit.end():],re.I)
                    or re.search(name+r"(?:接口|端口)(?:共|一共|有|为|共计|数量为)*$",t[:hit.start()],re.I))
    return True


def _subject(kind,q,t):
    if kind in ("measure","place","rate","drive","path"):
        prefix = _PARAMETER.split(q,1)[0] if kind=="measure" else _RATE.split(q,1)[0] if kind=="rate" else q
        noun = _WORD.split(_NOUN.sub("",prefix),1)[0].strip("，,?。")
        if len(noun)>=2 and noun not in t:
            return False
    if kind=="count":
        # 数量紧邻对象，或明确地跟在对象后。不给链路另一端的数量计分。
        pattern = _COUNT.search(q)
        noun = re.match(r"输出|输入|接收器|发射器|电脑|设备|终端|记录|规则|显示器|摄像机",q[pattern.end():])
        if noun and not re.search(pattern[1]+noun[0],t):
            return False
    return True


def _evidence(kind,q,t):
    if not _related(q,t) or not _subject(kind,q,t):
        return False
    if kind=="drive":
        return bool(re.search(r"(?:安装|存放|保存|存储|写入|位于|盘符|路径)(?:在|到|至|为|是|选择|于)?"+_DISK,t))
    if kind=="path":
        return bool(re.search(r"(?:位于|为|在|到|至|是|:|路径)(?:"+_ABSOLUTE.pattern+")",t))
    if kind=="place":
        return bool((not _PORT.search(q) or _PORT.search(t)) and re.search("在|位于|位居|设于|处于|位置",t) and
                    (_DIRECTION.search(t) or re.search("位于.{1,12}(?:菜单|面板|栏|页面|界面)",t)))
    if kind=="key":
        return bool(_CONTACT.search(t))
    if kind=="time":
        return not _PARAMETER.search(q) and _has_quantity(q,t,"","时间")
    if kind=="count":
        return not _PARAMETER.search(q) and _count(q,t)
    if kind=="measure":
        props = set(_PARAMETER.findall(q))
        return len(props)==1 and all(_has_quantity(q,t,p,_PARAMETERS[p]) for p in props)
    if kind=="resolution":
        return bool(not _PARAMETER.search(q) and _RESOLUTION.search(t) and re.search(r"(?<!\d)(?:[1-9]\d{2,4}[×xX*][1-9]\d{2,4}|"
                                                        r"[1-9]\d{2,3}p|[248]K)(?!\d)",t))
    if kind=="slot":
        return bool(re.search(r"(?:(?:[A-Z1-9]|[一二三四五六七八九])号?|左侧?|右侧?|顶部|底部)(?:卡|插)?槽",t))
    if kind=="card":
        return bool(re.search(r"(?<![a-z])(?:(?:micro|mini)?SD(?:XC|HC)?(?:卡|(?![a-z]))|"
                              r"(?:TF|CF|SIM|NanoSIM|MMC|XQD)卡)",t,re.I))
    if kind=="size":
        return _has_quantity(q,t,"","长度")
    if kind=="rate":
        unit = r"(?:转/分钟|rpm)" if "转速" in q else r"(?:fps|帧)"
        return bool(re.search(r"(?<![0-9.+\-])[1-9]\d{0,5}"+unit+r"(?![a-zA-Z])",t,re.I))
    if kind=="port":
        if "数量" in q:
            return bool(re.search(r"(?:接口|端口)(?:总共|共|有|为|计|数量)*"+units._NUMBER+"个",t)
                        and ("输入" not in q or "输入" in t))
        return bool(_PORT_NAME.search(t))
    return False


def check(question,text):
    """输出仅用有限标签，原文和用户问题不进入审计。"""
    q,t = units._normalize(question),units._normalize(text)
    if not q or not policy.trusted(text) or policy._COMMAND.search(q):
        return "invalid"
    kind = _kind(q)
    if not kind:
        return "open"
    # 不在切句后丢掉限制与例外。数字在前、否定在后的整句同样需要保护。
    if _MULTI.search(q) or _NEGATIVE.search(t) or scope._EXCEPTION.search(t):
        return "missing"
    if scope._conditions(t) and not scope._conditions(q):
        return "missing"
    if any(_evidence(kind,q,line) for line in re.split("[,;。!?]|而(?!且)",t) if line):
        return kind
    return "missing"
