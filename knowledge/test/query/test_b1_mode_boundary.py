"""数值拆分不能经由去空白得到有效的显示模式。"""
import pytest

from knowledge.processor.query_process.agent.routing import broken_b1_token, consistent_request
from knowledge.test.query.decision_samples import chain, resolve_decision
from knowledge.test.query.test_memory_dialog import chat


_BROKEN = ["1080p7 5Hz", "1080P7\n5Hz", "1080p1\t20Hz", "1080p1　20 Hz",
           "1080p12 0Hz", "1080 p 75 H z", "1080p75H\nZ", "10 80p75Hz"]


@pytest.mark.parametrize("mode", _BROKEN)
def test_b1_mode_boundary_direct(chat, mode):
    """TEST-185 / SC-185 即使目标已错误地归一化，原问和目标自身仍应独立校验。"""
    correct = "1080p 120Hz" if "120" in "".join(mode.split()) else "1080p 75Hz"
    expected = chain("D2", correct)
    question = expected.question.replace(correct, mode)
    assert broken_b1_token(question)
    resolved = resolve_decision(question)
    assert resolved.missing and not resolved.goals
    assert not consistent_request(expected.model_copy(update={"question": question}))
    bad_goal = expected.goals[0].model_copy(update={"condition": mode})
    assert not consistent_request(expected.model_copy(update={"goals": (bad_goal, *expected.goals[1:])}))
    result = chat.ask(question)
    assert result.outcome.code == "clarify" and chat.view().target is None and not chat.lab.calls


@pytest.mark.parametrize("mode", _BROKEN)
def test_b1_mode_boundary_pending(chat, mode):
    """TEST-185 / SC-185 未给扩展坞时也不能保存破碎模式或通过后续确认取证。"""
    question = f"H1 通过扩展坞同时连接 S1 和 S2，{mode} 可行吗？"
    assert chat.ask(question, followups=True).outcome.code == "clarify"
    assert chat.view().target is None
    follow = chat.ask("D2", followups=True)
    assert not follow.inherited and not follow.outcome.citations and not chat.lab.calls


@pytest.mark.parametrize("mode,code", [
    ("1080p75Hz", "yes"), ("1080 P 75 Hz", "yes"), ("1080p120Hz", "unknown"),
    ("1080p 120 Hz", "unknown"), ("1080p165 Hz", "unknown"),
])
def test_b1_mode_boundary_valid(chat, mode, code):
    """TEST-185 / SC-185 S2 与分辨率之间、数字与单位之间可保留空格。"""
    question = f"H1 通过 D2 同时连接 S1 和 S2 {mode} 可以吗？"
    assert not broken_b1_token(question)
    resolved = resolve_decision(question)
    assert len(resolved.goals) == 4 and consistent_request(resolved)
    result = chat.ask(question, followups=True)
    assert result.outcome.code == code and chat.lab.calls["embedding"] == 4
