"""限定修改的合成对照。问题、原句、初选、语义票和独立预期只由固定用例定义。"""
from itertools import product


_FIELDS=(
    ("无线设置","主网络名称","访客网络名称","编辑","更改"),
    ("电源设置","休眠时间","亮屏时间","调整","修改"),
    ("接口设置","发送通道","接收通道","修改","编辑"),
    ("音频设置","输出增益","输入增益","更改","调整"),
    ("网络设置","本地端口","远端端口","修改","调整"),
    ("影像设置","画面比例","画面亮度","调整","编辑"),
)
_SCOPES=(("通常","一般"),("一般","通常情况下"),("通常情况下","一般情况下"),("一般情况下","通常"))
_MODES=(("直接","手动"),("手动","自行"),("自行","直接"))


def _family(fields,scopes,modes,inverted):
    section,subject,other,op,alternative=fields
    scope,neighbor=scopes
    mode,another=modes
    action=mode+op
    question=section+"里，"+(subject+scope+"能否"+action+"？" if inverted
                            else scope+"能"+action+subject+"吗？")
    before=subject+scope if inverted else scope+subject
    statement=before+"不能"+action+"。"
    positive=before+"可以"+action+"。"

    def case(label,line,expected="rejected",votes=("fact",),prior=("supports",),heading=section):
        return label,dict(question=question,lines=[line] if type(line) is str else line,
                          heading="## "+heading,votes=list(votes),prior=list(prior)),expected

    yield case("direct",statement,"refutes")
    yield case("range","注："+statement+"取值范围为1-120。","refutes")
    yield case("section",statement,heading="其他设置")
    yield case("object",statement.replace(subject,other))
    yield case("qualifier",statement.replace(scope,neighbor))
    yield case("mode",statement.replace(mode,another))
    yield case("action",statement.replace(op,alternative))
    yield case("condition","锁定期间，"+statement)
    yield case("double",statement.replace("不能","并非不能"))
    yield case("outside",statement,votes=("outside",))
    yield case("unclear",statement,votes=("unclear",))
    yield case("prior",statement,prior=("refutes",))
    yield case("opposite",statement,votes=("allow",))
    yield case("conflict",[statement,positive],"conflict",("block","allow"),("supports","supports"))
    yield case("dispute",[statement,positive],"rejected",("fact","fact"),("refutes","supports"))
    yield case("block",statement,"refutes",votes=("block",))


def synthetic():
    result=[]
    for parts in product(_FIELDS,_SCOPES,_MODES,(False,True)):
        for group,example,expected in _family(*parts):
            result.append(dict(number=len(result)+1,group=group,test=example,expected=expected))
    return result
