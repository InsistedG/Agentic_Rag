"""TEST-295 / SC-295 表格中的同范围异议仅能阻止单侧判断。"""
from functools import partial

import pytest

from knowledge.test.query.test_grading import NEG, POS, TARGET, source
from knowledge.test.query.test_manual_dissent import _check


@pytest.mark.parametrize("visible", [True, False])
@pytest.mark.parametrize("item,literal,opposite", [("D1", NEG, POS), ("D2", POS, NEG)])
@pytest.mark.parametrize("table", [
    "无标题\n\n- 注意：{}。",
    "# 连接说明\n\n- 提示：{}。。",
    "## 参数\n\n- 型号：扩展坞。\n- 重要说明：{}。\n- 功率：10 W。",
    "- 备注: {}。",
    "- 请注意：能同时用吗？答：{}。",
    "无标题\n\n- 说明：示例。\n- 备注：演示内容。\n- 说明：示例结束。\n- 注意：{}。",
    "无标题\n\n- 注意：{}。\n- 提示：上述结论并未被撤销。",
    "- 注意：{}。\n- 备注：该说明已被撤回？。",
])
def test_manual_table_dissent(visible, item, literal, opposite, table):
    """入选与截断片都核对，表格不能独立作证或提交给裁判。"""
    factory = partial(source, goal=TARGET.model_copy(update={"item": item}), item=item)
    statement = opposite[:-1].replace("D1", item)
    if "重要说明" in table:
        statement = statement.replace("Hz", " 赫兹")
    _check(factory, literal.replace("D1", item), table.format(statement), visible, "missing")


@pytest.mark.parametrize("visible", [True, False])
@pytest.mark.parametrize("text", [
    "正文- 注意：" + NEG, "附注。- 注意：" + NEG, "- 型号：" + NEG,
    "- 说明书：" + NEG, "- " + NEG, "- 注意：" + POS,
    "- 注意：" + NEG.replace("D1", "D10"), "- 注意：" + NEG.replace("75Hz", "60Hz"),
    "- 注意：" + NEG.replace("输出", "输入"), "- 注意：" + NEG.replace("VGA", "DP"),
    "- 注意：" + NEG[:-1] + "？。", "- 提示：" + NEG[:-1] + "吗？。",
    "- 说明：" + NEG[:-1] + "，仅限海外版。", "- 注意：仅限海外版，" + NEG,
    "- 提示：" + NEG[:-1] + "\n吗？", "- 注意：" + NEG[:-1] + "\n，仅限海外版。",
    "- 备注：并非\n" + NEG, "- 说明：仅限海外版，\n" + NEG,
    "- 备注：并非" + NEG, "- 注意：示例：" + NEG,
    "- 注意：以下示例。问：能用吗？答：" + NEG,
    "- 说明：以下是示例。\n- 备注：接法一。\n- 注意：" + NEG + "\n- 说明：示例结束。",
    "- 提示：" + NEG + "。上述说明已经撤回。",
    "- 注意：" + NEG + "\n- 说明：上述结论已被撤销。",
    "- USB-A：2。\n- HDMI：1。\n- VGA：1。",
])
def test_manual_table_scope(text, visible):
    """不得抹掉疑问、条件、示例和撤销，也不剥除任意参数标签或行中横线。"""
    _check(source, POS, "无标题\n\n" + text, visible, "supports")


@pytest.mark.parametrize("context", ["# 示例\n\n", "## 测试题\n\n", "无标题\n\n以下示例。\n"])
def test_manual_table_example_heading(context):
    _check(source, POS, context + "- 注意：" + NEG, True, "supports")


@pytest.mark.parametrize("visible", [True, False])
@pytest.mark.parametrize("heading", ["# 示例", "## 测试题", "### 以下示例", "#### 假设",
                                     "# 示例：错误接法", "## 测试题: 选项", "### 示例-1"])
def test_manual_table_example_section(visible, heading):
    """标题声明约束整张示例表，不能只跳过第一行。结束标记后仍核对新声明。"""
    sample = heading + "\n\n- 型号：D1。\n- 功率：15W。\n- 注意：" + NEG
    _check(source, POS, sample, visible, "supports")
    _check(source, POS, sample + "\n示例结束。\n- 提示：" + NEG, visible, "missing")


def _split_table(rows, *, intro="", caption=""):
    from knowledge.processor.import_process.nodes.document_split_node import DocumentSplitNode

    title = f"<caption>{caption}</caption>" if caption else ""
    body = "".join(f"<tr><td>{k}</td><td>{v}</td></tr>" for k, v in rows)
    chunk, = DocumentSplitNode().process({
        "md_content": intro + f"\n<table>{title}{body}</table>", "file_title": "D1 手册",
    })["chunks"]
    return chunk["content"]


@pytest.mark.parametrize("visible", [True, False])
@pytest.mark.parametrize("intro,caption", [
    ("", "设备参数"), ("", "表 1"), ("# D1 手册\n以下为设备参数", ""),
    ("## D1\n对照下列连接方式：", ""), ("处理器兼容性和显示器接线", "插口约束"),
    ("# D1-2\n参数值", ""), ("说明：", ""), ("", "横向对比（单位 Hz）"),
    ("上述说明已撤回。", ""), ("示例结束。", ""), ("以下说明并未撤回", ""),
])
def test_table_first_notice_after_intro(visible, intro, caption):
    """真实表格首行不能粘到无句号的引言或题注上，判定中仍保留问句与撤回。"""
    for literal, opposite in ((POS, NEG), (NEG, POS)):
        table = _split_table([("注意", opposite)], intro=intro, caption=caption)
        _check(source, literal, table, visible, "missing")
    for rows in ([("注意", NEG[:-1] + "？")], [("注意", NEG), ("备注", "该说明已被撤回。")]):
        _check(source, POS, _split_table(rows, intro=intro, caption=caption), visible, "supports")


@pytest.mark.parametrize("visible", [True, False])
@pytest.mark.parametrize("intro,caption", [
    ("## 示例（错误接法）", ""), ("# 示例(非正式参数)", ""), ("## 测试题（演练）-2", ""),
    ("", "示例"), ("", "示例：错误接法"), ("# D1", "以下示例（仅作演示）"),
    ("仅限海外版，", ""), ("", "仅限海外版"), ("并非", ""), ("以下说明已经撤回", ""),
    ("", "问题："), ("以下是假设", ""), ("注意：仅限海外版，", ""),
    ("", "该表仅限海外版"), ("", "设备参数（仅限海外版）"), ("以下说明已被撤销：", ""),
])
def test_table_scoped_intro(visible, intro, caption):
    """明确的题注约束连续表格行，不能从示例、限定、撤回或问题中提取异议。"""
    for lead in ([], [("型号", "D1"), ("功率", "15 W")]):
        sample = _split_table(lead + [("注意", NEG)], intro=intro, caption=caption)
        _check(source, POS, sample, visible, "supports")


@pytest.mark.parametrize("visible", [True, False])
def test_table_example_caption_ends(visible):
    """题注仅覆盖紧邻表格，显式示例结束后也要核对下一条真实声明。"""
    sample = _split_table([("型号", "D1"), ("说明", "示例结束"), ("注意", NEG)], caption="示例")
    _check(source, POS, sample, visible, "missing")
    first = _split_table([("型号", "D1"), ("功率", "15 W"), ("注意", NEG)], caption="示例")
    _check(source, POS, first + "\n\n- 备注：" + NEG, visible, "missing")


def test_table_previous_retraction_keeps_scope():
    """撤回上文不能删除该撤回声明，也不能让下一张无关表继承撤回。"""
    sample = _split_table([("注意", POS)], intro=NEG + "\n上述说明已撤回。")
    _check(source, POS, sample, True, "supports")
