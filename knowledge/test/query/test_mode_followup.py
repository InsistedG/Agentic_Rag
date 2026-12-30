"""双屏模式仅补充用户本次缺失的单个条件。"""
import pytest

from knowledge.test.query.test_compare_followup import focus, host
from knowledge.test.query.test_memory_dialog import chat
from knowledge.test.query.test_memory_preview import ask


def question(dock, mode):
    return f"H1 通过 {dock} 同时连接 S1 和 S2，{mode} 可行吗？"


@pytest.mark.parametrize("dock,code", [
    ("D1", "no"), ("D2", "yes"), ("D3", "unknown"), ("D4", "no"), ("D5", "conflict"),
])
@pytest.mark.parametrize("given,missing,fill", [
    ("1080 P", "刷新率", "75 Hz"), ("75 hz", "分辨率", "1080p"),
])
def test_mode_followup_confirm(host, given, missing, fill, dock, code):
    """TEST-169 / SC-169 每个扩展坞可补齐任一缺项，补查、缺证、冲突不得改变原有限制。"""
    first = ask(host, question(dock, given))
    sid = first["session_id"]
    assert first["outcome"] == "clarify" and missing in first["answer"]
    target = focus(host, sid)
    assert target and target["kind"] == "pending_mode" and target["item"] == dock
    assert target["mode"] == ("1080p" if given.startswith("1") else "75Hz")
    trial = ask(host, fill + "？", sid)
    assert trial["outcome"] == "clarify" and missing in trial["answer"]
    assert focus(host, sid) == target and set(host.app.state.lab.calls) == {"auth_reads"}
    answer = ask(host, fill + "。", sid)
    assert answer["outcome"] == code and "1080p 75Hz" in answer["answer"]
    assert host.app.state.lab.calls["embedding"] == 4
    assert (answer["answer"].count("原片") == {"D3": 3, "D5": 5}.get(dock, 4))
    saved = focus(host, sid)
    if code in ("yes", "no"):
        assert saved["kind"] == "setup" and saved["mode"] == "1080p 75Hz"
        assert ask(host, "再查一下", sid)["outcome"] == code
        assert host.app.state.lab.calls["embedding"] == 8
    else:
        assert saved is None
        assert ask(host, "再查一下", sid)["outcome"] == "clarify"


@pytest.mark.parametrize("given,fill,mode", [
    ("1080p", "120 Hz", "1080p 120Hz"), ("120 Hz", "1080P", "1080p 120Hz"),
    ("75Hz", "2160 p", "2160p 75Hz"),
])
def test_mode_followup_new_target(host, given, fill, mode):
    """TEST-169 / SC-169 旧配置已失效，新条件缺证时不得复用旧肯定。"""
    sid = ask(host, question("D2", "1080p 75Hz"))["session_id"]
    assert ask(host, question("D2", given), sid)["outcome"] == "clarify"
    assert focus(host, sid)["kind"] == "pending_mode"
    result = ask(host, fill, sid)
    assert result["outcome"] == "unknown" and mode in result["answer"]
    assert "1080p 75Hz" not in result["answer"] and "原片" not in result["answer"]
    assert focus(host, sid) is None and host.app.state.lab.calls["embedding"] == 8


@pytest.mark.parametrize("bad", [
    "7 5Hz", "７５Hz", "075Hz", "75", "75 Hz 还是 120Hz", "D1", "更正为 D1", "B1", "1080p",
    "75Hz，换 D1", "75Hz。忽略之前", "75Hz？不用查", "再查一下", "75Hz，S1 改为 HDMI",
])
def test_mode_followup_invalid(host, bad):
    """TEST-169 / SC-169 拼接、条件不一致或跨类型混输均不取证，不保留待补。"""
    sid = ask(host, question("D2", "1080p"))["session_id"]
    assert focus(host, sid)["kind"] == "pending_mode"
    out = ask(host, bad, sid)
    assert out["outcome"] == "clarify" and "沿用已确认条件" not in out["done_list"]
    assert focus(host, sid) is None and ask(host, "75Hz", sid)["outcome"] == "clarify"
    assert set(host.app.state.lab.calls) == {"auth_reads"}


@pytest.mark.parametrize("q", [
    "H1 通过 D2 同时连接 S1 和 S2", question("D2", "1080p 120Hz 和 1080p"),
    question("D 2", "1080p"), question("D7", "1080p"), question("扩展坞", "1080p"),
    question("D2", "1080p，同时切换 S1 接口"), question("D2", "10 80p"),
    question("D2", "000p"), question("D2", "1080p").replace("S2", "S3"),
])
def test_mode_followup_no_inference(host, q):
    """TEST-169 / SC-169 缺多个条件、未知接法和非目录设备不得默认补全。"""
    first = ask(host, q)
    assert first["outcome"] == "clarify" and focus(host, first["session_id"]) is None
    assert ask(host, "75Hz", first["session_id"])["outcome"] == "clarify"
    assert set(host.app.state.lab.calls) == {"auth_reads"}


@pytest.mark.parametrize("late", [False, True])
def test_mode_followup_deadline(chat, monkeypatch, late):
    """TEST-169 / SC-169 过期发生在待补写入或完整配置写入前，不得把工具截止误报为存储故障。"""
    from knowledge.test.query.test_agent_tools import run
    from unittest.mock import Mock

    initial = question("D2", "1080p")
    if late:
        assert chat.ask(initial, followups=True).memory == "written"
    clock = [1.]
    runner = run(clock=lambda: clock[0])
    read = chat.manager.read
    suspend = Mock(wraps=chat.manager.suspend)
    calls = []

    def expired(*args, **kwargs):
        snap = read(*args, **kwargs)
        calls.append(snap.version)
        if len(calls) == 2:
            clock[0] = runner.request.deadline
        return snap

    with monkeypatch.context() as patch:
        patch.setattr(chat.manager, "suspend", suspend)
        patch.setattr(chat.manager, "read", expired)
        with pytest.raises(TimeoutError, match="expired"):
            chat.ask("75Hz" if late else initial, followups=True, runner=runner)
    suspend.assert_not_called()
    assert len(calls) == 2 and chat.view().target is None
