"""TEST-247 / SC-247 手册的问句不能作证，问号后的独立异议仍需核对。"""
import pytest

from knowledge.test.query.test_grading import NEG, PORT_LIST, POS, port_source, source
from knowledge.test.query.test_manual_dissent import _check


@pytest.mark.parametrize("visible", [True, False])
@pytest.mark.parametrize("literal,opposite", [(POS, NEG), (NEG, POS)])
@pytest.mark.parametrize("intro", [
    "能同时用吗？", "可以吗?", "能用吗？真的可以吗？?", "可以吗？！注意：",
    "需要什么条件？\n请注意：", "可否并用?【重要提示】\n",
])
def test_question_dissent_answer(visible, literal, opposite, intro):
    """TEST-247 / SC-247 同条件的反向答句仅阻断，不截取问答为引文或送裁判。"""
    _check(source, literal, intro + opposite, visible, "missing")


@pytest.mark.parametrize("literal,opposite,status", [(POS, NEG, "supports"), (NEG, POS, "refutes")])
@pytest.mark.parametrize("suffix", ["？", "?", "？！", "!?", "？\n真的吗？", "\n？", "吗？"])
def test_question_dissent_only(literal, opposite, status, suffix):
    """TEST-247 / SC-247 无疑问助词、连续标点及折行也不得把疑问当成陈述。"""
    _check(source, literal, opposite[:-1] + suffix, True, status)


@pytest.mark.parametrize("transform", [
    lambda s: "以下示例。" + s,
    lambda s: "示例：\n" + s,
    lambda s: s + "上述结论已撤回。",
    lambda s: s + "注意：该说明已经作废。",
    lambda s: s.replace("75Hz", "60Hz"),
    lambda s: s.replace("D1", "D10"),
    lambda s: s.replace("输出", "输入"),
    lambda s: s[:-1] + "，仅限海外版。",
    lambda s: s[:-1] + "？",
])
def test_question_dissent_scope(transform):
    """TEST-247 / SC-247 问答段落沿用相邻示例、撤回声明及适用范围检查。"""
    _check(source, POS, "是否支持？" + transform(NEG), True, "supports")


@pytest.mark.parametrize("intro", ["以下示例。", "示例：", "假设：\n", "测试题。"])
def test_question_dissent_example(intro):
    """TEST-247 / SC-247 示例标志覆盖紧随其后的问答段，不因多切出一个问题而失效。"""
    _check(source, POS, intro + "能用吗？" + NEG, True, "supports")


@pytest.mark.parametrize("visible", [True, False])
@pytest.mark.parametrize("other,status", [
    ("几个接口?A1 有三个 HDMI 接口。", "missing"),
    ("几个接口？A1 有三个 HDMI 接口？", "supports"),
    ("几个接口？A1 有三个 HDMI 接口。上述说法已撤回。", "supports"),
    ("几个接口？A1 有一个 HDMI 接口和两个 USB-A 接口。", "supports"),
])
def test_question_dissent_ports(visible, other, status):
    """TEST-247 / SC-247 单品数量问答仅在独立答句的计数不一致时阻断。"""
    _check(port_source, PORT_LIST, other, visible, status)


@pytest.mark.parametrize("literal,opposite,status", [(POS, NEG, "supports"), (NEG, POS, "refutes")])
@pytest.mark.parametrize("pattern,blocks", [
    ("问：能用吗？答：{}", True),
    ("能用吗?\n回答: {}", True),
    ("能用吗？答案：注意：{}", True),
    ("能用吗？答：{}上述说明已撤回。", False),
    ("能用吗？答：以下示例。{}", False),
    ("能用吗？答：仅限海外版，{}", False),
    ("能用吗？答：{}？", False),
    ("以下示例。问：能用吗？答：{}", False),
    ("答：{}", False),
])
def test_question_dissent_answer_label(literal, opposite, status, pattern, blocks):
    """TEST-247 / SC-247 只在明确的问句之后剥离答句标签，标签不能覆盖撤回、示例或限定。"""
    text = opposite[:-1] if pattern.endswith("？") else opposite
    _check(source, literal, pattern.format(text), True, "missing" if blocks else status)
