"""TEST-268 / SC-268 同时使用、输出和工作在双端口前时只能触发异议预检。"""
import pytest

from knowledge.test.query.test_grading import NEG, POS, source
from knowledge.test.query.test_manual_dissent import _check


@pytest.mark.parametrize("visible", [True, False])
@pytest.mark.parametrize("literal,verb", [(POS, "不能"), (NEG, "可以")])
@pytest.mark.parametrize("form", [
    "D1 在 1080p 75Hz 下，{verb}同时使用 HDMI 和 VGA。",
    "D1 在 1080p 75 赫兹 下{verb}同时工作 VGA 接口与 HDMI 接口。",
    "在 1080P 75 hz 模式下，D1 {verb}同时输出 HDMI 口、VGA 口。",
    "D1 在 1080p 75Hz 下{verb}同时使用 VGA 与 HDMI 两个端口。",
    "D1 在 1080p 75Hz 下，{verb}同时输出 vga 和 hdmi 端口。",
])
def test_manual_action_order_opposite(visible, literal, verb, form):
    """异议涵盖两种极性及已选、落选，变体本身不产生证据或语义调用。"""
    _check(source, literal, form.format(verb=verb), visible, "missing")


@pytest.mark.parametrize("literal,verb,expected", [(POS, "不支持", "supports"), (NEG, "支持", "refutes")])
@pytest.mark.parametrize("old,new", [
    ("D1", "D10"), ("75Hz", "60Hz"), ("1080p", "720p"),
    ("HDMI", "DP"), ("VGA", "HDMI"), (" 和 VGA", ""),
    ("同时输出", "同时输入"), ("同时输出", "分别输出"),
    ("。", "，仅限海外版。"), ("。", "（特定固件）。"),
    ("。", "吗？"), ("。", "？"), ("。", "。上述结论已撤回。"),
    ("D1", "以下示例。D1"), ("HDMI 和 VGA", "USB-C 转 HDMI 和 VGA"),
])
def test_manual_action_order_scope(literal, verb, expected, old, new):
    """任何错位的型号、模式、方向、端口或额外限定均不得撤销原句。"""
    extra = f"D1 在 1080p 75Hz 下，{verb}同时输出 HDMI 和 VGA。"
    _check(source, literal, extra.replace(old, new), True, expected)


@pytest.mark.parametrize("literal,verb,expected", [(POS, "允许", "supports"), (NEG, "禁止", "refutes")])
def test_manual_action_order_same_polarity(literal, verb, expected):
    """跨轮出现相同方向的变体不重复计票，保留直接原片。"""
    def repeated(*texts):
        return source(*texts, duplicate=True)

    _check(repeated, literal, f"D1 在 1080p 75Hz 下，{verb}同时使用 HDMI 与 VGA。", True, expected)
