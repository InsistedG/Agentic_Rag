"""只检查本地多轮页持有的目录和解析结果，不启动 HTTP 服务。"""
import pytest

from knowledge.processor.query_process.agent.routing import consistent_request
from knowledge.processor.query_process.agent.service import DecisionService
from knowledge.processor.query_process.memory.contracts import Access, Consent, Source, Target
from knowledge.test.query.decision_samples import DOCK_OPTIONS, DecisionLab, chapters, resolve_decision
from knowledge.test.query.memory_preview import create_preview
from knowledge.test.query.memory_samples import respond
from knowledge.test.query.test_agent_tools import run
from knowledge.test.query.test_memory_dialog import chat


def _question(dock="D2", mode="1080p 75Hz"):
    return f"H1 通过 {dock} 同时连接 S5 和 S6，{mode} 可行吗？"


def _ask(chat, text):
    return chat.ask(text, followups=True, dock_options=DOCK_OPTIONS)


@pytest.mark.parametrize("name,only,manual", [
    ("S5", "hyde", "S5 在 1080p 75Hz 下支持 VGA 输入。"),
    ("S6", "kg", "S6 在 1080p 75Hz 下支持 HDMI 输入。"),
])
def test_replan_catalog_manuals(isolated, monkeypatch, name, only, manual):
    """TEST-187 / SC-187 原片仅来自对应渠道。新增目录不改变其他合成手册和单轮目录。"""
    app = create_preview(monkeypatch, "http://127.0.0.1:18765")
    try:
        catalog = app.state.lab.catalog
        for channel in ("embedding", "hyde", "kg", "web"):
            for old in ("H1", *DOCK_OPTIONS, "S1", "S2", "A1", "B1", "B2", "C1", "D6"):
                assert catalog(old, channel) == chapters(old, channel)
            assert DecisionLab().catalog(name, channel) == []
            assert catalog(name, channel) == ([manual] if channel == only else [])
    finally:
        app.state.memory.provider.close()


@pytest.mark.parametrize("dock", ["D1", "D2", "D3", "D4", "D5"])
@pytest.mark.parametrize("mode", ["1080p 75Hz", "1080p 120Hz", "2160p 75Hz"])
def test_replan_catalog_roles(chat, monkeypatch, dock, mode):
    """TEST-187 / SC-187 核对进入决策服务的型号、角色与条件，不给旧目录伪造新手册。"""
    seen = []
    original = DecisionService.respond

    def capture(service, intent):
        seen.append(intent)
        return original(service, intent)

    monkeypatch.setattr(DecisionService, "respond", capture)
    result = _ask(chat, _question(dock, mode))
    intent, = seen
    assert intent.items == ("H1", dock, "S5", "S6") and intent.question == _question(dock, mode)
    assert intent.conditions == ("同时", mode) and consistent_request(intent)
    assert [(entity.mention, entity.role) for entity in intent.entities] == [
        ("H1", "product"), (dock, "accessory"), ("S5", "product"), ("S6", "product")]
    assert [(goal.item, goal.attribute, goal.condition) for goal in intent.goals] == [
        ("H1", "双路输出", mode), (dock, "HDMI 与 VGA 同时输出", mode),
        ("S5", "VGA 输入", mode), ("S6", "HDMI 输入", mode)]
    assert result.outcome.code != "yes" and chat.view().target is None


@pytest.mark.parametrize("dock,mode,missing,kind", [
    ("D2", "1080p", "刷新率", "pending_mode"),
    ("D4", "120Hz", "分辨率", "pending_mode"),
    ("扩展坞", "1080p 75Hz", "扩展坞型号", "pending"),
    ("扩展坞", "2160p 120Hz", "扩展坞型号", "pending"),
])
def test_replan_catalog_pending(chat, dock, mode, missing, kind):
    """TEST-187 / SC-187 缺单一条件时仅澄清，口语问句保留新屏幕对与原目标。"""
    question = f"请问，h1 经 {dock} 同时接 s5 和 s6，{mode.replace('Hz', ' 赫兹')} 能用吗？"
    first = _ask(chat, question)
    assert first.outcome.code == "clarify" and missing in first.outcome.text
    assert not first.outcome.attempts and not first.outcome.citations and not chat.lab.calls
    assert chat.view().target == Target(kind=kind, host="H1", item="" if kind == "pending" else dock,
                                        left="S5", right="S6", mode=mode)


@pytest.mark.parametrize("bad", [
    _question("D6"), _question("扩展坞", "75Hz"), _question("D2", ""),
    _question().replace("S5 和 S6", "S6 和 S5"), _question().replace("S6", "S2"),
    _question().replace("S5", "S1"), _question().replace("S6", "S5"),
    _question("扩展坞").replace("S5", "S1"), _question("D2", "1080p").replace("S6", "S2"),
    _question().replace("S5", "S 5"), _question().replace("H1", "H2"),
    _question().replace("同时", "不同时"), _question() + "还要支持 HDR",
    _question("D2", "1080p7 5Hz"), _question("D2", "1080p 75Hz 或 120Hz"),
])
def test_replan_catalog_mismatch(chat, bad):
    """TEST-187 / SC-187 不承接屏幕混用、缺多项、非法数值、额外条件或目录外设备。"""
    result = _ask(chat, bad)
    assert result.outcome.code == "clarify" and not result.inherited and not result.outcome.attempts
    assert not result.outcome.citations and chat.view().target is None and not chat.lab.calls


def test_replan_catalog_scope(chat):
    """TEST-187 / SC-187 原解析器、默认入口、用户层和无记忆调用不启用新增屏幕对。"""
    text = _question()
    assert not resolve_decision(text).goals
    access = Access(chat.access.session, consent=lambda actor: Consent(actor=actor, user="u", revision=1))
    for reply in (chat.ask(text), chat.ask(text, layer="user", access=access, followups=True),
                  respond(None, None, Source(user="u", assistant="a"), text, run(), followups=True)):
        assert reply.outcome.code == "clarify" and not reply.outcome.attempts
    assert chat.view().target is None and chat.manager.read(access, layer="user").target is None
    assert not chat.lab.calls
