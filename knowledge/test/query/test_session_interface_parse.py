"""TEST-258 / SC-258 会话接口目录仅在启用补充时处理完整提问和有界追问。"""
import pytest

from knowledge.processor.query_process.agent.routing import consistent_request, route
from knowledge.processor.query_process.memory.contracts import Access, Consent, Source, Target
from knowledge.test.query.decision_samples import DOCK_OPTIONS, resolve_decision
from knowledge.test.query.memory_samples import resolve_preview, respond
from knowledge.test.query.test_agent_tools import run
from knowledge.test.query.test_memory_dialog import chat


def _ask(chat, text):
    return chat.ask(text, followups=True, dock_options=DOCK_OPTIONS)


@pytest.mark.parametrize("question,items", [
    ("A1 接口有哪些？", ("A1",)), ("请问　b1 的 端口 有几个？", ("B1",)),
    ("B2 都有哪些接口", ("B2",)), ("C1 的端口有哪些", ("C1",)), ("T1 接口有什么", ("T1",)),
    ("A1 与 B2 的接口有什么区别？", ("A1", "B2")), ("b2 和 a1 分别有哪些端口", ("B2", "A1")),
    ("对比 B1、B2 的接口", ("B1", "B2")),
])
def test_session_interface_parse_roles(question, items):
    intent = resolve_preview(question)
    assert intent.items == items and consistent_request(intent)
    assert route(intent).path == ("fast" if len(items) == 1 else "agentic")
    assert all(e.role == "product" for e in intent.entities)
    assert [(g.item, g.attribute, g.condition) for g in intent.goals] == [(n, "接口", "") for n in items]


@pytest.mark.parametrize("name", ["A1", "B1", "B2"])
def test_session_interface_parse_single_rechecks(chat, name):
    first = _ask(chat, f"{name} 接口有哪些？")
    assert first.outcome.code == "facts" and first.memory == "written"
    assert chat.view().target == Target(kind="single", item=name)
    again = _ask(chat, "它有哪些接口？")
    assert again.inherited and again.outcome.code == "facts"
    assert first.outcome.text == again.outcome.text and name in first.outcome.text
    assert first.outcome.citations[0].key != again.outcome.citations[0].key
    assert chat.lab.calls["embedding"] == 2


@pytest.mark.parametrize("text", ["A1 与 B2 的接口有什么区别？", "请问 b2 和 A1 的端口有何区别？"])
def test_session_interface_parse_comparison(chat, text):
    result = _ask(chat, text)
    assert result.outcome.code == "facts" and result.outcome.attempts == 2
    assert len(result.outcome.citations) == 2
    assert all(item + " · 原片" in result.outcome.text for item in ("A1", "B2"))
    assert chat.view().target is None
    assert _ask(chat, "再查一下").outcome.code == "clarify"
    assert chat.lab.calls["embedding"] == 2


@pytest.mark.parametrize("text", [
    "对比 A1 接口", "对比 b2 的端口有哪些？", "A1 接口有什么区别？", "A1 分别有哪些接口",
    "对比 B1 和 B1 的接口", "A1 与 a1 的接口对比",
])
def test_session_interface_parse_missing_partner(chat, text):
    result = _ask(chat, text)
    assert result.outcome.code == "clarify" and "另一" in result.outcome.text
    assert not result.outcome.attempts and not result.outcome.citations
    assert chat.view().target is None and not chat.lab.calls


@pytest.mark.parametrize("text", [
    "A1 与 B3 的接口有什么区别？", "D2 接口有哪些？", "A1 和 B2 的接口及供电有何区别？",
    "A1 的接口有哪些？还要 HDR", "A1 和 B2 和 B1 的接口", "A1 或 B2 接口对比",
    "A 1 的接口有哪些", "A1 的接 口", "A1 和 B 系列的接口和重量", "B 系列和 A1 的接 口",
])
def test_session_interface_parse_out_of_scope(chat, text):
    result = _ask(chat, text)
    assert result.outcome.code == "clarify" and not result.outcome.attempts
    assert not result.outcome.citations and chat.view().target is None
    assert _ask(chat, "B2").outcome.code == "clarify" and not chat.lab.calls


@pytest.mark.parametrize("choice", ["B1", "B2"])
def test_session_interface_parse_pending_series(chat, choice):
    first = _ask(chat, "请问 A1、B 系列有几个接口？")
    assert first.outcome.code == "clarify" and first.memory == "written"
    pending = Target(kind="pending_compare", item="A1", options=("B1", "B2"))
    assert chat.view().target == pending
    assert _ask(chat, choice + "？").outcome.code == "clarify"
    assert chat.view().target == pending and not chat.lab.calls
    answer = _ask(chat, choice)
    assert answer.inherited and answer.outcome.code == "facts"
    assert all(n + " · 原片" in answer.outcome.text for n in ("A1", choice))
    assert chat.lab.calls["embedding"] == 2 and chat.view().target is None


@pytest.mark.parametrize("text", ["A1 接口有哪些？", "A1 与 B2 的接口有什么区别？"])
def test_session_interface_parse_scope(chat, text):
    assert not resolve_decision(text).goals
    access = Access(chat.access.session, consent=lambda actor: Consent(actor=actor, user="u", revision=1))
    for reply in (chat.ask(text), chat.ask(text, layer="user", access=access, followups=True),
                  respond(None, None, Source(user="u", assistant="a"), text, run(), followups=True)):
        assert reply.outcome.code == "clarify" and not reply.outcome.attempts
    assert chat.view().target is None and chat.manager.read(access, layer="user").target is None
    assert not chat.lab.calls
