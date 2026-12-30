"""SPEC-151 · 限额内的手册原文选行。"""
import json

import pytest

from knowledge.services.live_manual_service import _visible_lines, private_agent_text


def doc(item, cid, *lines):
    return dict(item_name=item, chunk_id=cid, title="手册", content="\n".join(lines))


def test_focus_opt_in(isolated):
    """TEST-499 / SC-499 · 原入口默认顺序保留，候选开关不做隐式转换。"""
    lines = ["较早的原始手册行。", "亮度调节操作步骤。", "HDMI 接口示意图。"]
    rows = [doc("A", "1", *lines)]
    original = _visible_lines(rows, ["A"], question="亮度调节 HDMI")
    assert [record["text"] for record, _ in original] == [lines[2], *lines[:2]]
    assert _visible_lines(rows, ["A"], question="亮度调节 HDMI", focus=False) == original
    for invalid in (1, 0, "yes", None):
        with pytest.raises(ValueError, match="invalid_focus"):
            _visible_lines(rows, ["A"], focus=invalid)
    assert _visible_lines(rows, ["A"], question="HDMI", focus=True) == original


def test_late_chinese_and_budgets(isolated):
    """TEST-499 / SC-499 · 长手册中的中文关键行、同文跨商品和去重后的原出处。"""
    question = "这两台主机用键盘快捷键调屏幕亮度，对显示器品牌分别有什么限制？"
    hint = "键盘快捷键调节屏幕亮度，仅支持华为品牌显示器。"
    intro = [f"第1页第{n}段。" + "合成手册目录样例。" * 8 for n in range(25)]
    rows = [doc(item, item+"1", *intro, hint, hint) for item in ("A", "B")]
    rows.extend([doc("A", "A2", hint), doc("C", "C1", hint)])
    items = ["A", "B"]
    assert all(r["text"] != hint for r, _ in _visible_lines(rows, items, question=question))
    chosen = _visible_lines(rows, items, question=question, focus=True)
    assert [r["ref"] for r, _ in chosen] == list(range(1, len(chosen)+1))
    assert [source["chunk_id"] for r, source in chosen if r["text"] == hint] == ["A1", "B1"]
    for i, name in enumerate(items, 1):
        slot = [r for r, src in chosen if src["item"] == name]
        assert slot[0]["text"] == hint and all(r["slot"] == i for r in slot)
        assert len(json.dumps(slot, ensure_ascii=False).encode()) <= 4850
        assert all(r["text"] in rows[i-1]["content"].splitlines() for r in slot)


@pytest.mark.parametrize(("question","decoy","match"), [
    ("F8", "请使用 F80 开关。", "请按 f8 键。"),
    ("４Ｋ", "可播放 14K 画面。", "显示模式 4K。"),
    ("5G", "5Gbps 端口速率。", "选择５Ｇ网络。"),
    ("A4", "A40 型号说明。", "仅能使用 A4 纸。"),
])
def test_mixed_exact_token(isolated, question, decoy, match):
    """TEST-499 / SC-499 · 中英文相邻的字母数字短词按界限匹配，只规范化比较副本。"""
    rows = [doc("A", "1", decoy, match)]
    selected = _visible_lines(rows, ["A"], question=question, focus=True)
    assert [r["text"] for r, _ in selected] == [match, decoy]


def test_focused_order_and_filters(isolated):
    """TEST-499 / SC-499 · 通用问法不改顺序，私密文字和截断行不能因匹配而入选。"""
    first, second = "投影仪的甲项操作说明。", "投影仪的乙项操作说明。"
    boilerplate = "请问这款如何使用，分别支持什么？"
    rows = [doc("A", "1", "普通页目录。", boilerplate, first, second,
                "投影仪" * 161, "投影仪 test@example.invalid", "# 投影仪操作说明",
                "投影仪 https://example.invalid/body", "投影仪\t操作说明")]
    for q, expected in [(boilerplate, ["普通页目录。", boilerplate, first, second]),
                        ("投影仪操作", [first, second, "普通页目录。", boilerplate])]:
        picked = _visible_lines(rows, ["A"], question=q, private=private_agent_text, focus=True)
        assert [r["text"] for r, _ in picked] == expected


def test_limit_cannot_be_buried_by_similar_lines(isolated):
    """TEST-499 / SC-499 · 同一主题的重复正向说明不能挤掉后部限制，不推断极性。"""
    support = [f"操作 {i} 支持无线投影。" + "常规操作说明。" * 6 for i in range(90)]
    restriction = "此模式不支持无线投影。"
    rows = [doc("A", "1", "禁止拆解外壳。", *support, restriction)]
    selected = _visible_lines(rows, ["A"], question="这台支持无线投影吗？", focus=True)
    texts = [r["text"] for r, _ in selected]
    assert restriction in texts and support[0] in texts and "禁止拆解外壳。" not in texts
    assert [t for t in texts if t != restriction] == support[:len(texts)-1]
    assert len(json.dumps([r for r, _ in selected], ensure_ascii=False).encode()) <= 9700


def test_repeated_limits_cannot_hide_positive(isolated):
    """TEST-499 / SC-499 · 大量限制行也不能挤掉同等相关的唯一正向依据。"""
    warnings = [f"模式 {i} 不支持无线投影。" + "常规操作说明。" * 6 for i in range(90)]
    yes = "此模式支持无线投影。" + "常规操作说明。" * 7
    rows = [doc("A", "1", *warnings, yes)]
    chosen = _visible_lines(rows, ["A"], question="这台支持无线投影吗？", focus=True)
    texts = [r["text"] for r, _ in chosen]
    assert yes in texts and warnings[0] in texts
    assert [t for t in texts if t != yes] == warnings[:len(texts)-1]
    assert len(json.dumps([r for r, _ in chosen], ensure_ascii=False).encode()) <= 9700
