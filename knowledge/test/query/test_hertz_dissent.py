"""TEST-266 / SC-266 赫兹只参与同模式异议预检，不授予独立引文资格。"""
from hashlib import sha256

import pytest

from knowledge.processor.query_process.agent.grading import grade, verdict
from knowledge.test.query.test_grading import Judge, NEG, POS, TARGET, source
from knowledge.test.query.test_manual_dissent import _check


@pytest.mark.parametrize("visible", [True, False])
@pytest.mark.parametrize("literal,opposite,verb", [(POS, NEG, "不能"), (NEG, POS, "可以")])
@pytest.mark.parametrize("form", [
    "{sentence}",
    "注意：{sentence}",
    "在 1080P 75 赫兹 模式下，D1 的 HDMI 口和 VGA 口{verb}同时输出。",
    "D1 在 1080p75赫兹 下，VGA 与 HDMI {verb}并用。",
    "两口能否并用？答：D1 在 1080p 75　赫兹 下，HDMI 和 VGA {verb}同时工作。",
    "D1 在 1080p 75 HZ 下，HDMI 与 VGA {verb}同时输出。",
])
def test_hertz_dissent_opposite(visible, literal, opposite, verb, form):
    """TEST-266 / SC-266 已选和落选的两种反向陈述都阻断，同义改写不送裁判。"""
    extra = form.format(sentence=opposite.replace("Hz", "赫兹"), verb=verb)
    _check(source, literal, extra, visible, "missing")


@pytest.mark.parametrize("visible", [True, False])
@pytest.mark.parametrize("mode", ["720p 60Hz", "2160p 120Hz", "1440p 144Hz"])
def test_hertz_dissent_mode(visible, mode):
    """TEST-266 / SC-266 以实际目标的数值为准，跨轮重复的互斥提示依然阻断。"""
    goal = TARGET.model_copy(update={"condition": mode})

    def rows(*texts):
        return source(*texts, goal=goal, duplicate=True)

    literal = POS.replace(TARGET.condition, mode)
    extra = f"D1 在 {mode[:-2]} 赫兹 下，HDMI 和 VGA 只能二选一。"
    _check(rows, literal, extra, visible, "missing")


@pytest.mark.parametrize("literal,opposite,status", [(POS, NEG, "supports"), (NEG, POS, "refutes")])
@pytest.mark.parametrize("change", [
    ("D1", "D10"), ("1080p", "2160p"), ("75赫兹", "175赫兹"), ("75赫兹", "75千赫兹"),
    ("75赫兹", "075赫兹"), ("75赫兹", "75.0赫兹"), ("75赫兹", "７５赫兹"),
    ("同时输出", "同时输入"), ("VGA", "DP"), ("。", "吗？"), ("。", "，仅限海外版。"),
    ("D1", "以下示例。D1"), ("。", "。上述结论已撤回。"),
])
def test_hertz_dissent_scope(literal, opposite, status, change):
    """TEST-266 / SC-266 其他设备、数值、单位、用途、问句和撤回均不构成异议。"""
    extra = opposite.replace("Hz", "赫兹").replace(*change)
    _check(source, literal, extra, True, status)


@pytest.mark.parametrize("mode", ["75Hz", "频率 75Hz", "1080p 75Hz 海外版", "1080p 75kHz"])
def test_hertz_dissent_non_display_condition(mode):
    """TEST-266 / SC-266 非标准双屏条件不做通用字符串替换。"""
    goal = TARGET.model_copy(update={"condition": mode})
    literal = POS.replace(TARGET.condition, mode)
    extra = NEG.replace(TARGET.condition, mode.replace("Hz", "赫兹"))
    _check(lambda *texts: source(*texts, goal=goal), literal, extra, False, "supports")


@pytest.mark.parametrize("literal,status", [(POS, "supports"), (NEG, "refutes")])
def test_hertz_dissent_preserve_literal(literal, status):
    """TEST-266 / SC-266 同向改写不增加票数，保留原文位置和摘要。双向精确证据仍冲突。"""
    text = "说明书。\n" + literal + "\n附录。"
    extra = literal.replace("Hz", " 赫兹")
    judge = Judge()
    item, = grade(*source(text, extra, duplicate=True), judge=judge)
    assert item.status == status
    clip, = item.citations
    assert clip.text == text[clip.start:clip.end] == literal and not clip.semantic
    assert clip.digest == sha256(text.encode()).hexdigest()
    both, = grade(*source(POS, NEG, extra), judge=judge)
    assert verdict([both]) == "conflict" and {c.text for c in both.citations} == {POS, NEG}
    assert not judge.seen
