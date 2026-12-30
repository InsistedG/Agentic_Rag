"""TEST-257 / SC-257 仅在完整解释原问后，才允许多轮会话沿用双屏条件。"""
import pytest

from knowledge.processor.query_process.memory.contracts import Target
from knowledge.test.query.decision_samples import DOCK_OPTIONS, chain
from knowledge.test.query.memory_samples import preview_chapters
from knowledge.test.query.test_memory_dialog import PENDING, chat


def _ask(chat, text):
    chat.lab.catalog = preview_chapters
    return chat.ask(text, followups=True, dock_options=DOCK_OPTIONS)


@pytest.mark.parametrize("left,right", [("S1", "S2"), ("S5", "S6")])
@pytest.mark.parametrize("dock,code", [
    ("D1", "no"), ("D2", "yes"), ("D3", "unknown"), ("D4", "no"), ("D5", "conflict"),
])
def test_session_display_parse_docks(chat, left, right, dock, code):
    """TEST-257 / SC-257 两组屏幕使用各自的原片，提前否决时不把残缺配置记入会话。"""
    text = f"请问，h1　经 {dock.lower()} 同时接 {left.lower()} 与　{right}  1080 P 75 赫兹能用吗？"
    reply = _ask(chat, text)
    assert reply.outcome.code == code and not reply.inherited
    assert chat.lab.calls["embedding"] == 4
    if code == "yes" or (code == "no" and left == "S1"):
        assert chat.view().target == Target(kind="setup", host="H1", item=dock, left=left,
                                            right=right, mode="1080p 75Hz")
        assert {clip.text.split()[0] for clip in reply.outcome.citations} == {"H1", dock, left, right}
    else:
        assert chat.view().target is None


@pytest.mark.parametrize("left,right", [("S1", "S2"), ("S5", "S6")])
@pytest.mark.parametrize("dock,mode,missing,fill,expected", [
    ("扩展坞", "1080p 75Hz", "扩展坞型号", "D2", "yes"),
    ("D2", "75Hz", "分辨率", "1080p", "yes"),
    ("D2", "1080p", "刷新率", "75赫兹", "yes"),
    ("D2", "1080p", "刷新率", "120Hz", "unknown"),
])
def test_session_display_parse_supplement(chat, left, right, dock, mode, missing, fill, expected):
    """TEST-257 / SC-257 首轮缺一项只能追问，补充后以原设备、实际模式重新取证。"""
    first = _ask(chat, f"H1通过{dock}同时连接{left}与{right}，{mode}可以吗？")
    assert first.outcome.code == "clarify" and missing in first.outcome.text
    assert not first.outcome.attempts and not first.outcome.citations and not chat.lab.calls
    pending = dock == "扩展坞"
    assert chat.view().target == Target(kind="pending" if pending else "pending_mode", host="H1",
                                        item="" if pending else dock, left=left, right=right, mode=mode)
    reply = _ask(chat, fill)
    assert reply.inherited and reply.outcome.code == expected and chat.lab.calls["embedding"] == 4
    if expected == "yes":
        assert chat.view().target == Target(kind="setup", host="H1", item="D2", left=left,
                                            right=right, mode="1080p 75Hz")
        again = _ask(chat, "再查一下")
        assert again.inherited and again.outcome.code == "yes" and chat.lab.calls["embedding"] == 8
    else:
        assert "1080p 120Hz" in reply.outcome.text and "1080p 75Hz" not in reply.outcome.text
        assert not reply.outcome.citations and chat.view().target is None


def _reject(chat, *texts):
    before = chat.lab.calls.copy()
    for text in texts:
        reply = _ask(chat, text)
        assert reply.outcome.code == "clarify" and not reply.inherited
        assert not reply.outcome.citations and not reply.outcome.attempts
        assert chat.view().target is None and chat.lab.calls == before


@pytest.mark.parametrize("fragment,replacement", [
    ("S2，", "S2"), ("S2，1080p ", "S2"), ("S2，1080p 75Hz", "S21080p"),
    ("S1", "ſ1"), ("S2", "ſ2"), ("同时", "同 时"), ("连接", "连　接"),
    ("通过", "通 过"), ("可行吗", "可 行吗"), ("H1 ", "H1\n"), ("和", "\t和"),
    ("D2", "D6"), ("H1", "H2"), ("D2", "D 2"), ("1080p", "10 80p"),
    ("75Hz", "7 5Hz"), ("S1", "S5"), ("S2", "S6"), ("S1 和 S2", "S6 和 S5"),
    ("S1 和 S2", "S1 和 S1"), ("S1 和 S2，", "S5 和 S6"), ("S1 和 S2，", "S5 与 S6"),
    ("S1 和 S2", "S5 和 S2"), ("可行吗", "且支持 HDR 可行吗"),
])
def test_session_display_parse_reject(chat, fragment, replacement):
    """TEST-257 / SC-257 错位型号、拆词或附加条件无权通过旧语法恢复为有效设备。"""
    bad = chain("D2").question.replace(fragment, replacement)
    _reject(chat, bad, "再查一下", "75Hz", "D2")


@pytest.mark.parametrize("prior", [PENDING, chain("D2").question])
@pytest.mark.parametrize("bad,fill", [
    ("H1 通过扩展坞同时连接 ſ1 和 S2，1080p 75Hz 可行吗？", "D2"),
    ("H1 通过扩展坞同时连接 S1 和 S21080p 75Hz 可行吗？", "D2"),
    ("H1 通过扩展坞同 时连接 S5 和 S6，1080p 75Hz 可行吗？", "D2"),
    ("H1 通过 D2 同时连接 S1 和 S21080p 可行吗？", "75Hz"),
    ("H1 通过 D2 同时连接 S5 和 S675Hz 可行吗？", "1080p"),
    ("H1 通过扩展坞同时连接 S1 与 S2，1080p 可行吗？", "D2"),
])
def test_session_display_parse_discard(chat, prior, bad, fill):
    """TEST-257 / SC-257 坏输入必须使旧目标失效，也不能挂起伪造的新目标。"""
    assert _ask(chat, prior).memory == "written" and chat.view().target is not None
    _reject(chat, bad, fill, "再查一下")
