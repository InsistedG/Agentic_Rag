"""多轮页双屏首问只规范化完整可解释的接法。"""
import pytest

from knowledge.processor.query_process.memory.contracts import Access, Consent, Source, Target
from knowledge.test.query.decision_samples import DOCK_OPTIONS
from knowledge.test.query.memory_samples import respond
from knowledge.test.query.test_agent_tools import run
from knowledge.test.query.test_memory_dialog import chat


def _ask(chat, text):
    return chat.ask(text, followups=True, dock_options=DOCK_OPTIONS)


@pytest.mark.parametrize("dock,code,clips", [
    ("D1", "no", 4), ("D2", "yes", 4), ("D3", "unknown", 3),
    ("D4", "no", 4), ("D5", "conflict", 5),
])
def test_spoken_question_docks(chat, dock, code, clips):
    """TEST-182 / SC-182 目录内逐个型号求证，保留四个设备、模式与各自结论。"""
    result = _ask(chat, f"请问，h1 经 {dock.lower()} 同时接 s1 和 s2，1080 P 75 赫兹能用吗？")
    assert result.outcome.code == code and not result.inherited
    assert len(result.outcome.citations) == clips and chat.lab.calls["embedding"] == 4
    assert all(item in result.outcome.text for item in ("H1", dock, "S1", "S2", "1080p 75Hz"))
    if code in ("yes", "no"):
        assert chat.view().target == Target(kind="setup", host="H1", item=dock, left="S1",
                                           right="S2", mode="1080p 75Hz")
    else:
        assert chat.view().target is None


@pytest.mark.parametrize("text,dock,mode,missing,fill,expected,code", [
    ("请问 H1 通过 D2 同时连接 S1 和 S2，1080p 可行吗？",
     "D2", "1080p", "刷新率", "75Hz", "1080p 75Hz", "yes"),
    ("H1经D1同时接S1和S2，75赫兹",
     "D1", "75Hz", "分辨率", "1080p", "1080p 75Hz", "no"),
    ("请问,H1经D2同时接S1和S2,120 赫兹可以吗?",
     "D2", "120Hz", "分辨率", "1080p", "1080p 120Hz", "unknown"),
    ("H1通过D2同时连接S1和S2 2160p能用吗",
     "D2", "2160p", "刷新率", "75Hz", "2160p 75Hz", "unknown"),
    ("请问 H1 通过扩展坞同时连接 S1 和 S2，1080p 75 hz 能用吗？",
     "", "1080p 75Hz", "扩展坞型号", "D2", "1080p 75Hz", "yes"),
    ("H1经扩展坞同时接S1和S2，1080P 120赫兹能用吗。",
     "", "1080p 120Hz", "扩展坞型号", "D2", "1080p 120Hz", "unknown"),
])
def test_spoken_question_missing(chat, text, dock, mode, missing, fill, expected, code):
    """TEST-182 / SC-182 缺一项只暂存已知条件。补齐后按原数值检索，缺证不套用演示值。"""
    first = _ask(chat, text)
    assert first.outcome.code == "clarify" and missing in first.outcome.text
    assert not first.outcome.citations and not first.outcome.attempts and not chat.lab.calls
    assert chat.view().target == Target(kind="pending_mode" if dock else "pending", item=dock,
                                        host="H1", left="S1", right="S2", mode=mode)
    result = _ask(chat, fill)
    assert result.inherited and result.outcome.code == code
    assert expected in result.outcome.text and chat.lab.calls["embedding"] == 4
    if code == "unknown":
        assert "1080p 75Hz" not in result.outcome.text
        assert not result.outcome.citations and chat.view().target is None


@pytest.mark.parametrize("bad", [
    "H2通过D2同时接S1和S2，1080p75赫兹", "H1通过D0同时接S1和S2，1080p",
    "H1通过D2同时接S2和S1，1080p75赫兹", "H1通过D2同时接S1和S1，1080p",
    "H1通过D2或D1同时接S1和S2，1080p75赫兹", "H1通过D2不同时接S1和S2，1080p75赫兹",
    "H1通过D2同时接S1和S2，1080p75赫兹，S1 还要支持 HDR",
    "H1通过D2同时接S1和S2，1080p75赫兹或120赫兹", "H1通过扩展坞同时接S1和S2，1080p",
    "H1通过D2同时接S1和S2", "H1通过D 2同时接S1和S2，1080p75赫兹",
    "H1通过D2同时接S 1和S2，1080p", "H1通过D2同时接S1和S2，10 80p75赫兹",
    "H1通过D2同时接S1和S2，1080p7 5赫兹", "H1通过D2同时接S1和S2，1080p075赫兹",
    "H1通过D2同时接S1和S2，０８０p", "H1通过D2同时接S1和S2，1080p７５赫兹",
    "H1通过D2同时接S1和S2，99p", "H1通过D2同时接S1和S2，1000赫兹",
    "H1通过D2同时接S1和S2，01080p75赫兹", "H1通过D2同时接S1和S2，1080p-75赫兹",
])
def test_spoken_question_reject(chat, bad):
    """TEST-182 / SC-182 不修补目录外接法、破碎值与缺多项的输入，不丢弃额外限定。"""
    result = _ask(chat, f"请问 {bad} 能用吗？")
    assert result.outcome.code == "clarify" and not result.inherited
    assert not result.outcome.attempts and not result.outcome.citations
    assert chat.view().target is None
    assert _ask(chat, "75Hz").outcome.code == "clarify" and not chat.lab.calls


@pytest.mark.parametrize("mode", [
    "1080p7 5Hz", "1080 P1 20hz", "1080p7\t5赫兹", "1080p 75 H Z", "1080p 75 赫 兹", "75赫\t兹",
])
def test_spoken_question_adjacent_digits(chat, mode):
    """TEST-182 / SC-182 紧跟 p 的刷新率数值及其单位均不可跨空白拼接，短问法同样适用。"""
    result = _ask(chat, f"H1 经 D2 同时接 S1 和 S2，{mode} 可行吗？")
    assert result.outcome.code == "clarify" and not result.outcome.attempts
    assert not result.outcome.citations and not chat.lab.calls and chat.view().target is None


def test_spoken_question_scope(chat):
    """TEST-182 / SC-182 默认入口、显式用户层和无记忆入口均保持原语法。"""
    text = "请问 H1 通过 D2 同时连接 S1 和 S2，1080p 75 赫兹能用吗？"
    access = Access(chat.access.session, consent=lambda actor: Consent(actor=actor, user="u", revision=1))
    default = chat.ask(text, dock_options=DOCK_OPTIONS)
    user = chat.ask(text, layer="user", access=access, followups=True, dock_options=DOCK_OPTIONS)
    single = respond(None, None, Source(user="u", assistant="a"), text, run(), followups=True)
    for reply in (default, user, single):
        assert reply.outcome.code == "clarify" and not reply.outcome.attempts
    assert chat.view().target is None and chat.manager.read(access, layer="user").target is None
    assert not chat.lab.calls


@pytest.mark.parametrize("flag", [1, "false"])
def test_spoken_question_flag(chat, flag):
    """TEST-182 / SC-182 非布尔值不能启用本机会话的首问扩展。"""
    result = chat.ask("请问 H1 经 D2 同时接 S1 和 S2，1080p 75 赫兹能用吗？", followups=flag)
    assert result.outcome.code == "clarify" and not result.outcome.attempts
    assert chat.view().target is None and not chat.lab.calls
