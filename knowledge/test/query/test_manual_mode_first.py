"""TEST-197 / SC-197 模式前置的反向说明仅能阻断，不增加事实或引用。"""
from functools import partial

import pytest

from knowledge.test.query.decision_samples import chain
from knowledge.test.query.test_grading import NEG, POS, source
from knowledge.test.query.test_manual_dissent import _check


@pytest.mark.parametrize("visible", [True, False])
@pytest.mark.parametrize("literal,verb,action", [(POS, "不支持", "不能"), (NEG, "支持", "可以")])
@pytest.mark.parametrize("form", [
    "在 1080p 75Hz 下，D1 的 HDMI 与 VGA {action}同时输出。",
    "在 1080p 75Hz 下 D1 {verb} HDMI 与 VGA 同时输出。",
    "提示：在 1080P 75 Hz 模式下, d1 的 VGA 端口与 HDMI 口{action}同时工作。",
    "在 1080p 75Hz 下，D1 HDMI 和 VGA 两个接口{action}并用。",
])
def test_manual_mode_first_dock(visible, literal, verb, action, form):
    """TEST-197 / SC-197 已选与落选的同条件反向声明都阻断，正反两个方向一致。"""
    _check(source, literal, form.format(verb=verb, action=action), visible, "missing")


@pytest.mark.parametrize("visible", [True, False])
@pytest.mark.parametrize("action", [
    "VGA 口与 HDMI 口互斥", "HDMI 和 VGA 只能二选一", "HDMI 与 VGA 不能同时输出（仅限单屏）",
])
def test_manual_mode_first_exclusive(visible, action):
    """TEST-197 / SC-197 明确互斥的变体只阻断肯定，不用它支持否定。"""
    extra = f"在 1080p 75Hz 下，D1 的{action}。"
    _check(source, POS, extra, visible, "missing")
    _check(source, NEG, extra, visible, "refutes")


@pytest.mark.parametrize("visible", [True, False])
@pytest.mark.parametrize("verb,opposite", [("支持", "不支持"), ("不支持", "支持")])
@pytest.mark.parametrize("index,attribute", [(0, "双路输出"), (2, "VGA 口输入"), (3, "HDMI 端口输入")])
def test_manual_mode_first_chain(visible, verb, opposite, index, attribute):
    """TEST-197 / SC-197 主机和显示器各自核对目标方向，不只保护扩展坞。"""
    goal = chain().goals[index]
    literal = f"{goal.item} 在 {goal.condition} 下{verb} {goal.attribute}。"
    extra = f"在 {goal.condition} 下，{goal.item} {opposite} {attribute}。"
    _check(partial(source, goal=goal, item=goal.item), literal, extra, visible, "missing")


@pytest.mark.parametrize("literal,action,status", [(POS, "不能", "supports"), (NEG, "可以", "refutes")])
@pytest.mark.parametrize("change", [
    lambda s: s.replace("D1", "D10"), lambda s: s.replace("75Hz", "120Hz"),
    lambda s: s.replace("1080p", "2160p"), lambda s: s.replace("VGA", "DP"),
    lambda s: s.replace("输出", "输入"), lambda s: s.replace("同时", "分别"),
    lambda s: s.replace("与 VGA", ""), lambda s: "不" + s,
    lambda s: "以下示例。" + s, lambda s: "假设：\n" + s,
    lambda s: s + "上述结论已撤回。", lambda s: s[:-1] + "吗？",
    lambda s: s[:-1] + "，仅限海外版。", lambda s: s[:-1] + "（固件 V2）。",
])
def test_manual_mode_first_scope(literal, action, status, change):
    """TEST-197 / SC-197 异范围、限定、撤回、示例、疑问和非完整断言均不拦截。"""
    extra = change(f"在 1080p 75Hz 下，D1 的 HDMI 与 VGA {action}同时输出。")
    _check(source, literal, extra, True, status)
