"""SPEC-142 · 合格的指定模式异议必须保留首句标签与折行上下文。"""
import pytest

from knowledge.processor.query_process.agent.grading import grade
from knowledge.test.query.decision_samples import chain
from knowledge.test.query.test_display_manual_heading import _args, _chunk
from knowledge.test.query.test_grading import NEG, POS, port_source, PORT_LIST
from knowledge.test.query.test_universal_manual_heading import _evaluate


@pytest.mark.parametrize("goal", chain().goals, ids=lambda g: g.item)
@pytest.mark.parametrize("chosen", [True, False])
@pytest.mark.parametrize("pro,con,status", [("支持", "不支持", "supports"), ("不支持", "支持", "refutes")])
@pytest.mark.parametrize("mode", ["1080p 75Hz", "1080p@75Hz", "1080P ＠ 75 赫兹"])
def test_opening_scope(isolated, goal, chosen, pro, con, status, mode):
    """SC-456 / TEST-456 · 用相同正文对照分块前后，提示有效，示例不可作异议。"""
    item = goal.item
    literal = f"{item} 在 {goal.condition} 下{pro} {goal.attribute}。"
    notice = f"{item} 在 {mode} 下{con} {goal.attribute}。"
    for prefix, expected in [("注意：", "missing"), ("【重要说明】", "missing"),
                             ("以下示例。", status), ("假设。", status), ("测试题。", status),
                             ("以下示例。能用吗？答：", status), ("能用吗？答：说明：", "missing"),
                             ("示例。示例结束。", "missing")]:
        body = prefix + notice
        doc = _chunk(item, body)
        for raw in (body, doc["content"]):
            for enabled in (True, False):
                row = _evaluate(item, literal, raw, goal=goal, enabled=enabled, chosen=chosen)
                assert row.status == expected, (prefix, raw, row.status)
                assert [c.text for c in row.citations] == ([] if expected == "missing" else [literal])


_OTHER = NEG.replace("p ", "p@")


@pytest.mark.parametrize("title", [True, False])
@pytest.mark.parametrize("chosen", [True, False])
@pytest.mark.parametrize("body", [
    "仅限海外版\n" + _OTHER, "仅适用于海外版，\n" + _OTHER,
    "只限修订版\n" + _OTHER, "并非\n" + _OTHER, "说明：并非\n" + _OTHER,
    _OTHER[:-1] + "\n吗？", _OTHER[:-1] + "\n，仅限海外版。",
    _OTHER[:-1] + "\n仅适用于海外版。", _OTHER[:-1] + "\n（仅限海外版）。",
    "注意：\n" + _OTHER + "上述结论已经作废。",
])
def test_keep_wrapped_restrictions(isolated, title, chosen, body):
    """SC-457 / TEST-457 · 以换行排版的上下文不能被逐行检查切断。"""
    doc = _chunk("D1", body)
    row = _evaluate("D1", POS, doc["content"] if title else body, enabled=True, chosen=chosen)
    assert row.status == "supports"
    clip, = row.citations
    assert clip.text == POS and clip.chunk_id == "23"


@pytest.mark.parametrize("body", [
    "注意：\n" + _OTHER, _OTHER.replace("下", "下\n"), _OTHER.replace("与", "\n与"),
    "仅限海外版。另有说明。" + _OTHER, "仅限海外版。\n" + _OTHER,
    "以下示例。" + _OTHER + "示例结束。注意：" + _OTHER,
    POS[:-1] + "\n" + _OTHER, _OTHER[:-1] + "\n" + POS,
    "仅限海外版\n" + POS + "\n" + _OTHER,
    "并非\n" + POS[:-1] + "\n" + _OTHER,
    _OTHER[:-1] + "\n" + POS[:-1] + "\n，仅限海外版。",
])
def test_independent_statements(isolated, body):
    """SC-457 / TEST-457 · 不将局部限制扩大到相邻但完整的独立陈述。"""
    for raw in (body, _chunk("D1", body)["content"]):
        row = _evaluate("D1", POS, raw, enabled=False, chosen=False)
        assert row.status == "missing" and not row.citations


@pytest.mark.parametrize("enabled", [False, True])
def test_unchanged_proof_and_interface(isolated, enabled):
    """SC-456 / TEST-456、SC-457 / TEST-457 · 提示异写不可直接证明。单品端口逻辑保持。"""
    content = _chunk("D1", "注意：" + _OTHER)["content"]
    row, = grade(*_args(content), read_mode_paragraphs=enabled)
    assert row.status == "missing" and not row.citations
    plain, = grade(*port_source(PORT_LIST, "重要说明：A1 有三个 HDMI 接口。"),
                   read_mode_paragraphs=enabled)
    assert plain.status == "missing"
    doc = _chunk("D1", NEG)
    direct, = grade(*_args(doc["content"]), read_mode_paragraphs=enabled)
    if enabled:
        clip, = direct.citations
        assert doc["content"][clip.start:clip.end] == NEG and clip.start == len(doc["title"]) + 2
    else:
        assert not direct.citations


@pytest.mark.parametrize("tail,expected", [
    ("吗？", "supports"), ("呢?", "supports"), ("，对吗？", "supports"),
    ("（只限海外版）", "supports"), ("，仅适用于海外版", "supports"),
    ("D2 在 1080p 75Hz 下支持双屏吗？", "missing"),
    ("如何切换到第二台显示器？", "missing"),
    ("问：可以改用其他扩展坞吗？", "missing"),
])
def test_next_question_scope(tail, expected):
    """SC-457 / TEST-457 · 折到下一行的疑问词和独立问题不可混淆。"""
    for title in ("", "# D1 手册\n\n"):
        row = _evaluate("D1", POS, title + _OTHER[:-1] + "\n" + tail, enabled=True, chosen=False)
        assert row.status == expected
