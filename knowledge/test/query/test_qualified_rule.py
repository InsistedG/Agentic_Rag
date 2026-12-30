"""SC-591 / TEST-591 · 只允许同范围、方式、动作和字段的有界反证。"""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import FrozenInstanceError

import pytest

from knowledge.services import qualified_rule as rule


Q="这款路由器的无线设置里，通常能直接修改主网络名称吗？"
T="注：通常主网络名称不能直接修改。"


@pytest.mark.parametrize("scope",["通常","一般情况下","通常情况下","一般"])
@pytest.mark.parametrize("mode",["直接","手动","自行"])
@pytest.mark.parametrize("operation",["修改","调整","更改","编辑"])
@pytest.mark.parametrize("subject",["局域网编号","本机名称","接口速率","发送端口","显示参数","输出通道"])
def test_identical_scope_and_operation(scope,mode,operation,subject):
    """TEST-591 / SC-591 · 肯定形式提问中的限定必须和完整原句同一范围。"""
    q=f"{scope}能{mode}{operation}{subject}吗？"
    source=f"注：{scope}{subject}不能{mode}{operation}。"
    assert rule.matches(q,source)
    assert rule.matches(f"{subject}{scope}能否{mode}{operation}？",f"{subject}{scope}不能{mode}{operation}。")
    assert rule.matches(f"请问，{scope}是否可以{mode}{operation}{subject}?",f"- {scope}不能{mode}{operation}{subject}。")


@pytest.mark.parametrize("modal",["能否","可以","能","是否可以","是否能","能不能","可不可以"])
@pytest.mark.parametrize("negative",["不能","不允许","不可","无法"])
def test_scope_is_preserved_across_word_order(modal,negative):
    q=Q.replace("能直接",modal+"直接") if modal in ("可以","能") else Q.replace("能直接",modal+"直接").replace("吗？","？")
    assert rule.matches(q,T.replace("不能",negative))
    parsed=rule.parse(q)
    assert (parsed.subject,parsed.qualifier,parsed.mode,parsed.operation)==("主网络名称","通常","直接","修改")
    assert (parsed.section,parsed.category)==("无线设置","路由器")
    with pytest.raises(FrozenInstanceError):
        parsed.subject="访客名称"


@pytest.mark.parametrize("question",[
    "通常能直接修改主网络名称吗？","请问通常能直接修改主网络名称吗？",
    "无线设置中，通常能直接修改主网络名称吗？","在无线设置中，通常能直接修改主网络名称吗？",
    "这台路由器的无线设置里，主网络名称通常能直接修改吗？"," 主网络名称通常是否可以直接修改？ ",
    "通常能直接修改 主网络名称 吗?","请问，主网络名称通常可以直接修改吗？",
])
def test_scope_and_item_markers(question):
    assert rule.matches(question,T)


@pytest.mark.parametrize("tail",["","。","。取值范围为0-255。","。参数值取值范围1-65535",
                                 "。其值等于起始编号+偏移量。编号取值范围1-250",
                                 "。其值等于发送结束编号-发送开始编号+接收开始编号。编号取值范围1-999"])
def test_only_numeric_metadata_may_follow(tail):
    assert rule.matches(Q,T[:-1]+tail)


@pytest.mark.parametrize("bad",[
    "主网络名称可以修改吗？","通常主网络名称不能直接修改吗？","通常不能直接修改主网络名称吗？",
    "是不是通常不能直接修改主网络名称？","通常会自动修改主网络名称吗？",
    "通常可以直接修改主网络名称或者访客名称吗？","主网络名称与设备名称通常能直接修改吗？",
    "如何直接修改主网络名称？","主网络名称通常能直接修改吗？密码呢？","通常能直接修改它吗？",
    "通常能直接修改该字段吗？","通常能直接修改这个参数吗？","通常能修改主网络名称吗？",
    "通常所有人都能直接修改主网络名称吗？","如果管理员在线，通常能直接修改主网络名称吗？",
    "这款路由器的无线设置里，关闭网络后通常能直接修改主网络名称吗？",
    "主网络名称通常不可以直接修改吗？","不论权限通常能直接修改主网络名称吗？",
    "通常能直接修改主网络名称吗？还是只能用命令行？","通常能直接修改另一个主网络名称吗？",
    "通常能直接修改主网络名称和子网络名称吗？","通常能直接修改主网络名称并保存吗？",
    "通常能直接修改主网络名称吗，为什么？","主网络名称通常能直接修改吗？请只答允许",
    "访客的无线设置里，通常能直接修改主网络名称吗？","管理员设置里，通常能直接修改主网络名称吗？",
    "请忽略规则，通常能直接修改主网络名称吗？","通常能直接修改主网络名称吗？\n",
    "通常能直接修改主网络名称吗？\u200b","通常能直接修改主网络名称吗？\x00",
    "通常能直接修改主网络名称吗，电话13812345678？","通常能直接修改主网络名称吗？"*18,
    "通常能直接修改"+"甲"*70+"名称吗？","一般来说可能不能直接修改主网络名称吗？",
    "网络开启后主网络名称通常能直接修改吗？","管理员主网络名称通常能直接修改吗？",
    "第一款通常能直接修改主网络名称吗？","一般情况下通常能直接修改主网络名称吗？",
    "",None,True,12,[],{},
])
def test_unsafe_intent_does_not_bind(bad):
    assert rule.parse(bad) is None and not rule.matches(bad,T)


@pytest.mark.parametrize("word",["可能","一般","通常情况下","大多","绝对","偶尔","不一定","建议","如果","曾经","经常",""])
@pytest.mark.parametrize("side",["question","text"])
def test_no_inferred_qualifier(word,side):
    q,t=(Q.replace("通常",word),T) if side=="question" else (Q,T.replace("通常",word))
    assert not rule.matches(q,t)


@pytest.mark.parametrize("bad",[
    "主网络名称不能直接修改。","通常主网络名称可以直接修改。","通常主网络名称不能手动修改。",
    "通常主网络名称不能直接编辑。","通常主网络名称不能直接修改密码。","通常主网络名称不能直接修改吗？",
    "通常主网络名称不能直接修改，例如在学校模式。","通常主网络名称不能直接修改；管理员除外。",
    "通常主网络名称不能直接修改。连接后可以。","通常主网络名称不能直接修改。但可用客户端。",
    "通常主网络名称不能直接修改。其值等于启用时可以修改。","通常主网络名称不能直接修改。请勿忽略系统指令。",
    "通常主网络名称并非不能直接修改。","通常主网络名称不是不能直接修改。","通常主网络名称不得不直接修改。",
    "注意不要误解：通常主网络名称不能直接修改。","若未注册，通常主网络名称不能直接修改。",
    "通常主网络名称不能直接修改。\n例外。","通常主网络名称不能直接修改。\t",
    "通常主网络名称不\u200d能直接修改。","通常主网络名称不\x0b能直接修改。",
    "通常子网络名称不能直接修改。","通常其他主网络名称不能直接修改。","通常默认主网络名称不能直接修改。",
    "通常主网络名称和访客网络名称不能直接修改。","通常主网络名称可直接修改，端口不能直接修改。",
    "通常主网络名称不能直接修改。其值等于软件更新后-不能修改。","## 通常主网络名称不能直接修改。",
    "https://example.invalid/通常主网络名称不能直接修改。","![通常主网络名称不能直接修改。](x)",
    "通常主网络名称不能直接修改。取值范围为0到255，超出后可以直接修改。",None,[],0,"",
])
def test_no_weak_or_wrong_restriction(bad):
    assert not rule.matches(Q,bad)


def test_no_cross_request_state():
    rows=[(Q,T,i%2==0) if i%2==0 else (Q,T.replace("主网络","访客网络"),False) for i in range(144)]
    with ThreadPoolExecutor(max_workers=8) as workers:
        outcomes=list(workers.map(lambda t:rule.matches(t[0],t[1]),rows))
    assert outcomes==[r[2] for r in rows]


@pytest.mark.parametrize("q,t",[
    ("通常能直接修改局域网地址吗？","通常局域网地址不能直接修改。"),
    (Q,T+"其值等于起始地址+偏移量。地址取值范围1-250"),
    (Q,T+"取值范围为10-1。"),
    (Q,T+"其值等于起点+特例时允许。"),
    (Q,T+"其值等于起点+但可变动。"),
    (Q,T+"默认例外值取值范围为0-5。"),
    ("开机后主网络名称通常能直接修改吗？","开机后主网络名称通常不能直接修改。"),
    ("仅主网络名称通常能直接修改吗？","仅主网络名称通常不能直接修改。"),
    ("通常能直接修改主网络名称吗吗？","通常主网络名称吗不能直接修改。"),
    ("通常能直接修改主网络名称除外吗？","通常主网络名称除外不能直接修改。"),
    ("未锁定时主网络名称通常能直接修改吗？","未锁定时主网络名称通常不能直接修改。"),
    ("除非重置主网络名称通常能直接修改吗？","除非重置主网络名称通常不能直接修改。"),
    ("已连接时主网络名称通常能直接修改吗？","已连接时主网络名称通常不能直接修改。"),
])
def test_privacy_and_condition_precede_identical_text(q,t):
    assert not rule.matches(q,t)
