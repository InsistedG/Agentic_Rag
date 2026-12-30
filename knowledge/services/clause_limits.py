"""角色绑定后才调用原精确比较。归一化只对比较副本生效。"""
import re

from . import constraint_values as exact
from . import constraint_rules as scope


_AMOUNT = re.compile(fr"(?:\d|半|[零一二两三四五六七八九十])(?:{exact._UNIT}|条)(?![a-zA-Z])")
_TIME = re.compile(r"(?<=[0-9])(?:毫秒|秒钟?|分钟|小时|ms|s|min|h)(?![a-zA-Z])")
_COUNT = re.compile(fr"{exact._NUMBER}(台|个|次|路|条)")
_NUMBERING = re.compile(r"\((?:按键|键位|编号|图示|图)[0-9]{1,3}\)")
_PRESS = re.compile(r"(长按|按住|持续按下|短按|点按)([\u4e00-\u9fffA-Za-z0-9]{0,8}?(?:按钮|按键|键))")
_WHEN = re.compile(r"(?:在)?(开机|关机|充电|放电|待机|断电|通电|休眠|录像|录音|启动)(状态下|状态时|时(?!间)|期间|后)")
_ACTIVITY = re.compile("|".join(exact._ACTIVITY)+r"|采集|采样|取样|取景|检测|通话|记录|短按|待机|下载|上传|开机|关机")
_OBJECT = re.compile(r"显示器|摄像机|相机|打印机|手机|设备|电脑|主机|传感器|屏幕|接口|终端|声道|"
                     r"记录|规则|策略|黑名单|白名单|名单|地址|条目|日志|音箱|耳机|鼠标|键盘|文件|用户|账号|任务|通道")
_OPERATION = re.compile(r"连接|接入|配对|录入|添加|配置|保存|存放|写入|删除|编辑|下载|传输|录制|存储|容纳")
_NOUN = {"存放":"保存","存储":"保存","接入":"连接"}
_EXTRA = re.compile(r"安全|会不会坏|损坏|是否危险|保证|并且|还可以|启动|复位并|清空|同时开启|跳过|绕过|"
                    r"(?:能|可|会不会|会)(?:否|以)?(?:直接)?(?:上网|删除|清理|生效|成功|联网|连接网络|上电|开机|关机|重启|复位|关断|断电|进入|恢复|退出|触发|开启|关闭)")
_COUNT_BOUND = re.compile(r"(最多|至多|至少|最少|最高|上限|最大)(?:可|可以|允许|支持)?(?:同时)?"
                          r"(?:连接|接入|配对|录入|添加|配置|保存|存放|写入|存储|容纳)(?=[0-9零一二两三四五六七八九十])")


def _counts(q,t):
    left,right = _COUNT.findall(q),_COUNT.findall(t)
    if len(left)!=1 or left!=right:
        return None
    q = re.sub(fr"(?<!连)接(?={exact._NUMBER}(?:台|个))","连接",q)
    verbs = [{_NOUN.get(x,x) for x in _OPERATION.findall(s)} for s in (q,t)]
    nouns = [set(_OBJECT.findall(s)) for s in (q,t)]
    if (not nouns[0] or nouns[0]!=nouns[1] or len(verbs[0])!=1 or verbs[0]!=verbs[1]
            or ("同时" in q)!=("同时" in t) or "删除" in verbs[0] or "编辑" in verbs[0]):
        return None
    if len(exact._TOKEN.findall(q.replace("条","个")))!=1:
        return None
    # 条目已确认同类后仅借用原来的整数单位检查。配对数、连接数、并发数各自独立。
    t = _COUNT_BOUND.sub(r"\1",t)
    q,t = (s.replace("条","个") if left[0]=="条" else s for s in (q,t))
    token = exact._TOKEN.search(q)
    limits = list(exact._EXPR.finditer(t))
    if not token or len(limits)!=1 or len(exact._TOKEN.findall(t))!=1:
        return None
    limit = limits[0]
    outside = t[:limit.start()]+"，"+t[limit.end():]
    if re.search(r"不|未|非|禁止|仅|只|除|但|部分|必须|且|需|如果|每种|单个|每个",outside):
        return None
    return exact.compare(token.group(),limit.group())


def _time_pair(q,t):
    keys = [_PRESS.findall(s) for s in (q,t)]
    if any(keys):
        def normalize(v):
            return ("短按" if v[0] in ("短按","点按") else "按住",v[1])
        if len(keys[0])!=1 or len(keys[1])!=1 or normalize(keys[0][0])!=normalize(keys[1][0]):
            return None
        key = normalize(keys[0][0])[0]
        q,t = (_PRESS.sub(key,s) for s in (q,t))
    activities = [set(_ACTIVITY.findall(s)) for s in (q,t)]
    if len(activities[0])!=1 or activities[0]!=activities[1]:
        return None
    activity, = activities[0]
    # 保留额外条件和否定，只有经比对的同一动作可以使用通用计时关系。
    if activity not in exact._ACTIVITY:
        q,t = (s.replace(activity,"测量") for s in (q,t))
    return q,t


def compare_action(question,text):
    """返回 within / beyond / unbound 或 None，后者限于未提出比较的句子。"""
    q,t = exact._normalize(question),exact._normalize(text)
    if not q or not t:
        return "unbound"
    if exact._FACT.search(q) or not _AMOUNT.search(q):
        return None
    if (exact._UNCERTAIN.search(q+"，"+t) or scope._EXCEPTION.search(t)
            or set(scope._CHANNELS.findall(q.upper()))!=set(scope._CHANNELS.findall(t.upper()))):
        return "unbound"
    states = [[(action,"后" if time=="后" else "时") for action,time in _WHEN.findall(s)] for s in (q,t)]
    if states[0]!=states[1] or len(states[0])>1:
        return "unbound"
    q,t = (_WHEN.sub("",s) for s in (q,t))
    q,t = (s.replace("持续按下","长按").replace("按住","长按") for s in (q,t))
    if (scope._conditions(q)!=scope._conditions(t) or _EXTRA.search(q)
            or re.search(r"(?:能|可以|会)(?:否|直接)?(?:配对|使用)",q[_AMOUNT.search(q).end():])):
        return "unbound"
    t = _NUMBERING.sub("",t)
    # 条件相等后，仅剥离独立的模式名和长按同义词。保留条件中的数字和其他操作。
    q,t = (re.sub(r"^(?:在)?[\u4e00-\u9fff]{1,4}模式下", "",s).replace("长按","按住") for s in (q,t))
    if _COUNT.search(q):
        value = _counts(q,t)
        return "unbound" if value is None else "within" if value else "beyond"
    if _TIME.search(q):
        pair = _time_pair(q,t)
        if not pair:
            return "unbound"
        q,t = pair
    # “满足供电范围”没有改变前面明示的输入/输出方向。
    if "输入电压" in q:
        q = q.replace("满足供电范围","满足范围")
    return exact.check_bound(q,t) or "unbound"
