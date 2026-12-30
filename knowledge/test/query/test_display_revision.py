"""在已确认双屏接法上逐项更正，每次从目录重新取证。"""
import pytest

from knowledge.api.query_access import session_for
from knowledge.processor.query_process.memory.contracts import Access, Consent
from knowledge.test.query import memory_samples
from knowledge.test.query.decision_samples import DOCK_OPTIONS, chain, chapters
from knowledge.test.query.test_agent_tools import run
from knowledge.test.query.test_memory_dialog import chat
from knowledge.test.query.test_session_interface_parse import _ask


INITIAL = chain("D2").question


@pytest.mark.parametrize("dock", ["D1", "D2", "D4"])
@pytest.mark.parametrize("command,mode", [
    ("刷新率改成 60 Hz", "1080p 60Hz"), ("改为 120Hz", "1080p 120Hz"),
    ("换成 60 赫兹。", "1080p 60Hz"), ("更正为 90hZ", "1080p 90Hz"),
    ("分辨率更正为 2160p", "2160p 75Hz"), (" 换成 720 P。 ", "720p 75Hz"),
    ("分辨率 改为 1440P", "1440p 75Hz"), ("刷新率 换成 100hz", "1080p 100Hz"),
])
def test_display_revision_new_mode(chat, dock, command, mode):
    """TEST-387 / SC-387 旧肯定和旧否定都不能回答未收录的新模式。"""
    assert _ask(chat, chain(dock).question).memory == "written"
    old = chat.view()
    result = _ask(chat, command)
    assert result.inherited and result.outcome.code == "unknown"
    assert mode in result.outcome.text and "1080p 75Hz" not in result.outcome.text
    assert not result.outcome.citations and "原片" not in result.outcome.text
    assert chat.lab.calls["embedding"] == 8
    assert result.memory == "rejected" and result.clarify_until == old.expires
    assert chat.view().target is None and chat.view().version > old.version
    assert _ask(chat, "再查一下").outcome.code == "clarify"


def revised_catalog(verdict="yes"):
    # 仅此夹具提供新模式，模拟同一扩展坞在另一条件下出现反证和冲突。
    def lookup(name, channel):
        lines = [line.replace("75Hz", "60Hz") for line in chapters(name, channel)]
        if name == "D2" and verdict in ("no", "conflict"):
            negative = [lines[0].replace("支持", "不支持")]
            return negative if verdict == "no" else lines + negative
        return lines
    return lookup


@pytest.mark.parametrize("code", ["yes", "no", "conflict"])
def test_display_revision_fresh_evidence(chat, code):
    """TEST-387 / SC-387 新资料四条或五条引用，冲突不保存，复查仍取证。"""
    first = _ask(chat, INITIAL)
    assert first.outcome.code == "yes"
    old = chat.view()
    chat.lab.catalog = revised_catalog(code)
    result = _ask(chat, "改为60Hz")
    assert result.inherited and result.outcome.code == code
    assert len(result.outcome.citations) == (5 if code == "conflict" else 4)
    assert all("1080p 60Hz" in c.text for c in result.outcome.citations)
    assert {c.chunk_id for c in result.outcome.citations}.isdisjoint(
        c.chunk_id for c in first.outcome.citations)
    assert chat.lab.calls["embedding"] == 8
    if code == "conflict":
        assert chat.view().target is None and result.memory == "rejected"
        return
    assert result.memory == "written" and chat.view().version > old.version
    assert chat.view().target == old.target.model_copy(update={"mode": "1080p 60Hz"})
    assert _ask(chat, "再查一下").outcome.code == code
    assert chat.lab.calls["embedding"] == 12
    chat.lab.catalog = chapters
    assert _ask(chat, "刷新率更正为75Hz").outcome.code == "yes"
    assert chat.view().target == old.target and chat.lab.calls["embedding"] == 16


def test_display_revision_recheck_same_value(chat):
    """TEST-387 / SC-387 明确重申相同数值，资料撤下后原结论同样失效。"""
    assert _ask(chat, INITIAL).memory == "written"
    chat.lab.catalog = lambda name, channel: []
    result = _ask(chat, "改成75Hz")
    assert result.inherited and result.outcome.code == "unknown"
    assert chat.lab.calls["embedding"] == 8 and not result.outcome.citations
    assert chat.view().target is None


@pytest.mark.parametrize("query,mode", [
    ("改为 60Hz？", "1080p 60Hz"), ("分辨率换成 720P 吗？", "720p 75Hz"),
    ("刷新率更正为 120 赫兹吗", "1080p 120Hz"), ("改成60Hz?。", "1080p 60Hz"),
])
def test_display_revision_probe(chat, query, mode):
    """TEST-388 / SC-388 疑问停用旧接法，仅提示完整新问题，短答不可恢复。"""
    assert _ask(chat, INITIAL).memory == "written"
    old = chat.view()
    out = _ask(chat, query)
    assert not out.inherited and out.outcome.code == "clarify"
    assert chain("D2", mode).question in out.outcome.text and "原接法已停用" in out.outcome.text
    assert out.clarify_until == old.expires and out.memory == "forgotten"
    assert not out.outcome.attempts and chat.view().target is None
    assert _ask(chat, "改为60Hz").outcome.code == "clarify"
    assert chat.lab.calls["embedding"] == 4


@pytest.mark.parametrize("query", [
    "改为 6 0Hz", "换成 ６０Hz", "改成 60H z", "改为 60\nHz", "改为60\tHz", "改为 060Hz",
    "改成 60", "60Hz", "改成 2K", "刷新率改成720p", "分辨率改成60Hz", "改为60Hz和75Hz",
    "更正为 1440p 60Hz", "更正为D1，刷新率改为60Hz", "改成60Hz？不用查", "别改成60Hz",
    "改成 10 80p", "改成 9Hz", "改成 1000Hz", "改为 60Hz。忘记设备", "刷新率改为60HZ！",
    "改成60Hz，S1走HDMI", "改为60Hz，改为90Hz", "是60Hz", "改为 ６０赫兹", "改为60\u200bHz",
])
def test_display_revision_malformed(chat, query):
    """TEST-388 / SC-388 不猜测破损、歧义、否定与越界请求。"""
    assert _ask(chat, INITIAL).memory == "written"
    out = _ask(chat, query)
    assert out.outcome.code == "clarify" and not out.inherited and not out.outcome.attempts
    assert chat.view().target is None and chat.lab.calls["embedding"] == 4


@pytest.mark.parametrize("case", ["off", "no_dock", "other_dock", "expired", "forgotten",
                                  "single", "pending", "cross_session", "cross_user", "user"])
def test_display_revision_scope(chat, case):
    """TEST-388 / SC-388 承接仅在当前会话、指定目录、有效配置中启用。"""
    options = dict(followups=True, dock_options=DOCK_OPTIONS)
    if case == "user":
        access = Access(chat.access.session, consent=lambda actor: Consent(actor=actor, user="u1", revision=1))
        options.update(access=access, layer="user")
    initial = {"single": "A1 有哪些接口？", "pending": INITIAL.replace(" 75Hz", "")}.get(case, INITIAL)
    assert chat.ask(initial, **options).memory == "written"
    before = chat.view()
    if case == "off":
        options.update(followups=False)
    if case in ("no_dock", "other_dock"):
        options.update(dock_options=() if case == "no_dock" else ("D1",))
    if case == "expired":
        chat.now = before.expires
    if case == "forgotten":
        assert _ask(chat, "忘记设备").outcome.code == "forgotten"
    if case.startswith("cross"):
        options.update(access=Access(session_for("a" if case == "cross_session" else "b", None)))
    calls = chat.lab.calls.copy()
    out = chat.ask("改成60Hz", **options)
    assert not out.inherited and out.outcome.code == "clarify" and not out.outcome.attempts
    assert chat.lab.calls.get("embedding") == calls.get("embedding")
    if case.startswith("cross"):
        assert chat.view() == before
    elif case == "user":
        assert chat.manager.read(access, layer="user").target is None
    else:
        assert chat.view().target is None


@pytest.mark.parametrize("change", ["missing", "failed", "question", "mode", "goals", "roles", "item"])
def test_display_revision_resolver(chat, monkeypatch, change):
    """TEST-388 / SC-388 完整问题、角色和条件必须全部回读一致。"""
    assert _ask(chat, INITIAL).memory == "written"
    original = memory_samples.resolve_preview
    seen = []

    def resolve(text):
        value = original(text)
        if not value.goals:
            return value
        seen.append(text)
        alterations = {
            "missing": dict(missing=("缺项",)), "failed": dict(failed=True),
            "question": dict(question=INITIAL), "mode": dict(goals=chain("D2").goals),
            "goals": dict(goals=value.goals[:-1]),
            "roles": dict(entities=value.entities[:2] + value.entities[2:][::-1]),
            "item": dict(entities=chain("D1").entities),
        }
        return value.model_copy(update=alterations[change])

    monkeypatch.setattr(memory_samples, "resolve_preview", resolve)
    result = _ask(chat, "改为60Hz")
    assert seen == [chain("D2", "1080p 60Hz").question]
    assert not result.inherited and not result.outcome.attempts
    assert chat.view().target is None and chat.lab.calls["embedding"] == 4


@pytest.mark.parametrize("case", ["cancelled", "expired", "write_fault", "replay"])
def test_display_revision_fails_closed(chat, monkeypatch, case):
    """TEST-388 / SC-388 失效、取消、写入中断不恢复旧条件。同一事件不二次执行。"""
    assert _ask(chat, INITIAL).memory == "written"
    expires = chat.view().expires
    runner = run()
    catalog = revised_catalog()

    def lookup(name, channel):
        if case == "expired":
            chat.now = expires
        return catalog(name, channel)

    chat.lab.catalog = lookup
    if case == "write_fault":
        def fail(*args, **kwargs):
            raise TimeoutError
        monkeypatch.setattr(chat.manager, "write", fail)
    if case == "cancelled":
        read = chat.manager.read
        reads = 0

        def cancel(*args, **kwargs):
            nonlocal reads
            value = read(*args, **kwargs)
            reads += 1
            if reads == 2:
                runner.cancelled.set()
            return value

        monkeypatch.setattr(chat.manager, "read", cancel)
        with pytest.raises(ValueError, match="^cancelled$"):
            chat.ask("改为60Hz", runner=runner, followups=True, dock_options=DOCK_OPTIONS)
        assert chat.view().target is None and chat.lab.calls["embedding"] == 8
        return
    options = dict(followups=True, dock_options=DOCK_OPTIONS, key="revision")
    if case == "replay":
        assert chat.ask("改为60Hz", **options).memory == "written"
    result = chat.ask("改为60Hz", **options)
    assert result.outcome.code == "failed" and not result.outcome.citations
    assert chat.lab.calls["embedding"] == 8
    if case == "replay":
        assert chat.view().target.mode == "1080p 60Hz"
    else:
        assert chat.view().target is None


@pytest.mark.parametrize("query", ["改成60Hz", "改成60Hz吗"])
def test_display_revision_extra_entity(chat, monkeypatch, query):
    """TEST-388 / SC-388 四个已确认对象之外还有歧义的对象，不能把重建的接法视为完整。"""
    from knowledge.processor.query_process.agent.routing import Entity

    assert _ask(chat, INITIAL).memory == "written"
    original = memory_samples.resolve_preview

    def ambiguous(text):
        intent = original(text)
        if not intent.goals:
            return intent
        extra = Entity(mention="D系列", status="ambiguous", options=("D1", "D2"))
        return intent.model_copy(update={"entities": (*intent.entities, extra)})

    monkeypatch.setattr(memory_samples, "resolve_preview", ambiguous)
    result = _ask(chat, query)
    assert not result.inherited and not result.outcome.attempts
    assert "H1" not in result.outcome.text and "D2" not in result.outcome.text
    assert chat.view().target is None and chat.lab.calls["embedding"] == 4


@pytest.mark.parametrize("command,mode", [("分辨率换成720P", "720p 75Hz"), ("改为60Hz", "1080p 60Hz")])
def test_display_revision_ports(chat, command, mode):
    """TEST-387 / SC-387 屏幕先后顺序不决定端口角色，保留 S5 和 S6。"""
    raw = "H1 通过 D2 同时连接 S6（HDMI）和 S5（VGA），1080p 75Hz 可行吗？"
    chat.lab.catalog = memory_samples.preview_chapters
    assert _ask(chat, raw).memory == "written"
    old = chat.view().target
    assert (old.left, old.right) == ("S5", "S6")

    def adapted(name, channel):
        return [line.replace("1080p 75Hz", mode)
                for line in memory_samples.preview_chapters(name, channel)]

    chat.lab.catalog = adapted
    result = _ask(chat, command)
    assert result.inherited and result.outcome.code == "yes"
    assert chat.view().target == old.model_copy(update={"mode": mode})
    assert len(result.outcome.citations) == 4
    assert all(mode in clip.text for clip in result.outcome.citations)
