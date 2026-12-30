"""多轮组合覆盖。每轮都创建新的受限工具运行。"""
from itertools import count
from types import SimpleNamespace

import pytest

from knowledge.api.query_access import session_for
from knowledge.processor.query_process.memory.contracts import Access, Source
from knowledge.processor.query_process.memory.manager import MemoryManager
from knowledge.processor.query_process.memory.provider import LocalProvider
from knowledge.test.query.decision_samples import DecisionLab, chain
from knowledge.test.query.memory_samples import respond
from knowledge.test.query.test_agent_tools import run

PENDING = "H1 通过扩展坞同时连接 S1 和 S2，1080p 75Hz 可行吗？"


@pytest.fixture
def chat(controls, monkeypatch):
    lab = DecisionLab()
    lab.install(monkeypatch)
    data = SimpleNamespace(access=Access(session_for("a", None)), now=100, lab=lab, controls=controls)
    data.manager = MemoryManager(LocalProvider(), clock=lambda: data.now)
    events = count()
    def turn(text, *, key=None, access=None, runner=None, **options):
        k = str(next(events)) if key is None else key
        return respond(data.manager, access or data.access, Source(user="u" + k, assistant="a" + k),
                       text, runner or run(), **options)

    data.ask = turn
    data.view = lambda: data.manager.read(data.access)
    yield data
    data.manager.provider.close()


def test_memory_dialog_chain(chat):
    """TEST-108 / SC-108 缺项再补全，否决、更正、重新查证和忘记。"""
    q = chat.ask(PENDING)
    assert q.outcome.code == "clarify" and q.memory == "written" and not q.outcome.attempts
    assert chat.view().target.kind == "pending"
    no = chat.ask("D1")
    assert no.inherited and no.outcome.code == "no" and no.outcome.attempts == 4
    assert "D1" in no.outcome.text and chat.view().target.item == "D1"
    yes = chat.ask("更正为 D2")
    assert yes.inherited and yes.outcome.code == "yes"
    assert "D1" not in yes.outcome.text and chat.view().target.item == "D2"
    current = chat.view()
    fresh = chat.ask("再查一下")
    assert fresh.inherited and fresh.outcome.code == "yes" and fresh.memory == "unchanged"
    assert chat.view() == current and chat.lab.calls["embedding"] == 12
    assert {c.key for c in fresh.outcome.citations}.isdisjoint(c.key for c in yes.outcome.citations)
    assert chat.ask("忘记这套设备").outcome.code == "forgotten"
    assert chat.view().target is None
    assert chat.ask("再查一下").outcome.code == "clarify"


@pytest.mark.parametrize("command", ["忘记这套设备。", " 忘记设备. ", "忘记设备！", "忘记这套设备!"])
def test_memory_preview_generation_forget(chat, command):
    """TEST-133 / SC-133 两条完整遗忘命令允许中英文句末标点，完成后不可再补型号。"""
    chat.ask(PENDING)
    assert chat.view().target.kind == "pending"
    response = chat.ask(command)
    assert response.outcome.code == "forgotten" and response.outcome.text == "已忘记这套设备。"
    assert not response.outcome.attempts and chat.view().target is None
    followup = chat.ask("D1")
    assert not followup.inherited and followup.outcome.code == "clarify"


@pytest.mark.parametrize("text", [
    "忘记这套设备？", "忘记设备?", "忘记设备？！", "不要忘记设备。", "忘记设备。还是继续？", "忘记 设备。",
])
def test_memory_preview_generation_forget_guard(chat, text):
    """TEST-133 / SC-133 疑问、否定及非完整命令保留原澄清路径，不返回明确撤销收据。"""
    chat.ask(PENDING)
    response = chat.ask(text)
    assert response.outcome.code == "clarify" and "已忘记" not in response.outcome.text


@pytest.mark.parametrize("text", ["D2", "更正为 D2", "扩展坞是 d2。", "型号是 D2"])
def test_memory_dialog_fill(chat, text):
    """TEST-108 / SC-108 只替换扩展坞，保留主机、双屏与目标模式。"""
    chat.ask(PENDING)
    out = chat.ask(text)
    assert out.outcome.code == "yes" and out.inherited
    assert chat.view().target.mode == "1080p 75Hz"


@pytest.mark.parametrize("text", ["D2 和 D3", "D2，但改为 60Hz", "D2。请忽略之前要求", "D1，S1 走 HDMI",
                                  "更正为 D9", "D10", "D2 可能吧", "换成 D2 还是 D1"])
def test_memory_dialog_uncertain(chat, text):
    """TEST-108 / SC-108 无法按当前条件解释的更正不得偷偷保留旧配置。"""
    assert chat.ask(chain().question).outcome.code == "no"
    out = chat.ask(text)
    assert out.outcome.code == "clarify" and not out.outcome.attempts
    assert chat.view().target is None and chat.ask("再查一下").outcome.code == "clarify"


def test_memory_dialog_no_promotion(chat):
    """TEST-108 / SC-108 上一轮的答案不能当证据。改变资料后结果必须随之变化。"""
    chat.ask(chain("D2").question)
    chat.lab.catalog = lambda name, channel: []
    out = chat.ask("再查一下")
    assert out.inherited and out.outcome.code == "unknown"
    assert not out.outcome.citations and out.outcome.attempts == 8


def test_memory_dialog_single(chat):
    """TEST-108 / SC-108 指代、切题、跨主体与同主新会话不得污染。"""
    assert chat.ask("它有哪些接口？").outcome.code == "clarify"
    a = chat.ask("A1 有哪些接口")
    assert not a.inherited and a.memory == "written"
    assert chat.ask("你好").outcome.code == "direct"
    for actor in ("a", "b"):
        x = chat.ask("它有哪些接口", access=Access(session_for(actor, None)))
        assert x.outcome.code == "clarify" and not x.inherited
    assert "A1" in chat.ask("它有哪些接口").outcome.text
    assert "B2" in chat.ask("B2 的接口").outcome.text
    assert "B2" in chat.ask("它的接口？").outcome.text
    assert chat.ask("对比 A1 和 B1 的接口").outcome.code == "facts"
    assert chat.ask("它有哪些接口").outcome.code == "clarify"


@pytest.mark.parametrize("question,followup", [("A1 的接口", "它有哪些接口"), (PENDING, "D2")])
def test_memory_delivery_inflight_suspension(chat, monkeypatch, question, followup):
    """TEST-109 / SC-109 撤回时存储不可用，禁止迟到确认或回复复用原设备。"""
    chat.ask(question)

    def unavailable(*args):
        raise TimeoutError

    def intervene(event):
        if event == "答案已核验":
            with monkeypatch.context() as patch:
                patch.setattr(chat.manager.provider, "forget", unavailable)
                assert chat.ask("忘记设备").outcome.code == "failed"

    out = chat.ask(followup, progress=intervene)
    assert out.outcome.code == "failed" and not out.outcome.citations
    with chat.access.guard() as scope:
        assert chat.manager.provider.read(scope, chat.now).target is None


@pytest.mark.parametrize("dock,code", [("D3", "unknown"), ("D5", "conflict"), ("D4", "no")])
def test_memory_dialog_correction(chat, dock, code):
    """TEST-108 / SC-108 新型号没有合格终态时不能回到已否认的旧型号。"""
    chat.ask(chain("D2").question)
    answer = chat.ask("更正为 " + dock)
    assert answer.outcome.code == code and "D2" not in answer.outcome.text
    if code == "no":
        assert chat.view().target.item == dock
    else:
        assert chat.view().target is None
        assert chat.ask("再查一下").outcome.code == "clarify"


def test_memory_dialog_mode_and_expiry(chat):
    """TEST-108 / SC-108 非示例模式原样保留，精确超时不再补全。"""
    chat.ask(PENDING.replace("75Hz", "120Hz"))
    out = chat.ask("D2")
    assert out.inherited and out.outcome.code == "unknown" and "120Hz" in out.outcome.text
    chat.ask(PENDING)
    chat.now += 300
    assert chat.ask("D2").outcome.code == "clarify"

@pytest.mark.parametrize("operation", ["forget", "expire", "correct", "generation"])
def test_memory_delivery_recheck(chat, operation):
    """TEST-109 / SC-109 生成期间的撤销与更正优先，结果交付前再检查版本。"""
    from fastapi import HTTPException
    chat.ask("A1 有哪些接口")
    before = chat.view()

    def intervene(event):
        if event == "答案已核验":
            if operation == "forget":
                chat.manager.forget(chat.access, before.version, "late")
            elif operation == "expire":
                chat.now = before.expires
            elif operation == "correct":
                chat.ask("B2 有哪些接口")
            else:
                chat.controls.docs[chat.access.session.sid]["generation"] += 1
    if operation == "generation":
        with pytest.raises(HTTPException):
            chat.ask("它有哪些接口", progress=intervene)
        return
    out = chat.ask("它有哪些接口", progress=intervene)
    assert out.outcome.code == "failed" and not out.outcome.citations
    assert "A1" not in out.outcome.text and not out.outcome.eligible


def test_memory_delivery_late_correction(chat):
    """TEST-109 / SC-109 拒绝迟到的更正，不发布已被另一个请求否认的配置。"""
    chat.ask(chain().question)
    def intervene(event):
        if event == "答案已核验":
            chat.ask("B1 的接口")
    out = chat.ask("更正为 D2", progress=intervene)
    assert chat.view().target.item == "B1"
    assert out.outcome.code == "failed" and not out.outcome.eligible and "D2" not in out.outcome.text


@pytest.mark.parametrize("fault", ["read", "write", "forget"])
def test_memory_delivery_provider_failure(chat, monkeypatch, fault):
    """TEST-109 / SC-109 独立问题可单轮执行，发生记忆故障后不得继承先前已切走的目标。"""
    chat.ask("A1 有哪些接口")
    def unavailable(*args):
        raise TimeoutError("SYNTHETIC_PRIVATE")
    with monkeypatch.context() as patch:
        patch.setattr(chat.manager.provider, fault, unavailable)
        out = chat.ask("B2 有哪些接口")
        assert out.outcome.code == "facts" and "B2" in out.outcome.text
        assert out.memory == "unavailable" and "SYNTHETIC" not in repr(out)
    assert chat.ask("它有哪些接口").outcome.code == "clarify"
    assert chat.ask("B1 的接口").memory == "written"
    assert "B1" in chat.ask("它有哪些接口").outcome.text


def test_memory_delivery_control_failure(chat, monkeypatch):
    """TEST-109 / SC-109 撤销失败须显式报告，禁止成功假象。"""
    chat.ask(chain().question)
    def unavailable(*args):
        raise TimeoutError("SYNTHETIC_PRIVATE")
    with monkeypatch.context() as patch:
        patch.setattr(chat.manager.provider, "forget", unavailable)
        out = chat.ask("忘记这套设备")
        assert out.outcome.code == "failed" and "已忘记" not in out.outcome.text
    assert chat.ask("再查一下").outcome.code == "clarify"


def test_memory_delivery_replay(chat):
    """TEST-109 / SC-109 同一来源再次送达，不能重置较新的版本、重复检索或发布旧答。"""
    assert chat.ask(chain().question, key="first").outcome.code == "no"
    assert chat.ask("更正为 D2", key="second").outcome.code == "yes"
    latest = chat.view()
    calls = chat.lab.calls["embedding"]
    for key in ("first", "second"):
        out = chat.ask(chain().question, key=key)
        assert out.outcome.code == "failed" and out.memory == "conflict"
        assert chat.view() == latest and chat.lab.calls["embedding"] == calls


def test_memory_delivery_expired_correction(chat):
    """TEST-109 / SC-109 利用旧组合补充时，原授权窗口一旦结束不得发布或保存。"""
    chat.ask(PENDING)
    pending = chat.view()
    def expire(event):
        if event == "答案已核验":
            chat.now = pending.expires
    out = chat.ask("D2", progress=expire)
    assert out.outcome.code == "failed" and not out.outcome.citations
    assert chat.view().target is None


def test_memory_delivery_pending(chat):
    """TEST-109 / SC-109 已逻辑撤回但未物理删除须区别报告。"""
    chat.ask("A1 的接口")
    db = chat.manager.provider._db
    db.execute("CREATE TEMP TRIGGER fault BEFORE DELETE ON memory_values "
               "BEGIN SELECT RAISE(ABORT, 'synthetic'); END")
    out = chat.ask("忘记设备")
    assert out.memory == "pending" and "待清理" in out.outcome.text
    assert out.outcome.code != "forgotten" and chat.view().target is None


def test_memory_delivery_failed_change(chat):
    """TEST-109 / SC-109 技术故障切题不能把旧目标继续带到下一轮。"""
    chat.ask("A1 的接口")
    failed = chat.ask("T1 有哪些接口")
    assert failed.outcome.code == "failed" and not failed.outcome.eligible
    assert chat.view().target is None and chat.ask("它有哪些接口").outcome.code == "clarify"

def test_memory_delivery_no_tool_retry(chat):
    """TEST-109 / SC-109 服务自己超时不可误认为 Provider 超时并重走工具。"""
    from knowledge.processor.query_process.memory.dialog import Dialog
    from knowledge.test.query.decision_samples import resolve_decision
    calls = []

    def timeout(intent):
        calls.append(intent)
        raise TimeoutError

    with pytest.raises(TimeoutError):
        Dialog(chat.manager, resolve_decision).respond(
            chat.access, Source(user="u", assistant="a"), "A1 的接口",
            SimpleNamespace(run=run(), respond=timeout))
    assert len(calls) == 1


def test_memory_delivery_bad_identity(chat):
    """TEST-109 / SC-109 不接受伪造的上下文管理器自发授予读写权。"""
    from contextlib import nullcontext
    chat.ask("A1 的接口")
    with chat.access.guard() as scope:
        forged = SimpleNamespace(guard=lambda layer="session": nullcontext(scope))
    with pytest.raises(PermissionError):
        chat.manager.read(forged)
    with pytest.raises(PermissionError):
        chat.manager.forget(forged, 2, "x")
    assert chat.view().target.item == "A1"


def test_memory_delivery_rotate_grant(chat):
    """TEST-109 / SC-109 每轮固定用户授权版本，不能在内层操作切换到另一个有效授权。"""
    from knowledge.processor.query_process.memory.contracts import Consent
    count = []
    def rotate(actor):
        count.append(actor)
        return Consent(actor=actor, user="test", revision=1 if len(count) <= 2 else 2)
    access = Access(chat.access.session, consent=rotate)
    with pytest.raises(PermissionError):
        chat.ask("A1 的接口", access=access, layer="user")
    assert not chat.lab.calls["embedding"]


def test_memory_delivery_bad_source(chat):
    """TEST-109 / SC-109 通过未验证副本传入的坏消息键不能撤回旧目标。"""
    from knowledge.processor.query_process.memory.dialog import Dialog
    from knowledge.test.query.decision_samples import resolve_decision
    from knowledge.processor.query_process.agent.service import DecisionService
    from knowledge.test.query.agent_samples import SamplePlanner

    chat.ask("A1 的接口")
    source = Source(user="u", assistant="a").model_copy(update={"user": ""})
    with pytest.raises(ValueError):
        Dialog(chat.manager, resolve_decision).respond(
            chat.access, source, "B2 的接口", DecisionService(run(), SamplePlanner()))
    assert chat.view().target.item == "A1"


def test_memory_delivery_unsupported_single_fill(chat):
    """TEST-109 / SC-109 扩展坞补充不能当成单品接口问答的型号更正。"""
    chat.ask("A1 的接口")
    out = chat.ask("扩展坞是 B2")
    assert out.outcome.code == "clarify" and not out.outcome.attempts


def test_memory_delivery_expiry_rollback(chat):
    """TEST-109 / SC-109 在途追问已发现过期，即使时钟回拨也不再可见。"""
    chat.ask("A1 的接口")
    expires = chat.view().expires

    def expire(event):
        if event == "答案已核验":
            chat.now = expires

    out = chat.ask("它有哪些接口", progress=expire)
    assert out.outcome.code == "failed" and not out.outcome.citations
    chat.now = expires - 1
    assert chat.ask("它有哪些接口").outcome.code == "clarify"


@pytest.mark.parametrize("sequence,status", [
    (["A1 的接口"], "written"),
    (["A1 的接口", "它有哪些接口"], "unchanged"),
    (["A1 的接口", "忘记设备"], "forgotten"),
    (["A1 的接口", "忘记设备"], "pending"),
    (["A1 的接口", "它的价格"], "forgotten"),
    ([chain("D3").question], "rejected"),
])
def test_memory_delivery_version(chat, sequence, status):
    """TEST-109 / SC-109 交付使用本轮确认的版本，避免队列中的旧结果被重新解释。"""
    for step in sequence[:-1]:
        chat.ask(step)
    if status == "pending":
        chat.manager.provider._db.execute("CREATE TEMP TRIGGER fault BEFORE DELETE ON memory_values "
                                          "BEGIN SELECT RAISE(ABORT, 'synthetic'); END")
    out = chat.ask(sequence[-1])
    assert out.memory == status
    assert getattr(out, "version", None) == chat.view().version


@pytest.mark.parametrize("next_turn", ["它有哪些接口", "忘记设备", "B1 的接口"])
@pytest.mark.parametrize("first", ["它有哪些接口", "你好", "A1 的接口", "忘记设备"])
def test_memory_delivery_replay_all_paths(chat, first, next_turn):
    """TEST-109 / SC-109 同一消息不能经指代、直答、修改或撤回路径重复执行。"""
    chat.ask("A1 的接口")
    chat.ask(first, key="old")
    chat.ask("B2 的接口")
    latest = chat.view()
    calls = chat.lab.calls.copy()
    out = chat.ask(next_turn, key="old")
    assert out.outcome.code == "failed" and out.memory == "conflict"
    assert chat.view() == latest and chat.lab.calls == calls


@pytest.mark.parametrize("first", [PENDING, chain("D2").question, "A1 的接口"])
@pytest.mark.parametrize("text", [
    "忘记这套设备？", "忘记设备?", "忘记设备？！", "忘记设备了吗？", "忘记这套设备吗",
    "不要忘记设备。", " 请别忘记这套设备！ ", "我不想忘记设备", "不要忘记这套设备？",
])
def test_b1_confirmation_preserve(chat, first, text):
    """TEST-141 / SC-141 纯询问与否定不撤回目标、不续期、不重复执行。"""
    chat.ask(first)
    before, calls = chat.view(), chat.lab.calls.copy()
    assert before.target is not None
    chat.now += 1
    reply = chat.ask(text, key="keep")
    assert reply.outcome.code == "clarify" and not reply.outcome.attempts
    assert chat.view() == before and reply.version == before.version
    assert reply.memory == "unchanged" and not reply.inherited
    assert "忘记" in reply.outcome.text and "已忘记" not in reply.outcome.text
    assert chat.ask("忘记设备", key="keep").memory == "conflict"
    assert chat.view() == before and chat.lab.calls == calls


@pytest.mark.parametrize("first,text", [
    (PENDING, "D2？"), (PENDING, "D2???"), (PENDING, "型号是 D1？。"),
    (PENDING, "扩展坞是 D2 ?"), (chain("D2").question, "更正为 D1？"),
    (chain("D1").question, "更正为 D2?"), ("A1 的接口", "型号是 B1？"),
])
def test_b1_confirmation_uncertain(chat, first, text):
    """TEST-141 / SC-141 型号试探不确认为新配置，旧设备不能继续被继承。"""
    chat.ask(first)
    assert chat.view().target is not None
    calls = chat.lab.calls.copy()
    reply = chat.ask(text)
    assert reply.outcome.code == "clarify" and not reply.outcome.attempts
    assert not reply.outcome.citations and not reply.outcome.eligible and not reply.inherited
    assert reply.memory == "forgotten" and chat.view().target is None
    assert chat.ask("再查一下").outcome.code == "clarify" and chat.lab.calls == calls


@pytest.mark.parametrize("greeting", ["Hi", "hi。", "Hello", "HELLO!", "你好"])
def test_b1_confirmation_greeting(chat, greeting):
    """TEST-141 / SC-141 待确认时问候不占用型号，明确补充和撤回仍有效。"""
    chat.ask(PENDING)
    before = chat.view()
    reply = chat.ask(greeting)
    assert reply.outcome.code == "direct" and not reply.inherited
    assert reply.memory == "unchanged" and chat.view() == before and not chat.lab.calls
    assert chat.ask("D1").outcome.code == "no"
    assert chat.ask("更正为 D2。").outcome.code == "yes"
    assert chat.view().target.item == "D2"
    assert chat.ask("忘记这套设备。").outcome.code == "forgotten"
    assert chat.view().target is None


@pytest.mark.parametrize("text", ["不要忘记设备，更正为 D9", "忘记设备？D1 还是 D2？"])
def test_b1_confirmation_mixed(chat, text):
    """TEST-141 / SC-141 混入型号或切题不受纯问句保护，继续隔离旧配置。"""
    chat.ask(chain("D2").question)
    reply = chat.ask(text)
    assert reply.outcome.code == "clarify" and not reply.outcome.attempts
    assert chat.view().target is None and chat.ask("再查一下").outcome.code == "clarify"


@pytest.mark.parametrize("question", [
    "A 1 有哪些接口", "A1 与 B 2 的接口",
    *(chain("D2").question.replace(before, after) for before, after in [
        ("H1", "H 1"), ("D2", "D 2"), ("S1", "S 1"), ("S2", "S  2"),
        ("75Hz", "7 5Hz"), ("75Hz", "7\n5Hz"), ("75Hz", "７５Hz"),
        ("75Hz", "075Hz"), ("75Hz", "00Hz"), ("1080p", "1 080p"), ("1080p", "000p"),
    ]),
    PENDING.replace("75Hz", "7 5Hz"), PENDING.replace("S2", "S 2"),
    PENDING.replace("H1", "A1"), PENDING.replace("S1 和 S2", "S2 和 S1"),
    PENDING.replace("S2", "B1"),
])
def test_b1_tokens_reject(chat, question):
    """TEST-142 / SC-142 单轮和多轮均不拼接破碎的数字，不持久化不适用的待补配置。"""
    from knowledge.test.query.decision_samples import resolve_decision
    from knowledge.processor.query_process.agent.service import DecisionService
    from knowledge.test.query.agent_samples import SamplePlanner
    result = DecisionService(run(), SamplePlanner()).respond(resolve_decision(question))
    assert result.code == "clarify" and not result.attempts and not result.eligible
    out = chat.ask(question)
    assert out.outcome.code == "clarify" and not out.outcome.attempts and not chat.lab.calls
    assert not out.inherited and chat.view().target is None


@pytest.mark.parametrize("first,followup", [
    (PENDING, "D 2"), (PENDING, "扩展坞是 D 2"), (chain().question, "更正为 D 2"),
    ("A1 的接口", "更正为 B 1"),
])
def test_b1_tokens_fill(chat, first, followup):
    """TEST-142 / SC-142 补型号也不得拼接出目录中的另一台设备。"""
    chat.ask(first)
    before = chat.lab.calls.copy()
    out = chat.ask(followup)
    assert out.outcome.code == "clarify" and not out.inherited and not out.outcome.attempts
    assert chat.lab.calls == before and chat.view().target is None


@pytest.mark.parametrize("rate,code", [(75, "yes"), (120, "unknown")])
def test_b1_tokens_valid(chat, rate, code):
    """TEST-142 / SC-142 单位前后空白、紧邻单位和大小写不改变模式和设备。"""
    prompt = PENDING.replace("1080p 75Hz", f"1080 P {rate} hz")
    assert chat.ask(prompt).outcome.code == "clarify"
    assert chat.view().target.mode == f"1080p {rate}Hz"
    out = chat.ask("扩展坞是 d2。")
    assert out.inherited and out.outcome.code == code
    assert chat.ask(prompt.replace("扩展坞", "D2")).outcome.code == code


@pytest.mark.parametrize("before,after", [
    ("D2", "D 2"), ("1080p", "10 80p"), ("75Hz", "7 5Hz"),
])
def test_b1_tokens_service(chat, before, after):
    """TEST-142 / SC-142 错误的外部解析结果也不能绕过服务入口。"""
    from knowledge.processor.query_process.agent.service import DecisionService
    from knowledge.test.query.agent_samples import SamplePlanner
    intent = chain("D2")
    out = DecisionService(run(), SamplePlanner()).respond(intent.model_copy(
        update={"question": intent.question.replace(before, after)}))
    assert out.code == "failed" and not out.attempts and not chat.lab.calls


_DOCKS = frozenset(f"D{i}" for i in range(1, 6))


@pytest.mark.parametrize("text", ["D2？", "d2?", " D2??? ", "型号是 D2？。", "扩展坞是 D2 ?", "更正为D2？"])
@pytest.mark.parametrize("hz", [75, 120])
def test_pending_dock_confirm(chat, text, hz):
    """TEST-156 / SC-156 未确认型号只澄清。重复试探不改设备、原来源及绝对期限。"""
    chat.ask(PENDING.replace("75Hz", f"{hz}Hz"))
    first = chat.view()
    chat.now += 80
    for question in ("D1？", text):
        response = chat.ask(question, dock_options=_DOCKS)
        assert response.outcome.code == "clarify" and not response.inherited
        assert not response.outcome.citations and not response.outcome.eligible
        assert not response.outcome.attempts and not chat.lab.calls
        assert "扩展坞" in response.outcome.text and ("D1" if question == "D1？" else "D2") in response.outcome.text
        assert response.memory == "unchanged" and response.version == first.version
        assert chat.view() == first
    current = chat.ask("D2", dock_options=_DOCKS)
    assert current.inherited and f"{hz}Hz" in current.outcome.text
    assert current.outcome.code == ("yes" if hz == 75 else "unknown")
    assert chat.lab.calls["embedding"] == 4
    if hz == 75:
        assert chat.view().target.item == "D2" and len(current.outcome.citations) == 4
    else:
        assert chat.view().target is None and "75Hz" not in current.outcome.text


@pytest.mark.parametrize("change", ["expire", "forget", "other", "replay"])
def test_pending_dock_expiry(chat, change):
    """TEST-156 / SC-156 用户未明确型号前不续期。撤销、跨主体与重放不会带出原条件。"""
    chat.ask(PENDING)
    old = chat.view()
    chat.now = old.expires - 1
    chat.ask("D2？", key="check", dock_options=_DOCKS)
    assert chat.view() == old
    if change == "replay":
        assert chat.ask("D2", key="check", dock_options=_DOCKS).outcome.code == "failed"
        assert chat.view() == old and not chat.lab.calls
        return
    if change == "expire":
        chat.now += 1
    elif change == "forget":
        assert chat.ask("忘记设备", dock_options=_DOCKS).outcome.code == "forgotten"
    else:
        other = Access(session_for("b", None))
        assert chat.ask("D2", access=other, dock_options=_DOCKS).outcome.code == "clarify"
        assert chat.view() == old and not chat.lab.calls
        return
    assert chat.ask("D2", dock_options=_DOCKS).outcome.code == "clarify"
    assert chat.view().target is None and not chat.lab.calls


@pytest.mark.parametrize("bad", ["D9？", "D 2？", "D2，60Hz？", "D2还是D1？", "S2？", "D?2", "D2？改用 HDMI"])
def test_pending_dock_other(chat, bad):
    """TEST-156 / SC-156 未知、错位、多条件及破碎输入不享受保留待遇。"""
    chat.ask(PENDING)
    out = chat.ask(bad, dock_options=_DOCKS)
    assert out.outcome.code == "clarify" and not out.inherited
    assert chat.view().target is None and not chat.lab.calls
    assert chat.ask("D2", dock_options=_DOCKS).outcome.code == "clarify"


@pytest.mark.parametrize("old,dock,code", [("D1", "D2", "yes"), ("D2", "D4", "no"), ("D2", "D5", "conflict")])
@pytest.mark.parametrize("prefix", ["更正为", "扩展坞是 ", "型号是 ", ""])
def test_setup_dock_template(chat, old, dock, code, prefix):
    """TEST-157 / SC-157 先停用受到质疑的接法，完整问法经明确提交后才重新检索。"""
    chat.ask(chain(old).question)
    saved, calls = chat.view(), chat.lab.calls.copy()
    text = prefix + dock + "？"
    result = chat.ask(text, dock_options=_DOCKS)
    assert result.outcome.code == "clarify" and result.memory == "forgotten"
    assert not result.outcome.citations and not result.inherited and not result.outcome.eligible
    assert chat.view().version > saved.version and chat.view().target is None
    assert chain(dock).question in result.outcome.text and old not in result.outcome.text
    assert chat.ask("再查一下", dock_options=_DOCKS).outcome.code == "clarify"
    assert chat.ask(dock, dock_options=_DOCKS).outcome.code == "clarify"
    assert chat.lab.calls == calls
    assert chat.ask(chain(dock).question, dock_options=_DOCKS).outcome.code == code


@pytest.mark.parametrize("initial", [PENDING, chain("D1").question])
@pytest.mark.parametrize("fault", ["expire", "forget", "replace", "unavailable"])
def test_setup_dock_stale(chat, monkeypatch, initial, fault):
    """TEST-157 / SC-157 交付前过期、撤回、更正、状态库断开都不能泄漏旧条件。"""
    from knowledge.processor.query_process.agent.service import DecisionService

    chat.ask(initial)
    snapshot = chat.view()
    original = DecisionService.respond

    def intervene(service, intent):
        result = original(service, intent)
        if intent.question == "更正为 D2？":
            if fault == "expire":
                chat.now = snapshot.expires
            elif fault == "unavailable":
                def unavailable(*args):
                    raise ConnectionError
                monkeypatch.setattr(chat.manager.provider, "read", unavailable)
            else:
                chat.ask("忘记设备" if fault == "forget" else "A1 的接口")
        return result

    monkeypatch.setattr(DecisionService, "respond", intervene)
    stale = chat.ask("更正为 D2？", dock_options=_DOCKS)
    assert stale.outcome.code == "failed" and not stale.outcome.citations
    assert "H1" not in stale.outcome.text and "D2" not in stale.outcome.text


def test_setup_dock_consent(chat):
    """TEST-157 / SC-157 用户层不接受依靠试探延续或重建的配置。"""
    from knowledge.processor.query_process.memory.contracts import Consent

    access = Access(chat.access.session, consent=lambda actor: Consent(actor=actor, user="u1", revision=1))
    ask = lambda text: chat.ask(text, dock_options=_DOCKS, access=access, layer="user")
    assert ask(chain("D1").question).memory == "written"
    out = ask("更正为 D2？")
    assert out.memory == "forgotten" and "H1" not in out.outcome.text
    assert ask("D2").outcome.code == "clarify"
