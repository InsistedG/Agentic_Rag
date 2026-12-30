"""SPEC-126 · 真实会话登记与候选图，仅替换外部边界。"""
from contextlib import contextmanager
from types import SimpleNamespace

import pytest

from knowledge.api.query_access import session_for
from knowledge.processor.query_process.agent.catalog import B1Catalog
from knowledge.processor.query_process.memory.contracts import Access
from knowledge.test.query.agent_samples import SamplePlanner
from knowledge.test.query.decision_samples import chain
from knowledge.test.query.manual_memory_preview import ManualLab
from knowledge.test.query.test_agent_query_service import _build
from knowledge.utils import task_utils as tasks


HIGH = {"D1": "no", "D2": "yes", "D3": "unknown", "D5": "conflict"}
OTHER = ("PC-1", "HUB", "MON_L", "MON_R")
LAYOUTS = tuple(("H1", dock, "S1", "S2") for dock in HIGH) + (OTHER,)


@contextmanager
def request(session, text, owner=None):
    task = tasks.register_query(session, owner=owner)
    assert task
    tasks.update_task_status(task, tasks.TASK_STATUS_PROCESSING)
    try:
        yield dict(task_id=task, session_id=session.scope, is_stream=False, original_query=text)
    finally:
        tasks.update_task_status(task, "completed")
        tasks.release_query(task)


@pytest.fixture
def lab(controls, monkeypatch):
    books = ManualLab()
    books.install(monkeypatch)
    catalog = B1Catalog(interfaces=("A1", "B2"), layouts=LAYOUTS)
    query = _build(catalog=catalog, read_mode_paragraphs=True)
    return SimpleNamespace(query=query, session=session_for("a", None), books=books,
                           now=100, controls=controls, catalog=catalog)


def single(lab, question, origins=True):
    with request(lab.session, question) as state:
        result, = lab.query.stream(state, collect_origins=origins)
        return result["answer_output"]


@pytest.mark.parametrize("origins", [True, False])
def test_keep_single_turn(lab, origins):
    """TEST-405 / SC-405 原入口即便在同一会话也不沿用上轮，未请求时不投影来源。"""
    first = single(lab, chain("D1").question, origins)
    assert first["outcome"] == "no" and first["answer"].count("原片") == 4
    assert ("citation_origins" in first) is origins
    assert lab.books.calls["embedding"] == 4
    for question in ("刷新率改成 60Hz", "再查一下", "D2"):
        after = single(lab, question, origins)
        assert after["outcome"] == "clarify" and "citation_origins" not in after
    assert lab.books.calls["embedding"] == 4


@pytest.fixture
def host(lab):
    from knowledge.services.session_query_service import SessionQueryService

    service = SessionQueryService(lab.query, clock=lambda: lab.now)
    try:
        yield service
    finally:
        service.close()


def ask(lab, host, text, *, session=None, origins=True):
    with request(session or lab.session, text, host) as state:
        return host.respond(state, collect_origins=origins)


def focus(lab, host):
    return host._memory.read(Access(lab.session))


def test_owned_session_round(lab, host):
    """TEST-406 / SC-406 仅登记的服务端任务可产生来源键。重复调用不得重新查询。"""
    with request(lab.session, "A1 有哪些接口？", host) as state:
        task = state["task_id"]
        first = host.respond(state)
        assert first.outcome.code == "facts" and first.memory == "written"
        assert not first.outcome.citation_origins
        saved = focus(lab, host)
        assert saved.target.item == "A1" and saved.source.user == task + ".user"
        assert saved.source.assistant == task + ".assistant"
        second = host.respond(state | {"original_query": "忘记设备"})
        assert second.memory == "conflict" and second.outcome.code == "failed"
        assert focus(lab, host) == saved
    assert lab.books.calls["embedding"] == 1
    assert ask(lab, host, "它的接口").outcome.code == "facts"
    assert lab.books.calls["embedding"] == 2


@pytest.mark.parametrize("fault", ["unowned", "other", "wrong", "unregistered", "expired", "complete",
                                   "stream", "extra", "source", "closed", "status", "type"])
def test_session_denies_wrong_context(lab, host, fault):
    """TEST-406 / SC-406 归属、任务状态及原始入参核验先于检索。"""
    owner = {"unowned": None, "other": object()}.get(fault, host)
    with request(lab.session, "A1 有哪些接口？", owner) as state:
        if fault == "closed":
            host.close()
        if fault == "expired":
            lab.controls.docs[lab.session.sid]["generation"] += 1
        if fault in {"complete", "status"}:
            tasks.update_task_status(state["task_id"], "completed" if fault == "complete" else "unknown")
        state.update({"wrong": dict(session_id="other"), "unregistered": dict(task_id="missing"),
                      "stream": dict(is_stream=True), "source": dict(source="fake"),
                      "extra": dict(snapshot="override"), "type": dict(is_stream=0)}.get(fault, {}))
        with pytest.raises(ValueError):
            host.respond(state)
    assert not lab.books.calls


@pytest.mark.parametrize("case", ["actor", "session", "instance", "expired"])
def test_independent_queries(lab, host, case):
    """TEST-406 / SC-406 同主体不同会话和其它实例都不能读取上一轮。"""
    from knowledge.services.session_query_service import SessionQueryService

    assert ask(lab, host, "A1 的接口").memory == "written"
    session = session_for("b" if case == "actor" else "a", None) if case in ("actor", "session") else lab.session
    target = SessionQueryService(lab.query) if case == "instance" else host
    if case == "expired":
        lab.now = focus(lab, host).expires
    try:
        reply = ask(lab, target, "它的接口", session=session)
        assert reply.outcome.code == "clarify" and not reply.inherited
        assert lab.books.calls["embedding"] == 1
    finally:
        if target is not host:
            target.close()


@pytest.mark.parametrize("missing,answer", [("扩展坞", "HUB"), ("刷新率", "165Hz"), ("分辨率", "1440p")])
def test_catalog_pending_non_demo(lab, host, missing, answer):
    """TEST-407 / SC-407 非演示型号依目录补全，按标注而非提及顺序绑定端口。"""
    text = "请问，pc-1 经 hub 同时接 mon_r（HDMI）与 mon_l（VGA），1440p 165 赫兹能用吗？"
    first = text.replace({"扩展坞": "hub", "刷新率": " 165 赫兹", "分辨率": "1440p "}[missing],
                         "扩展坞" if missing == "扩展坞" else "")
    pending = ask(lab, host, first)
    assert pending.outcome.code == "clarify" and pending.memory == "written"
    assert missing in pending.outcome.text
    before = focus(lab, host)
    target = before.target
    assert target.is_pending and (target.host, target.left, target.right) == ("PC-1", "MON_L", "MON_R")
    assert target.item == ("" if missing == "扩展坞" else "HUB")
    probe = ask(lab, host, answer + "？")
    assert probe.outcome.code == "clarify" and not probe.inherited
    assert focus(lab, host) == before and not lab.books.calls
    assert probe.clarify_until == before.expires
    # 目录允许查询，不代表已有手册证据。
    reply = ask(lab, host, answer)
    assert reply.inherited and reply.outcome.code == "unknown"
    assert lab.books.calls["embedding"] == 4 and focus(lab, host).target is None


@pytest.mark.parametrize("first,answer", [
    ("H1 通过扩展坞同时连接 S1 和 S2，1080p 75Hz 可行吗？", "HUB"),
    ("H1 通过扩展坞同时连接 S1 和 S2，1080p 75Hz 可行吗？", "D4"),
    ("H1 通过 D2 同时连接 S1 和 S2，1080p 能用吗？", "60p"),
    ("H1 通过 D2 同时连接 S1 和 S2，75Hz 能用吗？", "60Hz"),
])
def test_catalog_no_wrong_rebinding(lab, host, first, answer):
    """TEST-407 / SC-407 候选中存在的另一条接法不能越权拼接。"""
    assert ask(lab, host, first).memory == "written"
    result = ask(lab, host, answer)
    assert result.outcome.code == "clarify" and not result.inherited
    assert not lab.books.calls and focus(lab, host).target is None


@pytest.mark.parametrize("first", [
    "H1 通过扩展坞同时连接 S1 和 S2，1080p 能用吗？",
    "H1 通过 D2 同时连接 S1 和 S2，能用吗？",
    "H1 通过 D4 同时连接 S1 和 S2，1080p 能用吗？",
    "H1 通过 D1 同时连接 S1 和 S2，1080p@ 能用吗？",
    "H1 经 D1 同时接 S2（VGA）与 S1（HDMI），1080p 能用吗？",
    "H1 经 D1 同时接 S2（HDMI）与 S1，1080p 能用吗？",
    "H1 经 D1 同时接 S1 与 S2，1080p 6 0Hz 能用吗？",
    "H1 经 D1 同时接 S1 与 S2，1080p 能用吗？再给我其他方案",
])
def test_catalog_never_guess(lab, host, first):
    """TEST-407 / SC-407 多缺项、目录外、标注错误与歧义均不留待补。"""
    assert ask(lab, host, first).outcome.code == "clarify"
    assert focus(lab, host).target is None
    assert ask(lab, host, "60Hz").outcome.code == "clarify"
    assert not lab.books.calls


@pytest.mark.parametrize("action", ["forget", "expiry", "change", "complete"])
def test_single_missing_lifecycle(lab, host, action):
    """TEST-407 / SC-407 到期、撤回、切题或成功补全后不再接受旧答复。"""
    question = "请问 h1 经 d2 同时接 s1 与 s2，1080p 能用吗？"
    assert ask(lab, host, question).memory == "written"
    if action == "forget":
        assert ask(lab, host, "忘记设备").outcome.code == "forgotten"
    elif action == "expiry":
        lab.now = focus(lab, host).expires
    elif action == "change":
        assert ask(lab, host, "A1 的接口").outcome.code == "facts"
    else:
        assert ask(lab, host, "60Hz").outcome.code == "yes"
        assert focus(lab, host).target.mode == "1080p 60Hz"
    count = lab.books.calls["embedding"]
    assert ask(lab, host, "75Hz").outcome.code == "clarify"
    assert lab.books.calls["embedding"] == count


def test_canonical_session_revisions(lab, host):
    """TEST-407 / SC-407 完整口语接法也需按四个角色留存并重新查证。"""
    q = "请问，h1 经 d1 同时接 s2(HDMI) 与 s1(VGA)，1080p@75 赫兹能用吗？"
    first = ask(lab, host, q)
    assert first.outcome.code == "no" and first.memory == "written"
    assert focus(lab, host).target.left == "S1"
    assert ask(lab, host, "换成 D2").outcome.code == "yes"
    assert focus(lab, host).target.item == "D2"
    assert ask(lab, host, "换成 HUB").outcome.code == "clarify"
    assert lab.books.calls["embedding"] == 8
    assert focus(lab, host).target is None


@pytest.mark.parametrize("bad", ["H UB", "H U B", "H\tUB", "H\nUB", "扩展坞是 HU B", "H　UB", "HUB\r"])
def test_catalog_do_not_glue_models(lab, host, bad):
    """TEST-407 / SC-407 型号内的空白不得被消除后拼成目录里的扩展坞。"""
    q = "PC-1 经扩展坞同时接 MON_L 和 MON_R，1440p 165Hz 能用吗？"
    assert ask(lab, host, q).memory == "written"
    result = ask(lab, host, bad)
    assert not result.inherited and result.outcome.code == "clarify"
    assert not lab.books.calls


@pytest.mark.parametrize("dock", HIGH)
@pytest.mark.parametrize("rate", [60, 75])
def test_manual_session_matches_single(lab, host, dock, rate):
    """TEST-408 / SC-408 固定八题逐题对照，单轮和多轮使用同源资料，复验每条原片。"""
    mode = f"1080p {rate}Hz"
    q = chain(dock, mode).question
    before = single(lab, q)
    reply = ask(lab, host, q)
    result = reply.outcome
    assert result.code == before["outcome"] == (HIGH[dock] if rate == 75 else "yes")
    assert result.text == before["answer"] and result.citation_origins == before["citation_origins"]
    count = {"unknown": 3, "conflict": 5}.get(result.code, 4)
    assert len(result.citations) == count
    assert len(result.citation_origins) == min(count, 4)
    assert {c.chunk_id for c in result.citations} == {o.chunk_id for o in result.citation_origins}
    assert all(mode in c.text for c in result.citations)
    assert lab.books.calls["embedding"] == 8
    saved = focus(lab, host).target
    if result.code in ("yes", "no"):
        assert saved.item == dock and saved.mode == mode
    else:
        assert saved is None


@pytest.mark.parametrize("dock,expected", [("D1", "no"), ("D2", "yes"), ("D3", "unknown"), ("D5", "conflict")])
def test_manual_session_renew(lab, host, dock, expected):
    """TEST-408 / SC-408 每次复验都重新规划取证，后续冲突和缺证不得继续沿用。"""
    first = ask(lab, host, chain(dock, "1080p 60Hz").question)
    verify = ask(lab, host, "再查一下")
    changed = ask(lab, host, "刷新率改成 75Hz")
    assert first.outcome.code == verify.outcome.code == "yes" and verify.memory == "unchanged"
    assert changed.inherited and changed.outcome.code == expected
    assert lab.books.calls["embedding"] == 12
    keys = [{c.key for c in r.outcome.citations} for r in (first, verify, changed)]
    assert all(keys[i].isdisjoint(keys[j]) for i, j in ((0, 1), (1, 2), (0, 2)))
    assert all("75Hz" in c.text and "60Hz" not in c.text for c in changed.outcome.citations)
    assert (focus(lab, host).target is not None) == (expected in ("yes", "no"))
    if expected in ("unknown", "conflict"):
        assert ask(lab, host, "再查一下").outcome.code == "clarify"
        assert lab.books.calls["embedding"] == 12


@pytest.mark.parametrize("failure", ["planner", "revoked", "closed"])
def test_failures_during_plan(lab, host, monkeypatch, failure):
    """TEST-408 / SC-408 真正使用绑定的规划器。执行期间失去授权、关闭或规划无效均不得交付商品结论。"""
    original = SamplePlanner.invoke
    seen = []

    def plan(self, messages):
        seen.append(self)
        if failure == "planner":
            return SimpleNamespace(content="{}", response_metadata={"finish_reason": "stop"})
        if failure == "revoked":
            lab.controls.docs[lab.session.sid]["generation"] += 1
        if failure == "closed":
            host.close()
        return original(self, messages)

    monkeypatch.setattr(SamplePlanner, "invoke", plan)
    if failure == "planner":
        reply = ask(lab, host, chain("D2").question)
        assert reply.outcome.code == "failed" and not reply.outcome.citations
        assert focus(lab, host).target is None and not lab.books.calls
    else:
        with pytest.raises(ValueError):
            ask(lab, host, chain("D2").question)
    assert seen and all(p is lab.query._planner for p in seen)
    assert not lab.books.calls["embedding"]


@pytest.mark.parametrize("bad", ["ß", "我选 ß", "型号是 ß", "就 ß 吧", "S S", "我选 SS\t"])
def test_catalog_ascii_binding(lab, bad):
    """TEST-407 / SC-407 非 ASCII 大写映射或控制符不得变成真实型号 SS。"""
    from knowledge.services.session_query_service import SessionQueryService

    service = SessionQueryService(_build(catalog=B1Catalog(layouts=(("PC-1", "SS", "MON_L", "MON_R"),))))
    try:
        first = ask(lab, service, "PC-1 经扩展坞同时接 MON_L 和 MON_R，1440p 165Hz 能用吗？")
        assert first.memory == "written"
        result = ask(lab, service, bad)
        assert not result.inherited and result.outcome.code == "clarify"
        assert not lab.books.calls
    finally:
        service.close()


@pytest.mark.parametrize("text,expected", [
    ("更正为 60 Hz", "yes"), ("改成60 Hz", "yes"), ("更正为 60 赫兹", "yes"),
    ("更正为 60 Hz？", "clarify"), ("更正为 1080 P", "no"),
])
def test_units_are_not_split_model_names(lab, host, text, expected):
    """TEST-407 / SC-407 型号内部不能空格，数值与单位之间仍可留空。"""
    assert ask(lab, host, chain("D1").question).outcome.code == "no"
    result = ask(lab, host, text)
    assert result.outcome.code == expected
    if expected == "clarify":
        assert "新接法" in result.outcome.text and not result.outcome.attempts
        assert focus(lab, host).target is None
    else:
        assert result.inherited and result.memory == "written" and result.outcome.attempts == 4
    assert not host._runs
