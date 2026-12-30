"""TEST-205 / SC-205 口语中的否定和问句不能变成设备撤销命令。"""
import pytest

from knowledge.test.query.decision_samples import chain
from knowledge.test.query.test_memory_dialog import PENDING, chat
from knowledge.test.query.test_spoken_fill import _ask, _PAIR, _RATE


@pytest.mark.parametrize("first", [PENDING, _PAIR, _RATE, chain("D2").question, "A1 的接口"])
@pytest.mark.parametrize("sentence", [
    "别忘了这套设备", "请别忘记我的设备", "不要忘了我的这套设备！", "先别忘记这套设备。",
    "忘了这套设备吗？", "你还记得我的这套设备吗？", "你忘记我的设备了吗", "还记得设备？",
])
def test_spoken_keep_preserves_original_focus(chat, first, sentence):
    """TEST-205 / SC-205 既不泄漏现有配置，也不续期，不确认任何待补值。"""
    _ask(chat, first)
    view, calls = chat.view(), chat.lab.calls.copy()
    assert view.target is not None
    chat.now = view.expires - 1
    answer = _ask(chat, sentence, key="keep")
    assert answer.outcome.code == "clarify" and answer.memory == "unchanged"
    assert not answer.inherited and not answer.outcome.citations and not answer.outcome.attempts
    assert not any(s in answer.outcome.text for s in ("A1", "D2", "H1", "B1", "已忘记", "已保存"))
    assert "忘记设备" in answer.outcome.text
    assert "未更改" in answer.outcome.text and "是否要撤回" not in answer.outcome.text
    assert answer.version == view.version and chat.view() == view
    assert _ask(chat, "忘记设备", key="keep").memory == "conflict"
    assert chat.view() == view and chat.lab.calls == calls
    chat.now += 1
    assert _ask(chat, "再查一下").outcome.code == "clarify"
    assert chat.view().target is None and chat.lab.calls == calls


@pytest.mark.parametrize("phrase", ["请别忘记我的设备", "你还记得这套设备吗？"])
def test_spoken_keep_does_not_invent_or_hide_memory(chat, phrase):
    assert _ask(chat, phrase).memory == "unchanged"
    assert chat.view().target is None
    assert _ask(chat, chain("D2").question).outcome.code == "yes"
    assert _ask(chat, phrase).memory == "unchanged"
    assert _ask(chat, "再查一下").outcome.code == "yes"
    assert chat.lab.calls["embedding"] == 8
    assert _ask(chat, "忘记这套设备！").outcome.code == "forgotten"
    assert chat.view().target is None
    assert _ask(chat, "再查一下").outcome.code == "clarify"


@pytest.mark.parametrize("phrase", ["别忘了这套设备，更正为 D1", "还记得设备吗，换成 D5", "忘了我的设备吗？120Hz"])
def test_spoken_keep_mixed_is_not_a_command(chat, phrase):
    _ask(chat, chain("D2").question)
    assert _ask(chat, phrase).outcome.code == "clarify"
    assert chat.view().target is None
    assert _ask(chat, "再查一下").outcome.code == "clarify"
    assert chat.lab.calls["embedding"] == 4
