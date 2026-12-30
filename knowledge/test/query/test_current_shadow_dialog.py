"""TEST-395 / SC-395 在实际多轮对话内插入影子观察，确认无额外检索及写入。"""
from dataclasses import asdict

import pytest

from knowledge.test.query.decision_samples import chain
from knowledge.test.query.test_current_shadow import NOW, current, observer
from knowledge.test.query.test_memory_dialog import chat
from knowledge.test.query.test_session_interface_parse import _ask


@pytest.mark.parametrize("legacy", [True, False])
@pytest.mark.parametrize("text,code,status,expected", [
    ("再查一下", "no", "match", "D1"),
    ("更正为 D2", "yes", "rejected", "D2"),
    ("改成60Hz", "unknown", "rejected", None),
    ("A1 有哪些接口？", "facts", "rejected", "A1"),
    ("忘记设备", "forgotten", "rejected", None),
    ("不要忘记设备", "clarify", "match", "D1"),
])
def test_current_shadow_dialog(chat, legacy, text, code, status, expected):
    chat.now = NOW
    assert _ask(chat, chain("D1").question).memory == "written"
    snap = chat.view()
    with chat.access.guard() as scope:
        initial = scope
    entered = []

    def during():
        turn = _ask(chat, text)
        entered.append((turn.outcome.code, chat.view(), chat.lab.calls.copy()))

    shadow = observer(legacy, initial, snap, during, lambda: chat.now)
    result = current(shadow, chat.access, chat.manager)
    assert asdict(result) == {"status": status}
    assert len(entered) == 1
    actual, view, calls = entered[0]
    assert actual == code and chat.view() == view
    assert (view.target.item if view.target else None) == expected
    assert calls["embedding"] == chat.lab.calls["embedding"]
    if expected is None:
        assert _ask(chat, "再查一下").outcome.code == "clarify"
    elif expected == "D2":
        assert _ask(chat, "再查一下").outcome.code == "yes"


@pytest.mark.parametrize("legacy", [True, False])
def test_current_shadow_dialog_fixed(chat, legacy):
    chat.now = NOW
    assert _ask(chat, chain("D1").question).memory == "written"
    with chat.access.guard() as scope:
        initial = chat.view()
    calls = []
    frozen = observer(legacy, scope, initial, lambda: calls.append(1), lambda: chat.now)
    assert _ask(chat, "更正为 D2").memory == "written"
    before = chat.view()
    assert frozen.observe(chat.access, initial).status == "match"
    assert current(frozen, chat.access, chat.manager).status == "rejected"
    assert chat.view() == before and calls == [1, 1]
    assert chat.lab.calls["embedding"] == 8
