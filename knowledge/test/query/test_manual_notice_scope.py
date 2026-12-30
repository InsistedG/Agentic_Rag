"""TEST-269 / SC-269 说明、示例和撤回仅影响手册异议检查。"""
import pytest

from knowledge.test.query.test_grading import NEG, POS, source
from knowledge.test.query.test_manual_dissent import _check


@pytest.mark.parametrize("visible", [True, False])
@pytest.mark.parametrize("literal,opposite", [(POS, NEG), (NEG, POS)])
@pytest.mark.parametrize("prefix", [
    "说明：", "重要说明:", "手册说明：", "【说明】", "【重要说明】：",
    "（说明）", "(重要说明)", "[说明]", "能用吗？答：重要说明：",
])
def test_manual_notice_scope_label(literal, opposite, prefix, visible):
    """TEST-269 / SC-269 已选和落选的说明能阻止单侧结论，不成为引文或裁判输入。"""
    _check(source, literal, prefix + opposite, visible, "missing")


@pytest.mark.parametrize("extra", [
    "说明：", "【重要说明】", "说明书：" + NEG, "重要说明：" + NEG[:-1] + "？",
    "【说明】" + NEG[:-1] + "，仅限海外版。", "说明：" + NEG.replace("75Hz", "60Hz"),
    "【重要说明】" + NEG.replace("D1", "D10"), "（说明】" + NEG,
    "重要说明：" + NEG[:-1] + "吗？", "【说明】示例：" + NEG,
])
def test_manual_notice_scope_boundary(extra):
    """TEST-269 / SC-269 标签不得丢失问句、型号、模式和额外条件。"""
    _check(source, POS, extra, True, "supports")


@pytest.mark.parametrize("literal,opposite", [(POS, NEG), (NEG, POS)])
@pytest.mark.parametrize("prefix", [
    "示例结束。", "示例结束。\n重要说明：", "示例结束\n说明：",
    "以下示例。问：能用吗？答：仅供演示。示例结束。", "以下示例。示例结束\n【说明】",
    "以下是示例。问：能用吗？答：仅供演示。\n示例结束\n重要说明：",
    "示例结束。能用吗？回答：说明：",
    "示例：\n仅作演示\n示例结束\n重要说明：", "示例\n仅供参考\n示例结束。说明：",
])
def test_manual_notice_scope_after_example(literal, opposite, prefix):
    """TEST-269 / SC-269 示例结束后同范围的有效说明再次参与异议检查。"""
    _check(source, literal, prefix + opposite.replace("Hz", " 赫兹"), False, "missing")


@pytest.mark.parametrize("template", [
    "以下是示例。{}", "下列为示例。{}", "示例。问：能用吗？答：说明：{}",
    "以下示例。问：能用吗？答：重要说明：{}示例结束。",
    "示例。第一种接法。问：能用吗？答：说明：{}示例结束。",
    "示例。\n方案一。方案二。{}示例结束\n说明：仅供参考。",
    "示例：\n第一种接法。方案二。{}示例结束。", "以下示例\n接法一。接法二。{}示例结束。",
    "以下示例。示例结束了吗？答：{}", "示例结束。示例：{}",
    "示例结束。说明：{}上述结论已撤回。",
])
def test_manual_notice_scope_inside_example(template):
    """TEST-269 / SC-269 明确示例内的多句、问答和结束后的新示例仍须排除。"""
    _check(source, POS, template.format(NEG), True, "supports")


@pytest.mark.parametrize("visible", [True, False])
@pytest.mark.parametrize("tail,withdrawn", [
    ("上述结论已被撤回。", True), ("此说明已经被撤销。", True),
    ("以上说法被撤回。", True), ("注意：该说明已被作废。", True),
    ("此说明并未被撤回。", False), ("上述结论未被撤销。", False),
    ("上述结论已被撤回？", False), ("该说明已被撤销吗？", False),
    ("该说明尚未撤回。", False), ("计划撤回。", False),
])
def test_manual_notice_scope_withdrawal(visible, tail, withdrawn):
    """TEST-269 / SC-269 被动语态仅在明确撤回时生效，否定、疑问和计划不撤销异议。"""
    _check(source, NEG, "说明：" + POS + tail, visible, "refutes" if withdrawn else "missing")
