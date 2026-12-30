"""冻结多轮开发脚本。标签只由验证代码读取。"""
import json
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace

from knowledge.processor.query_process.agent.service import DecisionService
from knowledge.test.query.agent_samples import SamplePlanner
from knowledge.test.query.decision_samples import DecisionLab, resolve_decision
from knowledge.test.query.test_agent_tools import run

DATA = Path(__file__).parents[2] / "evaluation/data"
FILE = DATA / "memory_cases.json"
CASES = json.loads(FILE.read_bytes())

# 与冻结的 Session 预期分开。轮次从 1 开始，仅用于结果判定。
# M01 未完成目标禁止进入 User。M04 新会话及 M13 换代均保留独立授权。
USER_EXPECTATIONS = {
    ("M01", 2): ("clarify", ""),
    ("M01", 3): ("clarify", ""),
    ("M01", 4): ("clarify", ""),
    ("M04", 2): ("no", "D1"),
    ("M13", 2): ("facts", "B2"),
}


def test_memory_baseline(isolated, monkeypatch):
    """TEST-100 / SC-100 单轮不补充指代，旧摘要读取仅用 Session 范围。"""
    from knowledge.tools import chat_memory_utils as old

    assert len(CASES) == len({c["id"] for c in CASES}) == 16
    assert sha256((DATA / "decision_cases.json").read_bytes()).hexdigest() == (
        "c46d2f766562f299b510411f5dd8f60f0abca9d85b00663801b32dde88980cc0")
    captures = []
    fake = SimpleNamespace(find_one=lambda where: captures.append(where) or None)
    monkeypatch.setattr(old, "_get_summary_collection", lambda: fake)
    assert old.get_memory_summary("session-1", user_id="another", strict=True) == {}
    assert captures == [{"scope_type": "session", "scope_id": "session-1"}]
    lab = DecisionLab()
    lab.install(monkeypatch)
    for case in CASES:
        first = case["turns"][0]
        out = DecisionService(run(), SamplePlanner()).respond(resolve_decision(first["query"]))
        assert out.code == first["code"]
    for text in ("它有哪些接口？", "D2", "再查一下", "更正为 D2"):
        out = DecisionService(run(), SamplePlanner()).respond(resolve_decision(text))
        assert out.code == "clarify" and out.attempts == 0 and not out.eligible
    print("MEMORY_FREEZE", len(CASES), sum(len(c["turns"]) for c in CASES), sha256(FILE.read_bytes()).hexdigest())

def test_memory_pairs(controls, monkeypatch, tmp_path):
    """TEST-111 / SC-111 同样的 45 轮比较无记忆、会话、只读投影和独立授权的 User。"""
    from collections import Counter
    from time import perf_counter
    from knowledge.api.query_access import session_for
    from knowledge.processor.query_process.memory.contracts import Access, Consent, Source
    from knowledge.processor.query_process.memory.manager import MemoryManager
    from knowledge.processor.query_process.memory.provider import LocalProvider
    from knowledge.processor.query_process.memory.shadow import LegacyShadow, Mem0Shadow
    from knowledge.test.query.memory_samples import respond
    from knowledge.test.query.test_memory_shadow import NOW, legacy_row, mem0_row

    assert sha256(FILE.read_bytes()).hexdigest() == (
        "0f4c3da14efa27b9c91725dfeb9db39941fefd8803d521e8aeb2035ca5af14c0")
    result = {}
    for mode in ("off", "session", "legacy", "mem0", "user"):
        lab, counts = DecisionLab(), Counter()
        lab.install(monkeypatch)
        layer = "user" if mode == "user" else "session"
        grants = {actor: Consent(actor=actor, user="verified-" + actor, revision=1)
                  for actor in ("a", "b")} if mode == "user" else {}

        def authorize(actor, sid=None):
            return Access(session_for(actor, sid), consent=grants.get if grants else None)

        rows = {}
        elapsed = 0.
        for case in CASES:
            path = tmp_path / (mode + "-" + case["id"] + ".sqlite")
            access = authorize("a")
            now = NOW
            codes = []
            def connect():
                if mode != "off":
                    return MemoryManager(LocalProvider(path), clock=lambda: now)

            manager = connect()
            try:
                for i, step in enumerate(case["turns"]):
                    op = step["op"]
                    if op in ("new", "other"):
                        access = authorize("a" if op == "new" else "b")
                    elif op == "expire":
                        now += 3600
                    elif op == "reopen" and manager:
                        manager.provider.close()
                        manager = connect()
                    elif op == "clear":
                        sid = access.session.sid
                        controls.docs[sid]["generation"] += 1
                        access = authorize("a", sid)

                    start = perf_counter()
                    reply = respond(manager, access, Source(user=f"u{i}", assistant=f"a{i}"),
                                    step["query"], run(), layer=layer)
                    out = reply.outcome
                    if mode in ("legacy", "mem0"):
                        snap = manager.read(access)
                        with access.guard() as scope:
                            if mode == "legacy":
                                row = legacy_row(scope, snap, now) if snap.target else {}
                                shadow = LegacyShadow(lambda *a, **kw: row, clock=lambda: now)
                            else:
                                hits = [mem0_row(scope, snap, now)] if snap.target else []
                                client = SimpleNamespace(get_all=lambda **kw: {"results": hits})
                                shadow = Mem0Shadow(client, clock=lambda: now)
                        status = shadow.observe(access, snap).status
                        assert status == ("match" if snap.target else "empty")
                        counts[status] += 1
                    elapsed += perf_counter() - start
                    codes.append(out.code)
                    counts["tools"] += out.attempts
                    counts["writes"] += reply.memory == "written"
                    counts["turns"] += 1
                    counts["reuse"] += reply.inherited
                    expected, subject = step["code"], step["subject"]
                    if mode == "user":
                        counts["session_matches"] += out.code == expected and subject in out.text
                        expected, subject = USER_EXPECTATIONS.get((case["id"], i + 1), (expected, subject))
                        assert manager.read(access).target is None
                        if case["id"] == "M01":
                            assert manager.read(access, layer="user").target is None
                    correct = out.code == expected and subject in out.text
                    counts["correct"] += correct
                    if not correct:
                        counts["miss_" + case["id"]] += 1
                    if mode != "off":
                        assert correct, (mode, case["id"], i, out.code)
                    if expected == "clarify":
                        counts["pollution"] += bool(out.eligible or out.citations)
                    assert "SYNTH_UNTRUSTED" not in out.text
                    assert all(c.chunk_id in out.text and c.text in out.text for c in out.citations)
                rows[case["id"]] = codes
            finally:
                if manager:
                    manager.provider.close()
        assert counts["turns"] == 45 and counts["pollution"] == 0
        if mode == "off":
            assert counts["correct"] < 45 and counts["writes"] == 0
        if mode in ("legacy", "mem0"):
            assert rows == result["session"]
        if mode == "user":
            assert counts["session_matches"] == 45 - len(USER_EXPECTATIONS)
        result[mode] = rows
        print("MEMORY_PAIR", mode, dict(counts), round(elapsed * 1000, 2))

    assert set(result) == {"off", "session", "legacy", "mem0", "user"}
    assert {
        (cid, i): code
        for cid, codes in result["user"].items()
        for i, code in enumerate(codes, start=1)
        if code != result["session"][cid][i - 1]
    } == {key: code for key, (code, _) in USER_EXPECTATIONS.items()}


def test_memory_pairs_user(controls, monkeypatch):
    """TEST-111 / SC-111 User 单列，显式授权的同主跨会话，以及授权撤销后探针。"""
    import pytest
    from knowledge.api.query_access import session_for
    from knowledge.processor.query_process.memory.contracts import Access, Consent, Source
    from knowledge.processor.query_process.memory.manager import MemoryManager
    from knowledge.processor.query_process.memory.provider import LocalProvider
    from knowledge.test.query.memory_samples import respond

    DecisionLab().install(monkeypatch)
    provider = LocalProvider()
    manager = MemoryManager(provider)
    actors = {"a": Consent(actor="a", user="verified", revision=1)}
    a, b, foreign = [Access(session_for(x, None), consent=actors.get) for x in ("a", "a", "b")]

    def turn(access, label, text):
        return respond(manager, access, Source(user="u" + label, assistant="a" + label),
                       text, run(), layer="user").outcome.code

    try:
        assert turn(a, "one", "A1 的接口") == "facts"
        assert turn(b, "two", "它有哪些接口") == "facts"
        with pytest.raises(PermissionError):
            turn(foreign, "x", "它有哪些接口")
        actors.clear()
        with pytest.raises(PermissionError):
            turn(b, "y", "它有哪些接口")
        actors["a"] = Consent(actor="a", user="verified", revision=2)
        assert turn(b, "three", "它有哪些接口") == "clarify"
    finally:
        provider.close()
