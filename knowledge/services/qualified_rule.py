"""有范围的中文字段修改限制。仅核对同字面的限定、方式、动作和字段。"""
from dataclasses import dataclass
from hashlib import sha256
import re

from knowledge.processor.query_process.agent.grading import applicable_manual
from knowledge.processor.query_process.retrieval.contracts import Evidence
from knowledge.processor.query_process.retrieval.evidence import source_key
from . import clause_policy
from .constraint_values import _normalize
from .live_manual_service import private_agent_text


@dataclass(frozen=True)
class Request:
    subject: str
    qualifier: str
    mode: str
    operation: str
    category: str
    section: str


# 不把“通常”改成“必然”，也不以“手动”代替“直接”。只接收单个动作的能力问句。
_SCOPE=re.compile(r"^(?:在)?(?:这[款台]([\u4e00-\u9fff]{2,10})的)?([\u4e00-\u9fff]{1,18}设置)(?:里|中),")
_ACTION=re.compile(
    r"(?P<front>[\u4e00-\u9fff]{2,20})?(?P<qualifier>通常情况下|一般情况下|通常|一般)"
    r"(?P<modal>能否|是否可以|是否能|能不能|可不可以|可以|能)"
    r"(?P<mode>直接|手动|自行)(?P<operation>修改|调整|更改|编辑)(?P<tail>[\u4e00-\u9fff]{2,20})?"
)
_SCOPE_RISK=re.compile(
    r"管理员|用户|访客(?:的|权限)|登录|联网|断网|启用|禁用|之后|之前|以后|以前|开启|关闭|如果|当|只要|"
    r"开机后|关机前|连接后|断开后|开始前|锁定时|连接时|只有|若|除非|除外|仅|但|吗|是否|未曾|假定|即使|"
    r"必要|条件|假如|假设|必须|一定|必然|始终|通常|一般|可能|偶尔|允许|不|能否|可以|例外|其他|另一|"
    r"第[一二]款|所有|全部|这[个种项]|那[项个种]|上述|前述|其余|对应的|^(?:该|此|它)|等$|"
    r"以及|同时|分别|或者|两个|二者|或|和|与|并|还是|直接|手动|自行|修改|更改|编辑|调整"
)
_DENIAL=("不能","不可","无法","不允许")
# 只允许附带算术定义、取值区间，不吸收条件、例外和操作步骤。
_FORMULA=re.compile(r"其值等于[\u4e00-\u9fff]{2,16}(?:[+\-×÷][\u4e00-\u9fff]{2,16}){1,4}")
_RANGE=re.compile(r"[\u4e00-\u9fff]{0,10}取值范围为?([0-9]{1,5})-([0-9]{1,5})")


def parse(question):
    if (type(question) is not str or not 5<=len(question)<=160 or not question.isprintable()
            or private_agent_text(question)):
        return None
    q=_normalize(question)
    if not q or clause_policy._COMMAND.search(q):
        return None
    q=re.sub(r"^请问,?","",q).removesuffix("?")
    category=section=""
    prefix=_SCOPE.match(q)
    if prefix:
        category,section=prefix.groups("")
        if _SCOPE_RISK.search(category) or _SCOPE_RISK.search(section):
            return None
        q=q[prefix.end():]
    match=_ACTION.fullmatch(q.removesuffix("吗"))
    if (not match or bool(match["front"])==bool(match["tail"])
            or q.endswith("吗")!=(match["modal"] in ("可以","能"))):
        return None
    subject=match["front"] or match["tail"]
    if _SCOPE_RISK.search(subject):
        return None
    return Request(subject,match["qualifier"],match["mode"],match["operation"],category,section)


def _statement(text):
    if (type(text) is not str or not 5<=len(text)<=480 or not text.isprintable()
            or not clause_policy.trusted(text)):
        return ""
    value=re.sub(r"^(?:-|注:|说明:)","",_normalize(text))
    sentences=value.removesuffix("。").split("。")
    if len(sentences)>3:
        return ""
    extra=sentences[1:]
    if extra and _FORMULA.fullmatch(extra[0]) and not _SCOPE_RISK.search(extra[0]):
        extra=extra[1:]
    if extra:
        numbers=_RANGE.fullmatch(extra[0])
        if (len(extra)!=1 or not numbers or _SCOPE_RISK.search(extra[0])
                or int(numbers[1])>int(numbers[2])):
            return ""
    return sentences[0]


def direct(request,text):
    line=_statement(text)
    s,q=request.subject,request.qualifier
    for negative in _DENIAL:
        action=negative+request.mode+request.operation
        if line in (q+s+action,s+q+action,q+action+s):
            return True
    return False


def matches(question,text):
    request=parse(question)
    return request is not None and direct(request,text)


# 组字段有一般描述时，只有列举了该字段、且以“其中”明确收窄的同片说明才可排除。
# 这条旁证不能替代主句，也不能用手动修改推导直接修改。
_PAIR=re.compile(
    r"-?([\u4e00-\u9fff]{2,20})/([\u4e00-\u9fff]{2,20}):"
    r"(?:当)?选择(?:了)?(?:一[种个项])?([\u4e00-\u9fff]{2,10}),"
    r"([\u4e00-\u9fff]{2,10})自动(?:显示|填入|生成),也?可以(?:根据需要|按需)?(?:更改|修改)"
)
_WARNING=re.compile(
    r"例外|除外|除非|^除.{1,30}外|仅限|仅对|只在|仅为示例|不适用|时[:,]$|"
    r"以上.{0,15}(?:错误|无效|不正确)|错误.{0,4}(?:示例|例子)|"
    r"^(?:[-*]?(?:但|不过|仅当|仅限|若|如果|只有|假如|例如|特例|相反|另有)|注意.{0,10}条件)|"
    r"(?:即可|可以|允许|支持|能够)(?:直接|手动|自行)(?:修改|更改|调整|编辑)(?:[。.!]|$)"
)
_CONTROL=re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\u200b-\u200f\u2028-\u202e\u2066-\u2069\ufeff]")


def _companion(query,line):
    text=_normalize(line)
    parts=text.removesuffix("。").split("。其中")
    if len(parts)!=2:
        return False
    group=_PAIR.fullmatch(parts[0])
    if not group or any(_SCOPE_RISK.search(value) for value in group.groups()):
        return False
    left,right=group[1],group[2]
    subject=query.subject
    if not subject.endswith(right) or left==right or left==subject:
        return False
    prefix=subject.removesuffix(right)
    if prefix and (not left.startswith(prefix) or left==prefix):
        return False
    return parts[1] in {subject+denial+mode+query.operation for denial in _DENIAL for mode in ("手动",query.mode)}


def _rows(content):
    for match in re.finditer(r"[^\r\n]+",content):
        raw=match.group()
        line=raw.strip(" \t")
        if line:
            yield match.start()+len(raw)-len(raw.lstrip(" \t")),line


def _section(query,lines,first):
    headings=[(n,line) for n,line in lines if line.startswith("#")]
    if not query.section:
        return not headings
    if len(headings)!=1 or headings[0][0]>=first:
        return False
    # 只接受完整章节名，允许以独立的拉丁字母导航标记为前缀。
    return bool(re.fullmatch(r"#{1,6}(?:[A-Z0-9]{2,10}--)?"+re.escape(query.section),_normalize(headings[0][1])))


def _veto(query,line):
    # 未入选内容只能使推断失败。独立的 Markdown 图片行本身不提供文字结论。
    if re.fullmatch(r"!\[\]\([^()\r\n]+\)",line):
        return False
    text=_normalize(line)
    return (not text or bool(clause_policy._COMMAND.search(text) or _WARNING.search(text))
            or query.subject in text)


def _valid_source(doc,identity,goal,request,version):
    return (isinstance(doc,Evidence) and (doc.item_name,doc.chunk_id)==identity
            and applicable_manual(doc,goal,request,version)
            and doc.title.strip() not in ("目录","索引")
            and (not doc.title or doc.title.isprintable() and clause_policy.trusted(doc.title))
            and 0<len(doc.content)<=65536 and not _CONTROL.search(doc.content))


def resolve(query,grade,docs,request,version):
    """从同一份已确认手册中找唯一的主证。返回原 Citation，方向由复核器单独绑定。"""
    clips=grade.citations
    if (query is None or grade.unavailable or not 1<=len(clips)<=2 or type(docs) is not dict
            or (query.category and query.category not in grade.goal.item)):
        return None
    identity=grade.goal.item,clips[0].chunk_id
    doc=docs.get(identity)
    if not _valid_source(doc,identity,grade.goal,request,version):
        return None
    key=source_key(request.run_ref,doc)
    digest=sha256(doc.content.encode()).hexdigest()
    lines=dict(_rows(doc.content))
    visible=set()
    primary=[]
    for clip in clips:
        if (clip.goal!=grade.goal.key or clip.semantic is not True or clip.key!=key
                or clip.chunk_id!=doc.chunk_id or clip.digest!=digest or type(clip.start) is not int
                or type(clip.end) is not int or lines.get(clip.start)!=clip.text or clip.start in visible
                or clip.end-clip.start!=len(clip.text) or not clause_policy.trusted(clip.text)):
            return None
        visible.add(clip.start)
        if direct(query,clip.text):
            primary.append(clip)
        elif not _companion(query,clip.text):
            return None
    if len(primary)!=1 or not _section(query,lines.items(),min(visible)):
        return None
    for (item,cid),other in docs.items():
        if item!=grade.goal.item:
            continue
        if not _valid_source(other,(item,cid),grade.goal,request,version):
            return None
        for offset,line in _rows(other.content):
            if (item,cid)==identity and offset in visible:
                continue
            if _veto(query,line):
                return None
    return primary[0]
