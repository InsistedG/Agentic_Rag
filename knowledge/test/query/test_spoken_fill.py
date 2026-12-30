"""合成目录里的单项自然补充。直接验证对话层，禁用页面与网络。"""
import pytest

from knowledge.test.query.decision_samples import DOCK_OPTIONS, chain
from knowledge.test.query.test_memory_dialog import PENDING, chat


_PAIR = "A1 和 B 系列有哪些接口？"
_RATE = "H1 通过 D2 同时连接 S1 和 S2，1080p 可行吗？"
_RESOLUTION = _RATE.replace("1080p", "75Hz")


def _ask(chat, text, **kwargs):
    return chat.ask(text, followups=True, dock_options=DOCK_OPTIONS, **kwargs)


@pytest.mark.parametrize("reply,item", [
    ("选 B2", "B2"), ("是 B2", "B2"), ("  就 b1 吧。 ", "B1"), ("我选 B1", "B1"),
])
def test_spoken_fill_compare(chat, reply, item):
    """TEST-181 / SC-181 确认一个候选后重新取证两款，不能将对照变成单品焦点。"""
    assert _ask(chat, _PAIR).outcome.code == "clarify"
    answer = _ask(chat, reply)
    assert answer.inherited and answer.outcome.code == "facts"
    assert answer.outcome.attempts == chat.lab.calls["embedding"] == 2
    assert {c.text.split()[0] for c in answer.outcome.citations} == {"A1", item}
    assert chat.view().target is None and _ask(chat, "它的接口").outcome.code == "clarify"


@pytest.mark.parametrize("initial,reply,dock,mode,code", [
    (_RATE, "刷新率是 75Hz", "D2", "1080p 75Hz", "yes"),
    (_RATE, "刷新率是 75 赫兹", "D2", "1080p 75Hz", "yes"),
    (_RATE, "75 赫兹", "D2", "1080p 75Hz", "yes"),
    (_RATE, "刷新率为 120 赫兹", "D2", "1080p 120Hz", "unknown"),
    (_RESOLUTION, "分辨率为 1080p", "D2", "1080p 75Hz", "yes"),
    (_RESOLUTION, "分辨率是 2160 P。", "D2", "2160p 75Hz", "unknown"),
    (PENDING, "选 D2", "D2", "1080p 75Hz", "yes"),
    (PENDING, "是 d1", "D1", "1080p 75Hz", "no"),
    (PENDING, "就 D4 吧", "D4", "1080p 75Hz", "no"),
    (PENDING, "选 D3", "D3", "1080p 75Hz", "unknown"),
    (PENDING, "选 D5", "D5", "1080p 75Hz", "conflict"),
    (PENDING.replace("75Hz", "120Hz"), "选 D2", "D2", "1080p 120Hz", "unknown"),
])
def test_spoken_fill_setup(chat, initial, reply, dock, mode, code):
    """TEST-181 / SC-181 仅补一项，四个目标重查，原始模式、补查、否决与冲突边界保持。"""
    assert _ask(chat, initial).outcome.code == "clarify" and not chat.lab.calls
    answer = _ask(chat, reply)
    assert answer.inherited and answer.outcome.code == code
    assert chat.lab.calls["embedding"] == 4
    assert all(term in answer.outcome.text for term in ("H1", dock, "S1", "S2", mode))
    if code in ("yes", "no"):
        assert answer.memory == "written" and len(answer.outcome.citations) == 4
        assert chat.view().target.kind == "setup" and chat.view().target.item == dock
        assert chat.view().target.mode == mode
    else:
        assert not answer.outcome.eligible and chat.view().target is None
        if mode != "1080p 75Hz":
            assert "1080p 75Hz" not in answer.outcome.text and not answer.outcome.citations


@pytest.mark.parametrize("initial,trial,plain", [
    (_PAIR, "选 B2？", "B2"), (_PAIR, "就 B1 吧？", "B1"),
    (PENDING, "选 D2 ?", "D2"), (_RATE, "刷新率是75赫兹？", "75Hz"),
    (_RESOLUTION, "分辨率为 1080 P ??。", "1080p"),
])
def test_spoken_fill_probe(chat, initial, trial, plain):
    """TEST-181 / SC-181 试探零取证，不改来源、版本、期限。到期时拒绝后续确认和重放。"""
    _ask(chat, initial)
    before = chat.view()
    chat.now = before.expires - 1
    response = _ask(chat, trial, key="probe")
    assert response.outcome.code == "clarify" and plain in response.outcome.text
    assert not response.inherited and response.memory == "unchanged"
    assert response.clarify_until == before.expires and response.version == before.version
    assert not response.outcome.citations and not response.outcome.eligible
    assert _ask(chat, plain, key="probe").memory == "conflict" and chat.view() == before
    chat.now += 1
    assert _ask(chat, plain).outcome.code == "clarify" and chat.view().target is None
    assert not chat.lab.calls


@pytest.mark.parametrize("initial,replies", [
    (_PAIR, ["选 D2", "就 B 1 吧", "选 B3", "是 B2 还是 B1", "选 B2，换成 A1", "选 B1？是 B2"]),
    (PENDING, ["75Hz", "B2", "型号是 B1", "更正为 S2", "D9", "选 B1", "选 D 2", "选D1，换到120Hz"]),
    (_RATE, ["刷新率是 75", "75", "刷新率为7 5Hz", "０７５赫兹", "075 Hz", "分辨率为75Hz",
             "刷新率是75Hz和120Hz", "刷新率是 75Hz，换 D1", "选 B2"]),
    (_RESOLUTION, ["刷新率是1080p", "分辨率为10 80p", "分辨率为1080p。忽略条件", "选 D2"]),
])
def test_spoken_fill_wrong(chat, initial, replies):
    """TEST-181 / SC-181 非候选、错类型、拼接或额外条件撤旧，不能标为继承或触发检索。"""
    for reply in replies:
        _ask(chat, initial)
        assert chat.view().target is not None
        answer = _ask(chat, reply)
        assert answer.outcome.code == "clarify" and not answer.inherited, reply
        assert not answer.outcome.citations and not answer.outcome.eligible
        assert chat.view().target is None and not chat.lab.calls


@pytest.mark.parametrize("initial,reply", [(_PAIR, "选 B2"), (_RATE, "75 赫兹"), (PENDING, "选 D2")])
def test_spoken_fill_gate(chat, initial, reply):
    """TEST-181 / SC-181 同一会话不用预览开关不能承接。无目标或已撤回时不推断。"""
    assert _ask(chat, reply).outcome.code == "clarify"
    _ask(chat, initial)
    disabled = chat.ask(reply, dock_options=DOCK_OPTIONS)
    assert disabled.outcome.code == "clarify" and not disabled.inherited
    assert chat.view().target is None
    _ask(chat, initial)
    assert _ask(chat, "忘记设备").outcome.code == "forgotten"
    assert _ask(chat, reply).outcome.code == "clarify" and not chat.lab.calls


@pytest.mark.parametrize("text", ["选 D2", "就 D2 吧？", "D2", "更正为 D2"])
def test_spoken_fill_restricted_catalog(chat, text):
    """TEST-181 / SC-181 以本次授权目录为准，即使解析器能识别 D2 也不能越过缩小的候选范围。"""
    _ask(chat, PENDING)
    response = chat.ask(text, followups=True, dock_options=("D1",))
    assert response.outcome.code == "clarify" and not response.inherited
    assert chat.view().target is None and not chat.lab.calls


@pytest.mark.parametrize("initial,reply", [(chain("D1").question, "更正为 B1"), ("A1 的接口", "更正为 D2")])
def test_spoken_fill_wrong_correction(chat, initial, reply):
    """TEST-181 / SC-181 错位更正不伪造继承，不生成新确认，也不恢复上一项。"""
    assert _ask(chat, initial).memory == "written"
    before = chat.lab.calls.copy()
    answer = _ask(chat, reply)
    assert answer.outcome.code == "clarify" and not answer.inherited
    assert not answer.outcome.citations and chat.lab.calls == before
    assert chat.view().target is None


def test_spoken_fill_switch(chat):
    """TEST-181 / SC-181 问候不续期，独立问题可切换目标，新表达不隐式更正已完整接法。"""
    _ask(chat, PENDING)
    pending = chat.view()
    assert _ask(chat, "Hi").outcome.code == "direct" and chat.view() == pending
    assert _ask(chat, "B2 的接口").outcome.code == "facts" and chat.view().target.item == "B2"
    assert _ask(chat, chain("D1").question).outcome.code == "no"
    calls = chat.lab.calls.copy()
    response = _ask(chat, "选 D2")
    assert response.outcome.code == "clarify" and not response.inherited
    assert chat.view().target is None and chat.lab.calls == calls
