"""短期待补目标的字段、资格、序列化与会话寿命。"""
from contextlib import closing
from dataclasses import replace
import json

import pytest

from knowledge.api.query_access import session_for
from knowledge.processor.query_process.agent.service import Outcome
from knowledge.processor.query_process.memory.contracts import Access, Consent, Source, Target, qualifies
from knowledge.processor.query_process.memory.manager import MemoryManager
from knowledge.processor.query_process.memory.provider import LocalProvider, Receipt, Snapshot


COMPARE = dict(kind="pending_compare", item="A1", options=("B1", "B2"))
MODE = dict(kind="pending_mode", item="D2", host="H1", left="S1", right="S2", mode="1080p")
DOCK = dict(MODE, kind="pending", item="", mode="1080p 75Hz")
QUESTION = Outcome("clarify", "请补充或确认缺少的条件。", "clarify")
SOURCE = Source(user="turn.user", assistant="turn.assistant")


@pytest.mark.parametrize("fields", [
    {"kind": "single", "item": "A1"}, DOCK, dict(DOCK, kind="setup", item="D2"),
    MODE, dict(MODE, mode="75Hz"), COMPARE,
])
def test_pending_target_shape(fields):
    """TEST-167 / SC-167 旧目标的六字段和 JSON 字节序保持，仅待对比增加非空选项。"""
    target = Target(**fields)
    assert target.is_pending == (target.kind in ("pending", "pending_compare", "pending_mode"))
    expected = dict(kind="", item="", host="", left="", right="", mode="")
    expected.update(fields)
    assert target.options == fields.get("options", ())
    assert target.model_dump() == expected
    raw = json.dumps(expected, separators=(",", ":"))
    assert target.model_dump_json() == raw and Target.model_validate_json(raw) == target


@pytest.mark.parametrize("edit", [
    {"item": ""}, {"item": "B2"}, {"item": "A 1"}, {"options": ()}, {"options": ("B1",)},
    {"options": ("B1", "B1")}, {"options": ("B1", "B2", "B3")}, {"options": ["B1", "B2"]},
    {"options": ("B1", "b2")}, {"options": ("B1", "B2\n")}, {"options": ("B1", "B" * 65)},
    {"host": "H1"}, {"left": "S1"}, {"right": "S2"}, {"mode": "75Hz"}, {"text": "旧问题"},
])
def test_pending_target_compare(edit):
    """TEST-167 / SC-167 已知商品与两个候选型号互异，禁止附加显示配置或问答。"""
    with pytest.raises(ValueError):
        Target(**{**COMPARE, **edit})


@pytest.mark.parametrize("edit", [
    {"item": ""}, {"host": ""}, {"left": "S2"}, {"item": "S1"}, {"right": "D2"}, {"host": "D2"},
    {"mode": ""}, {"mode": "1080p 75Hz"}, {"mode": "01080p"}, {"mode": "99p"}, {"mode": "10000p"},
    {"mode": "000p"}, {"mode": "9Hz"}, {"mode": "075Hz"}, {"mode": "1000Hz"}, {"mode": "75 Hz"},
    {"mode": "75hz"}, {"mode": "75Hz\n"}, {"mode": "１０８０p"}, {"options": ("D1", "D3")},
])
def test_pending_target_mode(edit):
    """TEST-167 / SC-167 四个型号须完整且互异，模式恰有一个规范参数。"""
    with pytest.raises(ValueError):
        Target(**{**MODE, **edit})


@pytest.mark.parametrize("mode", ["100p", "9999p", "10Hz", "120Hz", "999Hz"])
def test_pending_target_bounds(mode):
    """TEST-167 / SC-167 单项参数接受与完整模式相同的数位边界。"""
    assert Target(**dict(MODE, mode=mode)).mode == mode


@pytest.mark.parametrize("fields", [DOCK, COMPARE, MODE])
def test_pending_target_eligibility(fields):
    """TEST-167 / SC-167 仅显式会话澄清且未取证、未修正、无引用时可暂存。"""
    target = Target(**fields)
    assert qualifies(target, QUESTION, explicit=True)
    for explicit in (False, 1, None):
        assert not qualifies(target, QUESTION, explicit=explicit)
    for layer in ("user", "working", None):
        assert not qualifies(target, QUESTION, explicit=True, layer=layer)
    for change in (
        {"text": "  "}, {"code": "direct"}, {"reason": "failed"}, {"eligible": True},
        {"eligible": 0}, {"attempts": 1}, {"attempts": False}, {"rounds": 1}, {"rounds": 0.0},
        {"corrections": 1}, {"citations": ("x",)}, {"citations": []}, {"citations": None},
    ):
        assert not qualifies(target, replace(QUESTION, **change), explicit=True), change


@pytest.mark.parametrize("fields,edit", [
    (DOCK, {"item": "D1"}), (DOCK, {"options": []}), (COMPARE, {"options": ("A1", "B2")}),
    (COMPARE, {"extra": "旧问题"}), (MODE, {"mode": "1080p 75Hz"}), (MODE, {"options": None}),
])
def test_pending_target_invalid_copy(controls, fields, edit):
    """TEST-167 / SC-167 model_copy 绕过构造器也不能让畸形目标进入存储。"""
    target = Target(**fields).model_copy(update=edit)
    assert not qualifies(target, QUESTION, explicit=True)
    with closing(LocalProvider()) as provider:
        access = Access(session_for("a", None))
        manager = MemoryManager(provider)
        with pytest.raises(ValueError):
            manager.write(access, 0, SOURCE, target, QUESTION, explicit=True)
        assert manager.read(access) == Snapshot()


@pytest.mark.parametrize("fields", [COMPARE, MODE, dict(MODE, mode="120Hz")])
@pytest.mark.parametrize("ttl,pending_ttl", [(40, 5), (3, 10)])
def test_pending_target_lifetime(controls, fields, ttl, pending_ttl):
    """TEST-167 / SC-167 短期限不超过会话上限，跨层写入、重复、过期回拨均不能恢复或续期。"""
    now = 1000
    target = Target(**fields)
    access = Access(session_for("a", None), consent=lambda actor: Consent(actor=actor, user="u", revision=1))
    with closing(LocalProvider()) as provider:
        manager = MemoryManager(provider, clock=lambda: now, ttl=ttl, pending_ttl=pending_ttl)

        def write(layer="session"):
            return manager.write(access, 0, SOURCE, target, QUESTION, explicit=True, layer=layer)

        assert write("user") == Receipt("rejected", 0)
        assert write() == Receipt("written", 1)
        assert manager.read(access, layer="user") == Snapshot()
        assert manager.read(Access(session_for("a", None))) == Snapshot()
        assert manager.read(Access(session_for("b", None))) == Snapshot()
        expires = now + min(ttl, pending_ttl)
        now = expires - 1
        assert write() == Receipt("duplicate", 1)
        assert manager.read(access) == Snapshot(1, target, SOURCE, expires)
        now = expires
        assert manager.read(access) == Snapshot(2)
        now = 1000
        assert write() == Receipt("duplicate", 1)
        assert manager.read(access) == Snapshot(2)
