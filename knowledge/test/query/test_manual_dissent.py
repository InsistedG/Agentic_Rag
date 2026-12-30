"""用实际证据池及离线会话验证手册异议，只允许阻断同一目标的单侧判断。"""
import pytest

from knowledge.processor.query_process.agent.grading import grade, verdict
from knowledge.test.query.decision_samples import chain, chapters
from knowledge.test.query.test_grading import Judge, NEG, PORT_LIST, POS, port_source, source
from knowledge.test.query.test_memory_dialog import chat


def _check(factory, literal, extra, visible, expected):
    args = factory(literal, extra)
    if not visible:
        args[3]["a"]["selected"].pop()
    judge = Judge()
    result, = grade(*args, judge=judge)
    assert result.status == expected and not result.unavailable
    assert [c.text for c in result.citations] == ([] if expected == "missing" else [literal])
    # 宽松规则只看异议，不能用同一变体独立作证或交给模型判定。
    assert grade(*factory(extra), judge=judge)[0].status == "missing"
    assert not judge.seen


@pytest.mark.parametrize("visible", [True, False])
@pytest.mark.parametrize("literal,opposite,verb", [(POS, NEG, "不能"), (NEG, POS, "可以")])
@pytest.mark.parametrize("form", [
    "注意：{sentence}", "请注意: {sentence}", "【重要提示】\n{sentence}", "备注：{sentence}",
    "提示：D1 在 1080P 75 Hz 模式下，HDMI 与 VGA {verb}同时工作。",
    "D1 在 1080p 75Hz 下，HDMI 口和 VGA 口{verb}同时输出。",
    "D1 在 1080p 75Hz 下，VGA 接口与 HDMI 接口{verb}同时使用。",
    "D1 在 1080p 75Hz 下，HDMI 和 VGA 两个接口{verb}同时输出。",
    "D1 在 1080p 75Hz 模式下，VGA 和 HDMI {verb}并用。",
])
def test_manual_dissent_opposite(visible, literal, opposite, verb, form):
    """TEST-178 / SC-178 已选和未选的同模式反向提示、端口别称双向阻断，不外发。"""
    _check(source, literal, form.format(sentence=opposite, verb=verb), visible, "missing")


@pytest.mark.parametrize("visible", [True, False])
@pytest.mark.parametrize("action", [
    "HDMI 和 VGA 不能同时输出，只能二选一",
    "HDMI 与 VGA 只能选一个",
    "HDMI 和 VGA 不能同时输出（仅限单屏）",
    "HDMI 端口和 VGA 端口互斥",
    "HDMI 端口和 VGA 端口两个端口互斥",
    "VGA 与 HDMI 两个端口只能择一",
    "不支持 VGA 接口和 HDMI 接口同时工作，两个接口只能二选一",
])
def test_manual_dissent_exclusive(visible, action):
    """TEST-178 / SC-178 明确互斥仅撤销同条件的支持，不产生直接否定证据。"""
    _check(source, POS, f"D1 在 1080p 75Hz 下，{action}。", visible, "missing")


@pytest.mark.parametrize("visible", [True, False])
@pytest.mark.parametrize("extra,expected", [
    ("注意：A1 有三个 USB-A 接口和一个 HDMI 接口。", "missing"),
    ("提示：A1 有两个 HDMI 口和两个 USB-A 口。", "missing"),
    ("注：A1 有一个 HDMI 端口和两个 USB-A 端口。", "supports"),
    ("注意：A10 有三个 USB-A 接口和一个 HDMI 接口。", "supports"),
    ("以下示例。注意：A1 有三个 USB-A 接口和一个 HDMI 接口。", "supports"),
    ("备注：A1 有一个 HDMI 接口。以上说法已作废。", "supports"),
])
def test_manual_dissent_ports(visible, extra, expected):
    """TEST-178 / SC-178 接口名、数量和型号精确比较，等价别称不增加票数。"""
    _check(port_source, PORT_LIST, extra, visible, expected)


@pytest.mark.parametrize("extra,expected", [
    ("备注：S1 在 1080p 75Hz 模式下不支持 VGA 接口输入。", "missing"),
    ("请注意：S1 在 1080p 75Hz 下禁止 VGA 口输入。", "missing"),
    ("注意：S1 在 1080p 75Hz 下不支持 VGA 接口输出。", "supports"),
    ("注意：S1 在 1080p 75Hz 下不支持 HDMI 端口输入。", "supports"),
])
def test_manual_dissent_input(extra, expected):
    """TEST-178 / SC-178 显示器端口别称不得改变输入方向或接口制式。"""
    goal = chain().goals[2]

    def inputs(*rows):
        return source(*rows, goal=goal, item=goal.item)

    _check(inputs, "S1 在 1080p 75Hz 下支持 VGA 输入。", extra, False, expected)


@pytest.mark.parametrize("literal,opposite,expected", [(POS, NEG, "supports"), (NEG, POS, "refutes")])
@pytest.mark.parametrize("transform", [
    lambda s: "以下示例。" + s, lambda s: "示例：\n" + s,
    lambda s: "注意：以下示例。" + s, lambda s: "测试题。" + s,
    lambda s: s + "上述结论已撤回。", lambda s: s + "注意：此说明已经作废。",
    lambda s: s[:-1] + "吗？", lambda s: s[:-1] + "，仅限海外版。",
    lambda s: s[:-1] + "（仅限海外版）。", lambda s: s.replace("D1", "D10"),
    lambda s: s.replace("75Hz", "120Hz"), lambda s: s.replace("1080p", "2160p"),
    lambda s: s.replace("同时输出", "同时输入"), lambda s: s.replace("同时", "分别"),
    lambda s: s.replace("HDMI 与 VGA", "HDMI 口"), lambda s: s.replace("VGA", "DP"),
])
def test_manual_dissent_scope(literal, opposite, expected, transform):
    """TEST-178 / SC-178 异型号、模式、端口及方向，条件尾注、问句、示例和撤回不干扰。"""
    _check(source, literal, transform("注意：" + opposite), True, expected)


def test_manual_dissent_verdict():
    """TEST-178 / SC-178 保留精确原句冲突，同向提示不干预，另一个必要条件仍可独立否决。"""
    both, = grade(*source(POS, NEG, "注意：" + NEG))
    assert verdict([both]) == "conflict" and {c.text for c in both.citations} == {POS, NEG}
    deny, = grade(*source(NEG, "注意：" + NEG))
    assert deny.status == "refutes" and [c.text for c in deny.citations] == [NEG]
    unseen, = grade(*source(POS, "备注：" + NEG))
    assert verdict([unseen]) == "unknown" and not unseen.citations
    assert verdict([unseen, deny]) == "no"


@pytest.mark.parametrize("question,name,extra", [
    (chain("D2").question, "D2", "注意：D2 在 1080p 75Hz 下不支持 HDMI 与 VGA 同时输出。"),
    (chain("D1").question, "D1", "注意：D1 在 1080p 75Hz 下支持 HDMI 与 VGA 同时输出。"),
    (chain("D2").question, "S1", "注意：S1 在 1080p 75Hz 下不支持 VGA 输入。"),
    (chain("D2").question, "D2", "D2 在 1080p 75Hz 下，HDMI 口和 VGA 口不能同时输出。"),
    ("A1 的接口", "A1", "注意：A1 有三个 USB-A 接口和一个 HDMI 接口。"),
])
def test_manual_dissent_session(chat, question, name, extra):
    """TEST-178 / SC-178 首轮存在异议，补查只返回单侧资料也不能恢复判决或写入会话。"""
    assert chat.ask(question).memory == "written"
    assert chat.view().target is not None

    def catalog(item, channel):
        docs = chapters(item, channel)
        return [*docs, extra] if item == name and channel == "embedding" else docs

    chat.lab.catalog = catalog
    reply = chat.ask(question)
    result = reply.outcome
    assert result.code == "unknown" and not result.eligible and result.rounds == 1
    assert extra not in result.text and f"{name} · 原片" not in result.text
    assert len(result.citations) == (0 if name == "A1" else 3)
    assert reply.memory == "rejected" and chat.view().target is None
    assert chat.ask("再查一下").outcome.code == "clarify"
