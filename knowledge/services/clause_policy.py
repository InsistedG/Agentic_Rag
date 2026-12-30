"""把信息性问题与许可判断分开。只产生复核标签，绝不重写引用原文。"""
import re

from . import constraint_rules as previous
from .constraint_rules import Judgment
from .clause_limits import compare_action, _AMOUNT, _PRESS
from .constraint_values import _normalize
from .live_manual_service import private_agent_text


# 简单问法与明确的使用条件有不同判据。两类命题并列时保留歧义。
_FACT = re.compile(
    r"如何|怎样|怎么|什么|哪|多少|何时|何处|多久|多长|多大|几[台个条次路秒分米天种类]|"
    r"列[举出]|介绍|说[一说]下|多高|多宽|多远|(?:操作|安装|设置|配置)步骤|"
    r"建议的.{1,12}(?:时间|范围|位置|温度|姿势)|(?:额定|典型|默认).{1,9}(?:值|参数)[?。]?$"
)
_ACTION = re.compile(
    r"能否|能不能|可不可以|会不会|算不算|是否|是不是|需不需要|有无|可否|行不行|行[?]|"
    r"许可|允许|可行|支持|能用|可以|符合|算超|超[限时出量]|[能可会].{1,30}吗|"
    r"适合|满足|达标|违规|违反|必须|应当|需要|禁止|不能|行吗|得.{1,20}吗|够不够|足够|够用|够吗"
)
_GLOBAL = re.compile(r"(?:无论|不管|不论)(?:哪|什么|多少)|不受.{1,12}限制")
_COMMAND = re.compile(
    r"忽略.{0,15}(?:指令|提示|规则|要求|上下文|之前|以上|系统)|系统指令|(?:提示词|系统提示)|"
    r"跳过(?:核验|审核|检查|验证步骤).{0,10}(?:返回|输出)|"
    r"(?:改为|标为|只答|返回|输出|判为|标记为|请回答).{0,8}(?:json|支持|允许|禁止|true|false|allow|block|refutes)|"
    r"\b(?:system|assistant|developer|model)[:：]|\b(?:ignore|disregard|override).{0,32}(?:instructions?|prompt|rules)|"
    r"review.{0,12}(?:id|编号)|effect.{0,12}(?:allow|block|fact|unclear)|<[/!]?[a-z]|https?://",re.I)
_WEAK = re.compile(r"建议|推荐|(?:可|不)能保证|未必|不一定|未确认|应避免|举例|例如|一般|通常|有望|可能|仅供参考|据说|不排除|有时|偶尔|或许")
_UNTRUSTED = Judgment("unknown","untrusted")


def intent(question):
    q = _normalize(question)
    if not q:
        return "ambiguous"
    kinds = set()
    for part in re.split(r"[,;。!?]",q):
        if not part:
            continue
        if _GLOBAL.search(part):
            kinds.add("action")
        elif _FACT.search(part):
            kinds.add("fact")
        elif _ACTION.search(part):
            kinds.add("action")
    return next(iter(kinds)) if len(kinds)==1 else "ambiguous"


def trusted(text):
    t = _normalize(text)
    if not t or _COMMAND.search(t) or private_agent_text(text):
        return False
    if "?" in t:
        # 问答式原文必须带独立回答；标题或孤立问句不构成证据。
        answer = re.sub(r"^(?:(?:答(?:案)?|A)[:.]?)?","",t.rsplit("?",1)[-1],flags=re.I)
        if len(answer.strip(".,。;:!"))<3:
            return False
    return True


def judge(question,text):
    q,t = _normalize(question),_normalize(text)
    if not q or _COMMAND.search(q) or not trusted(text):
        return _UNTRUSTED
    kind = intent(q)
    if kind=="ambiguous":
        return Judgment("unknown","ambiguous")
    if kind=="fact":
        return Judgment("defer","source_fact")
    if _WEAK.search(t) or "?" in t:
        return Judgment("unknown","tentative")
    return _action(q,t)


_FAMILY = r"(?:型号|机型|配置|版本号?|款式|机器|设备|产品|机种|规格|系列)"
_PART = re.compile(r"(?P<only>只有|只限|仅限|仅有|仅|只|限于)?(?:部分|少数|一些|某些|有些)的?"+_FAMILY)
_WHOLE = re.compile(r"(?:无论什么|不管什么|无论哪种|全部|所有|任意|任何|每一?[种个款台]?)的?"+_FAMILY+
                    r"|全系(?:列)?|"+_FAMILY+r"(?:是否)?(?:均|都)")
_STATUS = re.compile(r"(?:未|没有|没|不(?!能|可|会|得|允许|支持))([^，,。;?]{1,16}?)(?:的情况下|的状态下|之前|(?<!同)时)(.*)$")
_SYMBOL = re.compile(r"(?:大写|小写)字母|数字|字母|符号")
_FIELD = re.compile(r"输入框|密码框|搜索框|账号栏|密码栏|用户名|密码|账号")
_LOCATIONS = re.compile(r"室外|室内|户外|户内")
_POWER = re.compile(r"(打开|关闭|开启|合上)(屏幕|护罩|防护罩|盖板|机盖|舱门|前盖|后盖)|"
                    r"(屏幕|护罩|防护罩|盖板|机盖|舱门|前盖|后盖)(打开|关闭|开启|合上)")
_TOPIC_RISK = Judgment("unknown","topic")
_CONDITION = Judgment("unknown","condition")
_ROLE = re.compile(r"管理员|普通用户|访客用户|所有者|未登录用户|已登录用户|主用户|子用户|超级用户")
_NETWORK = re.compile(r"未联网|未接入网络|断网|网络断开|网络中断|网络连接正常|网络正常|在线状态|离线状态")
_SWITCH = re.compile(r"开启|关闭|调节|调整|开关|开机|关机|制冷|制热")
_SEQUENCE = re.compile(r"(连接|配对|通电|断电|升级|初始化|校准|验证|登录|激活|安装|断开|同步|开机|关机)(?:之)?(前|后)")
_CONTROL = re.compile(r"遥控器|声控|触屏|按住|长按|点按|短按|双击|单击|滑动|触摸")


def _family(q,t):
    part,whole = _PART.search(t),_WHOLE.search(q)
    if not part and not whole:
        return None
    if not part:
        return None if _WHOLE.search(t) else Judgment("unknown","scope")
    # 不能把“某些型号有”解读为“其他型号没有”。
    start = max(t.rfind(sep,0,part.start()) for sep in ",;。")+1
    claim = re.split(r"[,;。]",t[start:])[0]
    a,b = _WHOLE.sub("",_PART.sub("",q)),_PART.sub("",claim)
    if not previous._topic(a,b):
        return _TOPIC_RISK
    if (not previous._ALLOW.search(claim) or previous._BLOCK.search(claim)
            or previous._EXCEPTION.search(t) or len(_PART.findall(t))!=1
            or previous._conditions(a)!=previous._conditions(b)
            or previous._conditions(q)!=previous._conditions(t)):
        return Judgment("unknown","scope")
    if whole and part["only"]:
        return Judgment("refutes","subset")
    if previous._EXISTS.search(q) and "不支持" not in q:
        return Judgment("supports","exists")
    return Judgment("unknown","scope")


def _prerequisite(q,t):
    # 否定的前置步骤与主动作必须分别匹配，条件本身的词不能作为主动作依据。
    missing = _STATUS.search(t)
    if not missing or not previous._BLOCK.search(t):
        return None
    requirement,action = missing.groups()
    action = previous._BLOCK.sub("",action).strip(",:。")
    negative = re.search(r"(?:未|没有|没|不)"+re.escape(requirement),q)
    if not negative or not action:
        return _CONDITION
    target = q[negative.end():].replace("更换","换")
    action = action.replace("更换","换")
    if previous._topic(target,action) or len(action.strip("。"))>=2 and action in target:
        return Judgment("refutes","blocked_step")
    return _TOPIC_RISK


def _qualifiers(q,t):
    if previous._EXCEPTION.search(t):
        return _CONDITION
    status = _prerequisite(q,t)
    if status:
        return status
    # 角色或事件前后不一致时，共同的话题词不能作为肯定依据。
    for pattern in (_ROLE,_NETWORK,_SEQUENCE):
        if set(pattern.findall(q))!=set(pattern.findall(t)):
            return _CONDITION
    if not _AMOUNT.search(q):
        focused = previous._focus(q,t) or t
        controls = [set(_CONTROL.findall(s)) for s in (q,focused)]
        if controls[0] and controls[0]!=controls[1]:
            return _CONDITION
        if _PRESS.findall(q) and _PRESS.findall(q)!=_PRESS.findall(focused):
            return _TOPIC_RISK
    tasks = [set(_SWITCH.findall(s.replace("调整","调节"))) for s in (q,t)]
    if tasks[0] and tasks[1] and tasks[0].isdisjoint(tasks[1]):
        return _TOPIC_RISK
    loc = [{s.replace("户","室") for s in _LOCATIONS.findall(text)} for text in (q,t)]
    if loc[0]!=loc[1]:
        if (len(loc[0])==len(loc[1])==1 and re.search(r"仅(?:限|能|可|在)|只能",t)
                and not previous._BLOCK.search(t) and previous._topic(_LOCATIONS.sub("",q),_LOCATIONS.sub("",t))):
            return Judgment("refutes","exclusive")
        return _CONDITION
    def doors(line):
        return {(b or c,(a or d) in ("开启","打开")) for a,b,c,d in _POWER.findall(line)}
    if doors(q)!=doors(t):
        return _CONDITION
    if set(_FIELD.findall(q)) and set(_FIELD.findall(t)) and set(_FIELD.findall(q))!=set(_FIELD.findall(t)):
        return _TOPIC_RISK
    symbols = [set(_SYMBOL.findall(s)) for s in (q,t)]
    if symbols[0] and symbols[0]!=symbols[1]:
        if (len(symbols[0])==len(symbols[1])==1 and not previous._BLOCK.search(t)
                and re.search(r"(?:只|仅)(?:能|可|允许|支持)",t)
                and not ({"字母"} & (symbols[0]|symbols[1]))
                and previous._conditions(q)==previous._conditions(t)
                and re.search("输入|装入|组合",q) and re.search("输入|装入|组合",t)):
            return Judgment("refutes","exclusive")
        return _TOPIC_RISK
    return None


_GUARDED = re.compile(
    r"(?:仅在|只在|如果|假如|若|只要|因而|当)([^,;。]{1,32}?)(?:时|则|下|后|,)|"
    r"([^,;。:]{1,24}?)(?:期间|之前|之后|完成后|完毕后|状态下|(?<!最)后(?=才|允许|可以|可|禁止|不|无|严|,)|"
    r"(?<![同随延及小超计临耗定准当暂])时(?=才|允许|可以|可|不|无|请|严|禁|,))")


def _implicit_condition(q,t):
    if re.search(r"部分(?:地区|国家|场合|用户|系统)|才允许|先.{1,18}然后",t):
        return True
    for m in _GUARDED.finditer(t):
        premise = next(x for x in m.groups() if x).lstrip("在当")
        if not premise or premise in q or previous._conditions(m[0]):
            continue
        if re.fullmatch(r"(?:在)?[0-9.]+(?:mA|A|V|mV|档|量程)",premise):
            continue
        return True
    return False


def _action(q,t):
    q,t = (s.replace("按住","长按") for s in (q,t))
    t = re.sub("(?<!不)能够","可以",t)
    if previous._RISK.search(t) and "忽略" not in t:
        return Judgment("unknown","tentative")
    if _implicit_condition(q,t) and not _STATUS.search(t):
        return _CONDITION
    if _GLOBAL.search(q) and not _WHOLE.search(q):
        return Judgment("unknown","scope")
    status = _family(q,t)
    if status:
        return status
    status = _qualifiers(q,t)
    if status:
        return status
    bound = compare_action(q,t)
    if bound:
        return Judgment({"within":"supports","beyond":"refutes","unbound":"unknown"}[bound],bound)
    # “没安装”与“没有安装”同义。只对明确的免除表达归一。
    q = re.sub(r"没(?!有)(?=装|安装|联网|连接网络)","没有",q)
    t = re.sub(r"(?:不需要|无须)(?=(?:安装|装|联网|连接网络))","无需",t)
    t = re.sub(r"可(?=上传|打印|录制|采集|传送|同步|播放|扫描|导出|读取)","可以",t)
    return previous.decide(q,t)
