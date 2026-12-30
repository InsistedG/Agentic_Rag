"""受信目录下的口语试探。真实对话服务、内存 Provider、受控时钟与合成检索客户端。"""
import pytest

from knowledge.test.query.decision_samples import DOCK_OPTIONS, chain
from knowledge.test.query.test_memory_dialog import PENDING, chat
from knowledge.test.query.test_spoken_fill import _PAIR, _RATE, _RESOLUTION, _ask


_CASES = [
    (PENDING, "D2 吗", "D2", "扩展坞", "yes"),
    (_PAIR, "是 B2 吗", "B2", "对比型号", "facts"),
    (_RATE, "75 赫兹吗", "75Hz", "刷新率", "yes"),
    (_RESOLUTION, "分辨率为 1080p 吗", "1080p", "分辨率", "yes"),
]


def _clarification(reply):
    assert reply.outcome.code == "clarify" and not reply.inherited
    assert not reply.outcome.attempts and not reply.outcome.citations and not reply.outcome.eligible


@pytest.mark.parametrize("initial,probe,plain,label,code", _CASES)
@pytest.mark.parametrize("suffix", ["", "？"])
def test_spoken_probe_confirm(chat, initial, probe, plain, label, code, suffix):
    """TEST-206 / SC-206 有无问号都只澄清，保留原来源与期限，随后明确回复才重新检索。"""
    assert _ask(chat, initial).memory == "written"
    pending = chat.view()
    chat.now += 100
    answer = _ask(chat, probe + suffix)
    _clarification(answer)
    assert answer.memory == "unchanged" and chat.view() == pending
    assert answer.clarify_until == pending.expires and answer.version == pending.version
    assert label in answer.outcome.text and plain in answer.outcome.text and not chat.lab.calls
    confirmed = _ask(chat, plain)
    assert confirmed.inherited and confirmed.outcome.code == code
    items = {"A1", "B2"} if code == "facts" else {"H1", "D2", "S1", "S2"}
    assert confirmed.outcome.attempts == chat.lab.calls["embedding"] == len(items)
    assert {c.text.split()[0] for c in confirmed.outcome.citations} == items
    if code == "facts":
        assert chat.view().target is None
    else:
        target = chat.view().target
        assert target.kind == "setup" and target.item == "D2" and target.mode == "1080p 75Hz"


@pytest.mark.parametrize("initial,probe,plain,label,code", _CASES)
def test_spoken_probe_expiry(chat, initial, probe, plain, label, code):
    """TEST-206 / SC-206 在到期前一秒重复试探不续期，同一来源不能重放，到点不再补全。"""
    _ask(chat, initial)
    pending = chat.view()
    chat.now = pending.expires - 1
    for key, suffix in (("probe1", "？"), ("probe2", "")):
        answer = _ask(chat, probe + suffix, key=key)
        _clarification(answer)
        assert answer.clarify_until == pending.expires and chat.view() == pending
        assert _ask(chat, plain, key=key).memory == "conflict" and chat.view() == pending
    chat.now = pending.expires
    _clarification(_ask(chat, plain))
    assert chat.view().target is None and not chat.lab.calls


@pytest.mark.parametrize("probe", ["更正为 D1 吗？", "更正为 D1 吗", "D1 吗？", "型号是 D1 吗"])
def test_spoken_probe_confirmed(chat, probe):
    """TEST-206 / SC-206 质疑已确认接法时先停用旧配置，提示完整新问句，不能自动执行更正。"""
    assert _ask(chat, chain("D2").question).memory == "written"
    old, calls = chat.view(), chat.lab.calls.copy()
    chat.now = old.expires - 1
    reply = _ask(chat, probe)
    _clarification(reply)
    assert reply.memory == "forgotten" and reply.clarify_until == old.expires
    assert chain("D1").question in reply.outcome.text and "D2" not in reply.outcome.text
    assert chat.view().target is None and chat.view().version > old.version
    _clarification(_ask(chat, "再查一下"))
    _clarification(_ask(chat, "D1"))
    assert chat.lab.calls == calls
    result = _ask(chat, chain("D1").question)
    assert result.outcome.code == "no" and not result.inherited
    assert chat.lab.calls["embedding"] == calls["embedding"] + 4


@pytest.mark.parametrize("initial,probe,plain", [
    (PENDING, "是 B2 吗？", "D2"), (PENDING, "D9 吗", "D2"),
    (PENDING, "D 2 吗？", "D2"), (PENDING, "D2 吗？换成 120Hz", "D2"),
    (_PAIR, "D2 吗？", "B2"), (_PAIR, "是 B2 还是 B1 吗？", "B2"),
    (_RATE, "7 5 赫兹吗？", "75Hz"), (_RATE, "分辨率为 1080p 吗", "75Hz"),
    (_RATE, "75 赫兹吗？还是 120Hz", "75Hz"), (_RESOLUTION, "75 赫兹吗？", "1080p"),
    (_RESOLUTION, "分辨率为 1080p 吗？再加一台", "1080p"),
])
def test_spoken_probe_mismatch(chat, initial, probe, plain):
    """TEST-206 / SC-206 错位、越目录、拆散或多项条件一律不保留待补目标，禁止截取局部值。"""
    assert _ask(chat, initial).memory == "written"
    _clarification(_ask(chat, probe))
    assert chat.view().target is None
    _clarification(_ask(chat, plain))
    assert not chat.lab.calls


@pytest.mark.parametrize("enabled,options", [(False, DOCK_OPTIONS), (True, ("D1",))])
def test_spoken_probe_gate(chat, enabled, options):
    """TEST-206 / SC-206 关闭多轮补充或当前目录已收窄时不得承接旧型号。"""
    _ask(chat, PENDING)
    result = chat.ask("D2 吗？", followups=enabled, dock_options=options)
    _clarification(result)
    assert chat.view().target is None and not chat.lab.calls
