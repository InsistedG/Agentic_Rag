"""SPEC-141 · 真实标题与原文不得使明确的全称异议失效。"""
from hashlib import sha256

import pytest

from knowledge.processor.query_process.agent.grading import grade
from knowledge.test.query.decision_samples import chain
from knowledge.test.query.test_display_manual_heading import _args, _chunk
from knowledge.test.query.test_evidence_pool import local
from knowledge.test.query.test_grading import Judge, POS, NEG


def _evaluate(item, literal, raw, *, enabled, chosen=True, goal=None, **overrides):
    extra = local(23, literal, item_name=item, snapshot="v1")
    fields = {"title": f"# {item} 手册", **overrides}
    if goal is not None:
        fields["goal"] = goal
    args = _args(raw, extra=(extra,), **fields)
    if not chosen:
        args[3]["a"]["selected"] = [k for k, doc in args[2].evidence.items() if doc.chunk_id == "23"]
    judge = Judge()
    row, = grade(*args, judge=judge, read_mode_paragraphs=enabled)
    assert not judge.seen
    return row


@pytest.mark.parametrize("goal", chain().goals, ids=lambda g: g.item)
@pytest.mark.parametrize("chosen", [True, False])
@pytest.mark.parametrize("enabled", [True, False])
@pytest.mark.parametrize("pro,con", [("支持", "不支持"), ("不支持", "支持")])
def test_title_preserves_objection(isolated, goal, chosen, enabled, pro, con):
    """SC-453 / TEST-453 · 带标题和原正文须具有相同的异议效力。"""
    item = goal.item
    literal = f"{item} 在 {goal.condition} 下{pro} {goal.attribute}。"
    for note in (f"在任意分辨率和刷新率下，{item} 均{con} {goal.attribute}。",
                 f"{item} 在所有显示模式下{con} {goal.attribute}。"):
        chunk = _chunk(item, note)
        for raw in (note, chunk["content"]):
            row = _evaluate(item, literal, raw, title=chunk["title"], goal=goal,
                            enabled=enabled, chosen=chosen)
            assert row.status == "missing" and not row.citations and not row.unavailable


_NOTE = "D1 在所有显示模式下 HDMI 和 VGA 不能同时工作。"
_TITLE = "# D1 手册"


@pytest.mark.parametrize("enabled", [True, False])
@pytest.mark.parametrize("prefix,title", [
    (_TITLE, "# D10 手册"), ("# D10 手册", _TITLE), ("## D1 手册", "## D1 手册"),
    ("# D1 手册（仅限海外版）", "# D1 手册（仅限海外版）"), ("# D1 手册-1", "# D1 手册-1"),
    (_TITLE, ""), ("# 示例", "# 示例"), ("#  D1 手册", _TITLE),
])
def test_never_drop_unbound_title(enabled, prefix, title):
    """SC-454 / TEST-454 · 仅允许删除同型号且正文匹配的规范标题。"""
    row = _evaluate("D1", POS, prefix + "\n\n" + _NOTE, title=title, enabled=enabled)
    assert row.status == "supports" and row.citations[0].text == POS


@pytest.mark.parametrize("enabled", [True, False])
@pytest.mark.parametrize("body,meta", [
    ("仅限海外版\n" + _NOTE, {}), ("示例：" + _NOTE, {}), ("以下示例。" + _NOTE, {}),
    (_NOTE + "上述说明已撤回。", {}), (_NOTE[:-1] + "吗？", {}),
    (_NOTE.replace("D1", "D10"), {}), (_NOTE.replace("HDMI", "DP"), {}),
    (_NOTE.replace("所有显示模式", "部分显示模式"), {}),
    (_NOTE, {"version": "v2"}), (_NOTE, {"snapshot": "other"}),
])
def test_scope_unchanged(isolated, enabled, body, meta):
    """SC-454 / TEST-454 · 全称范围和原片来源须同时满足。"""
    row = _evaluate("D1", POS, _chunk("D1", body)["content"], enabled=enabled, **meta)
    assert row.status == "supports"
    clip, = row.citations
    assert clip.text == POS and clip.chunk_id == "23"


@pytest.mark.parametrize("enabled", [True, False])
def test_no_new_direct_proof(isolated, enabled):
    """SC-454 / TEST-454 · 是否允许直接引用仍由多模式开关和具体陈述控制。"""
    for body in (_NOTE, NEG):
        text = _chunk("D1", body)["content"]
        row, = grade(*_args(text), read_mode_paragraphs=enabled)
        if body == NEG and enabled:
            clip, = row.citations
            assert clip.text == text[clip.start:clip.end] == NEG and clip.start == len(_TITLE) + 2
            assert clip.digest == sha256(text.encode()).hexdigest()
        else:
            assert row.status == "missing" and not row.citations


@pytest.mark.parametrize("gap", ["\n", "\n\n\n", "\n\n ", "\n\n\t", "\r\n\r\n"])
def test_extra_spacing_not_a_bound_prefix(gap):
    """SC-454 / TEST-454 · 无规范正文起点时不得忽略首行。"""
    row = _evaluate("D1", POS, _TITLE + gap + _NOTE, enabled=True)
    assert row.status == "supports" and row.citations[0].text == POS


@pytest.mark.parametrize("line,expected", [
    ("以下示例。", "supports"), ("仅限海外版\n", "supports"),
    ("使用说明。", "missing"), ("以下示例。示例结束。", "missing"),
    ("D1 在所有显示模式下支持 HDMI 与 VGA 同时输出。\n", "missing"),
])
@pytest.mark.parametrize("chosen", [True, False])
def test_preserve_paragraph_context(isolated, line, expected, chosen):
    """SC-454 / TEST-454 · 段内限制不能因标题被跳过而失效，独立句也能继续阻断。"""
    doc = _chunk("D1", line + _NOTE)
    row = _evaluate("D1", POS, doc["content"], enabled=False, chosen=chosen)
    assert row.status == expected


def test_literal_conflict_kept(isolated):
    """SC-454 / TEST-454 · 独立具体证据的直接冲突不由全称异议覆盖。"""
    support = local(12, POS, item_name="D1", snapshot="v1")
    oppose = local(13, NEG, item_name="D1", snapshot="v1")
    row, = grade(*_args(_chunk("D1", _NOTE)["content"], extra=(support, oppose)))
    assert row.status == "conflict" and {clip.text for clip in row.citations} == {POS, NEG}
