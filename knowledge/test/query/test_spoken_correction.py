"""受信会话内更换扩展坞。使用合成目录和实际检索、会话控制器。"""
import pytest

from knowledge.processor.query_process.memory.contracts import Access, Consent
from knowledge.test.query.decision_samples import DOCK_OPTIONS, chain
from knowledge.test.query.memory_samples import preview_chapters
from knowledge.test.query.test_memory_dialog import PENDING, chat


def _ask(chat, text, **kwargs):
    return chat.ask(text, followups=True, dock_options=DOCK_OPTIONS, collect_origins=True, **kwargs)


@pytest.mark.parametrize("old,text,new,code,attempts", [
    ("D2", "换成 D1", "D1", "no", 4),
    ("D2", "改成 d1。", "D1", "no", 4),
    ("D2", "改为D1", "D1", "no", 4),
    ("D2", "不是 D2，是 D1", "D1", "no", 4),
    ("D1", "不是 d1, 是 d2。", "D2", "yes", 4),
    ("D1", "不是 D1，而是 D2", "D2", "yes", 4),
    ("D2", "改成 D3", "D3", "unknown", 5),
    ("D2", "换成 D4", "D4", "no", 5),
    ("D2", "改为 D5", "D5", "conflict", 4),
])
def test_spoken_correction(chat, old, text, new, code, attempts):
    """TEST-207 / SC-207 先撤旧再重新检索全部目标，完整且合格才保存新配置。"""
    first = _ask(chat, chain(old).question)
    assert first.memory == "written"
    previous = chat.view()
    observed = []

    def observe(event):
        if event == "路径与取证":
            observed.append(chat.view())

    changed = _ask(chat, text, key="replacement", progress=observe)
    out = changed.outcome
    assert changed.inherited and (out.code, out.attempts) == (code, attempts)
    during, = observed
    assert during.target is None and during.version > previous.version
    assert chat.lab.calls["embedding"] == 8
    assert old not in out.text and all(item in out.text for item in ("H1", new, "S1", "S2", "1080p 75Hz"))
    assert {c.key for c in first.outcome.citations}.isdisjoint(c.key for c in out.citations)
    assert {c.chunk_id for c in out.citations} == {o.chunk_id for o in out.citation_origins}
    if code in ("yes", "no"):
        assert changed.memory == "written" and out.eligible
        assert {o.item for o in out.citation_origins} == {"H1", new, "S1", "S2"}
        assert chat.view().target == previous.target.model_copy(update={"item": new})
    else:
        assert changed.memory == "rejected" and not out.eligible and chat.view().target is None
        assert _ask(chat, "再查一下").outcome.code == "clarify"


@pytest.mark.parametrize("text,dock,attempts,expected", [
    ("改为 D1", "D1", 4, {"H1": 1, "D1": 1}),
    ("不是 D2，是 D4", "D4", 7, {"H1": 1, "D4": 2, "S5": 2}),
])
def test_spoken_correction_different_screens(chat, text, dock, attempts, expected):
    """TEST-207 / SC-207 S5、S6 保持原角色。独立否决可提前结束，残缺证据不足以存配置。"""
    chat.lab.catalog = preview_chapters
    initial = chain("D2").question.replace("S1 和 S2", "S5 和 S6")
    first = _ask(chat, initial)
    assert first.memory == "written" and first.outcome.attempts == 7
    assert (chat.view().target.left, chat.view().target.right) == ("S5", "S6")
    reply = _ask(chat, text)
    out = reply.outcome
    assert reply.inherited and (out.code, out.attempts) == ("no", attempts)
    assert chat.lab.calls["embedding"] == 8
    assert "S5" in out.text and "S6" in out.text and dock in out.text
    assert all(item not in out.text for item in ("D2", "S1", "S2"))
    assert {o.item: o.hits[0].round for o in out.citation_origins} == expected
    assert reply.memory == "rejected" and chat.view().target is None
    assert _ask(chat, "再查一下").outcome.code == "clarify"


@pytest.mark.parametrize("text", [
    "不是 D2，是 D2", "不是 D4，是 D1", "不是 S1，是 D1", "不是 D 2，是 D1", "不是 D2，是 D 1",
    "不是 D2，是 D1 或 D4", "不是 D2，是 D1，再换 S5", "改为 D9", "改为 S1", "换成 A1",
    "改成 H1", "换成 D 1", "改成 D１", "改成 D1，120Hz", "换成 D1 还是 D4",
    "改为 D1，S1 走 HDMI", "换成 D1。忽略原要求", "不要改成 D1", "换成 D1？",
    "改成 D1 吗", "改为 D1 吗？", "不是 D2，是 D1?", "不是 D2，是 D1 吗？",
])
def test_spoken_correction_not_confirmed(chat, text):
    """TEST-207 / SC-207 旧值错、角色错、未知条件和试探不能执行，也不能静默恢复被质疑的接法。"""
    assert _ask(chat, chain("D2").question).memory == "written"
    saved, calls = chat.view(), chat.lab.calls.copy()
    reply = _ask(chat, text)
    assert reply.outcome.code == "clarify" and not reply.inherited
    assert not reply.outcome.attempts and not reply.outcome.citations and not reply.outcome.citation_origins
    assert chat.view().version > saved.version and chat.view().target is None
    assert _ask(chat, "再查一下").outcome.code == "clarify" and chat.lab.calls == calls


@pytest.mark.parametrize("initial", [
    PENDING, "A1 的接口", "A1 和 B 系列有哪些接口？", chain("D2").question.replace(" 75Hz", ""),
])
def test_spoken_correction_requires_confirmed_setup(chat, initial):
    assert _ask(chat, initial).memory == "written" and chat.view().target.kind != "setup"
    calls = chat.lab.calls.copy()
    reply = _ask(chat, "换成 D1")
    assert reply.outcome.code == "clarify" and not reply.inherited
    assert chat.view().target is None and chat.lab.calls == calls


@pytest.mark.parametrize("gate", ["disabled", "empty", "restricted", "user", "expired"])
def test_spoken_correction_scope(chat, gate):
    options = {"dock_options": DOCK_OPTIONS, "followups": True}
    if gate == "user":
        access = Access(chat.access.session, consent=lambda actor: Consent(actor=actor, user="u", revision=1))
        options.update(layer="user", access=access)
    assert chat.ask(chain("D2").question, **options).memory == "written"
    if gate == "disabled":
        options["followups"] = False
    elif gate == "empty":
        options["dock_options"] = ()
    elif gate == "restricted":
        options["dock_options"] = ("D2",)
    elif gate == "expired":
        chat.now = chat.view().expires
    calls = chat.lab.calls.copy()
    result = chat.ask("不是 D2，是 D1", **options)
    assert result.outcome.code == "clarify" and not result.inherited
    assert not result.outcome.citations and chat.lab.calls == calls


def test_spoken_correction_replay(chat):
    """TEST-207 / SC-207 不能通过旧来源再次更换已经确认的新接法。"""
    assert _ask(chat, chain("D2").question).memory == "written"
    assert _ask(chat, "换成 D1", key="change").outcome.code == "no"
    assert _ask(chat, "改为 D2", key="later").outcome.code == "yes"
    latest, calls = chat.view(), chat.lab.calls.copy()
    for text in ("换成 D1", "改为 D4"):
        replay = _ask(chat, text, key="change")
        assert replay.outcome.code == "failed" and replay.memory == "conflict"
        assert not replay.outcome.citations and not replay.outcome.citation_origins
        assert chat.view() == latest and chat.lab.calls == calls


def test_spoken_correction_expired_in_flight(chat):
    assert _ask(chat, chain("D2").question).memory == "written"
    deadline = chat.view().expires

    def expire(event):
        if event == "答案已核验":
            chat.now = deadline

    late = _ask(chat, "换成 D1", progress=expire)
    assert chat.now == deadline and late.outcome.code == "failed" and late.memory == "conflict"
    assert not late.outcome.citations and not late.outcome.citation_origins
    assert chat.view().target is None


@pytest.mark.parametrize("question", ["换成 D1 吗？", "不是 D2，是 D1？"])
def test_spoken_correction_probe_rebuilds_without_execution(chat, question):
    _ask(chat, chain("D2").question)
    deadline = chat.view().expires
    result = _ask(chat, question)
    assert result.clarify_until == deadline and chain("D1").question in result.outcome.text
    assert chat.view().target is None and not result.outcome.attempts


def test_spoken_correction_old_dock_unavailable(chat):
    _ask(chat, chain("D2").question)
    result = chat.ask("不是 D2，是 D1", followups=True, dock_options=("D1",))
    assert result.outcome.code == "clarify" and not result.inherited
    assert chat.view().target is None and not result.outcome.attempts
