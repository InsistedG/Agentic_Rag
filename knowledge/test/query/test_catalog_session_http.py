"""SPEC-127 · 隔离工作台的会话提交、版本和单终态交付。"""
from types import SimpleNamespace

import pytest

from knowledge.api import query_access, query_router
from knowledge.test.query.decision_samples import chain
from knowledge.processor.query_process.agent.catalog import B1Catalog
from knowledge.test.query.manual_memory_preview import ManualLab
from knowledge.test.query.test_agent_query_service import _build
from knowledge.test.query.test_catalog_session_query import HIGH, LAYOUTS
from knowledge.test.query.test_query_delivery import browser, events
from knowledge.utils import sse_util, task_utils as tasks


PREFER = 'include="citation-origins"'


@pytest.fixture
def lab(controls, monkeypatch):
    books = ManualLab()
    books.install(monkeypatch)
    catalog = B1Catalog(interfaces=("A1", "B2"), layouts=LAYOUTS)
    query = _build(catalog=catalog, read_mode_paragraphs=True)
    return SimpleNamespace(query=query, books=books, controls=controls, now=100)


def build(lab, origins=True):
    from knowledge.api.session_workbench import create_session_workbench

    return create_session_workbench(query=lab.query, show_origins=origins, clock=lambda: lab.now)


def send(c, question, sid=None, *, stream=False, version=None, prefer=True):
    headers = {}
    if version is not None:
        headers.update({"If-Match": "1", "X-Device-Version": str(version)})
    if prefer:
        headers["Prefer"] = PREFER
    return c.post("/query", headers=headers,
                  json=dict(query=question, session_id=sid, is_stream=stream))


def focus(c, sid):
    return c.get(f"/history/{sid}/focus")


def test_session_factory(lab):
    """TEST-409 / SC-409 宿主仅用于受信入口，不替换原模块全局应用。"""
    from knowledge.api import session_workbench

    assert callable(getattr(session_workbench, "create_session_workbench", None))
    before = query_router.query_app, query_router.sse_generator
    app = build(lab)
    assert before == (query_router.query_app, query_router.sse_generator)
    assert {r.path for r in app.routes} == {"/query", "/stream/{task_id}", "/history/{sid}/focus"}
    with browser(app) as c:
        assert c.get("/openapi.json").status_code == 404
        assert c.get("/history/other").status_code == 404
        assert c.post("/import").status_code == 404
        assert c.post("/query", json={"query": "A1 的接口"}, headers={"Origin": "https://example.invalid"}).status_code == 403
    assert app.state.session_service._closed


def test_session_current_and_resume(lab, monkeypatch):
    """TEST-409 / SC-409 现行目标与版本不能从通用历史库恢复或由调用方指定。"""
    monkeypatch.setattr(query_access, "_controls", lambda: pytest.fail("不应读历史控制库"))
    with browser(build(lab)) as c:
        r = send(c, chain("D1").question)
        assert r.status_code == 200 and r.json()["outcome"] == "no"
        assert list(c.cookies) == ["kb_catalog_session"]
        sid = r.json()["session_id"]
        f = focus(c, sid)
        assert f.status_code == 200 and f.json()["generation"] == 1
        assert f.json()["target"]["item"] == "D1"
        assert f.headers["cache-control"] == "private, no-store"
        assert 0 < int(f.headers["X-Device-TTL-Ms"]) <= 3600000
        version = f.headers["X-Device-Version"]
        changed = send(c, "改为 60 Hz", sid, version=version)
        assert changed.json()["outcome"] == "yes"
        current = focus(c, sid)
        assert current.json()["target"]["mode"] == "1080p 60Hz"
        assert int(current.headers["X-Device-Version"]) > int(version)
        assert send(c, "忘记设备", sid, version=version).status_code == 409
        assert focus(c, sid).json() == current.json()
        assert not lab.controls.docs


@pytest.mark.parametrize("case", ["none", "if_match", "focus", "duplicate", "stale", "wrong", "forged"])
def test_http_stale_header(lab, case):
    """TEST-409 / SC-409 错误、重复和仅由请求体提供的版本均在取证前被拒绝。"""
    with browser(build(lab)) as c:
        sid = send(c, chain("D2").question).json()["session_id"]
        before = focus(c, sid)
        version = before.headers["X-Device-Version"]
        headers = [("If-Match", "1"), ("X-Device-Version", version)]
        options = {"none": [], "if_match": headers[:1], "focus": headers[1:],
                   "duplicate": headers + headers[1:], "stale": headers[:1] + [("X-Device-Version", "0")],
                   "wrong": [("If-Match", "2"), headers[1]], "forged": []}
        r = c.post("/query", headers=options[case],
                   json={"query": "改成 60 Hz", "session_id": sid, "generation": 1, "version": version})
        assert r.status_code == 409 and focus(c, sid).json() == before.json()
        assert lab.books.calls["embedding"] == 4


def test_different_apps_same_resources(lab):
    """TEST-409 / SC-409 即便复用同一目录、规划器与签名身份，也不共用当前设备。"""
    with browser(build(lab)) as a, browser(build(lab)) as b:
        sid = send(a, chain("D2").question).json()["session_id"]
        assert focus(b, sid).status_code == 401
        b.cookies.update(a.cookies)
        assert focus(b, sid).status_code == 404
        assert send(b, "再查一下", sid, version=2).status_code == 404
        assert send(b, "再查一下").json()["outcome"] == "clarify"
        assert focus(a, sid).json()["target"]["item"] == "D2"


@pytest.mark.parametrize("invalid", [{"query": None}, {"query": object()}, {"show_origins": 1}, {"clock": None}])
def test_explicit_workbench_configuration(lab, invalid):
    from knowledge.api.session_workbench import create_session_workbench

    with pytest.raises(ValueError):
        create_session_workbench(**(dict(query=lab.query) | invalid))


def consume(c, task):
    stream = c.get("/stream/" + task)
    assert stream.status_code == 200
    frames = events(stream)
    assert frames[0] == ("ready", {})
    assert frames[-1][0] == "final" and sum(name == "final" for name, _ in frames) == 1
    for name, data in frames[1:-1]:
        assert name in ("node_log", "progress")
        assert "answer" not in data and "citation_origins" not in data and "原片" not in str(data)
    return frames


@pytest.mark.parametrize("stream", [True, False])
@pytest.mark.parametrize("origins,prefer", [(True, True), (True, False), (False, True), (False, False)])
def test_session_citation_authority(lab, stream, origins, prefer):
    """TEST-410 / SC-410 来源同时要求服务端授权和请求偏好，进度中没有答案。"""
    with browser(build(lab, origins)) as c:
        row = send(c, chain("D1").question, stream=stream, prefer=prefer).json()
        if stream:
            assert "answer" not in row and "citation_origins" not in row
            task = row["task_id"]
            frames = consume(c, task)
            assert any(name == "progress" for name, _ in frames)
            row = frames[-1][1]
            assert sse_util.get_sse_queue(task) is None
            assert tasks.query_progress(task)["answer"] == "" and "citation_origins" not in tasks._tasks_result[task]
            assert c.get("/stream/" + task).status_code == 404
        assert row["outcome"] == "no" and "答案已核验" in row["done_list"]
        assert row["answer"].count("原片") == 4
        assert ("citation_origins" in row) == (origins and prefer)
        if origins and prefer:
            assert {x["item"] for x in row["citation_origins"]} == {"H1", "D1", "S1", "S2"}


def test_http_queue_belongs_to_instance(lab):
    """TEST-410 / SC-410 猜到任务号或同名 Cookie 均不能跨应用订阅。"""
    with browser(build(lab)) as a, browser(build(lab)) as b, browser(build(lab)) as c:
        task = send(a, chain("D2").question, stream=True).json()["task_id"]
        b.cookies.update(a.cookies)
        assert b.get("/stream/" + task).status_code == 404
        assert c.get("/stream/" + task).status_code == 401
        queue = sse_util.get_sse_queue(task)
        assert queue.owner is a.app.state.query_owner and not queue.subscribed
        assert consume(a, task)[-1][1]["outcome"] == "yes"


@pytest.mark.parametrize("case", ["correct", "forget", "expired", "clock", "unavailable", "missing",
                                  "wrong_task", "type", "extra", "closed"])
def test_late_final(lab, case, monkeypatch):
    """TEST-411 / SC-411 终态已排队，延后订阅前旧答案、原片与引用一并隐藏。"""
    with browser(build(lab)) as c:
        pending = send(c, chain("D1").question, stream=True).json()
        task, sid = pending["task_id"], pending["session_id"]
        queue = sse_util.get_sse_queue(task)
        assert queue.finished and not queue.subscribed
        memory = c.app.state.session_service._memory
        if case in ("correct", "forget"):
            version = focus(c, sid).headers["X-Device-Version"]
            reply = send(c, "改成 60Hz" if case == "correct" else "忘记设备", sid, version=version).json()
            assert reply["outcome"] == ("yes" if case == "correct" else "forgotten")
        elif case == "expired":
            lab.now += memory.ttl
        elif case == "clock":
            lab.now = float("nan")
        elif case == "closed":
            c.app.state.session_service.close()
        elif case == "unavailable":
            def deny(*args, **kwargs):
                raise OSError("not public")

            monkeypatch.setattr(memory, "read", deny)
        else:
            queue.session_receipt = {"missing": None, "wrong_task": ("other", 2, None),
                                     "type": (task, True, None), "extra": (task, 2, None, 0)}[case]
        frames = consume(c, task)
        assert frames[-1][1] == {"status": "failed", "error": "query_failed", "answer": "",
                                 "outcome": "failed", "done_list": [], "running_list": []}
        assert all(x not in str(frames) for x in ("75Hz", "D1", "原片", "citation_origins", "not public"))
        assert sse_util.get_sse_queue(task) is None


@pytest.mark.parametrize("advance,expected", [(0, "clarify"), (3599, "clarify"), (3600, "failed")])
def test_delayed_correction_probe(lab, advance, expected):
    """TEST-411 / SC-411 试探性更正已经撤下旧目标，原目标期限仍约束尚未发出的澄清。"""
    with browser(build(lab)) as c:
        sid = send(c, chain("D2").question).json()["session_id"]
        version = focus(c, sid).headers["X-Device-Version"]
        task = send(c, "改为 60Hz？", sid, stream=True, version=version).json()["task_id"]
        assert focus(c, sid).json()["target"] is None
        lab.now += advance
        result = consume(c, task)[-1][1]
        assert result["outcome"] == expected
        assert ("新接法" in result["answer"]) == (expected == "clarify")


def test_replaced_during_receipt_check(lab, monkeypatch):
    """TEST-411 / SC-411 核对期间被替换时不再发送旧帧，也不能清理新队列。"""
    with browser(build(lab)) as c:
        task = send(c, chain("D2").question, stream=True).json()["task_id"]
        memory = c.app.state.session_service._memory
        read = memory.read
        replacements = []

        def replace(*args, **kwargs):
            row = read(*args, **kwargs)
            replacements.append(sse_util.create_sse_queue(task, owner=c.app.state.query_owner))
            return row

        monkeypatch.setattr(memory, "read", replace)
        try:
            frames = events(c.get("/stream/" + task))
            assert len(replacements) == 1 and sse_util.get_sse_queue(task) is replacements[0]
            assert frames[0][0] == "ready" and not any(name == "final" for name, _ in frames)
        finally:
            for queue in replacements:
                sse_util.remove_sse_queue(task, queue)


def submit_result(c, text, stream, sid=None):
    version = focus(c, sid).headers["X-Device-Version"] if sid else None
    response = send(c, text, sid, stream=stream, version=version)
    assert response.status_code == 200
    data = response.json()
    assert not sid or sid == data["session_id"]
    row = consume(c, data["task_id"])[-1][1] if stream else data
    assert row["status"] == "completed" and not row["error"] and not row["running_list"]
    return data["session_id"], row


@pytest.mark.parametrize("dock", HIGH)
@pytest.mark.parametrize("rate", [60, 75])
def test_http_transport_pairs(lab, dock, rate):
    """TEST-412 / SC-412 四种组合、双频、两种传输，答案和引用必须相同。"""
    question = chain(dock, f"1080p {rate}Hz").question
    expected = HIGH[dock] if rate == 75 else "yes"
    answers = []
    with browser(build(lab)) as c:
        for stream in (False, True):
            sid, row = submit_result(c, question, stream)
            answers.append((row["answer"], row["citation_origins"]))
            assert row["outcome"] == expected
            assert row["answer"].count("原片") == {"conflict": 5, "unknown": 3}.get(expected, 4)
            assert len(row["citation_origins"]) == (3 if expected == "unknown" else 4)
            target = focus(c, sid).json()["target"]
            assert (target is not None) == (expected in ("yes", "no"))
    assert answers[0] == answers[1] and lab.books.calls["embedding"] == 8


@pytest.mark.parametrize("stream", [True, False])
def test_mixed_session_rounds(lab, stream):
    """TEST-412 / SC-412 同一会话交替使用事件流和同步回答，明确撤回后不能复查。"""
    with browser(build(lab)) as c:
        sid, row = submit_result(c, "请问 h1 经扩展坞同时接 s2（HDMI）与 s1（VGA），1080p@75Hz 能用吗？", stream)
        assert row["outcome"] == "clarify"
        assert focus(c, sid).json()["target"]["kind"] == "pending"
        for i, (text, code) in enumerate([("我选 D1", "no"), ("改成60 Hz", "yes"), ("再查一下", "yes"),
                                           ("改为 75 赫兹", "no"), ("忘记设备", "forgotten"), ("再查一下", "clarify")]):
            _, answer = submit_result(c, text, stream if i % 2 else not stream, sid)
            assert answer["outcome"] == code
            if code in ("yes", "no"):
                assert len(answer["citation_origins"]) == 4
                assert ("60Hz" if code == "yes" else "75Hz") in answer["answer"]
            else:
                assert "citation_origins" not in answer
                assert focus(c, sid).json()["target"] is None
        assert lab.books.calls["embedding"] == 16
        assert not lab.controls.docs


@pytest.mark.parametrize("kind", ["focus", "validate", "stream", "sync"])
def test_storage_exception_is_private(lab, monkeypatch, kind):
    """TEST-411 / SC-411 未预期的存储异常不得回显内容或将上一答案标成功。"""
    with browser(build(lab)) as c:
        submitted = send(c, chain("D2").question, stream=kind == "stream").json()
        sid = submitted["session_id"]
        memory = c.app.state.session_service._memory
        version = focus(c, sid).headers["X-Device-Version"]

        def fault(*args, **kwargs):
            raise RuntimeError("private failure")

        if kind == "sync":
            release = query_router.release_query

            def stop(task):
                release(task)
                monkeypatch.setattr(memory, "read", fault)

            monkeypatch.setattr(query_router, "release_query", stop)
        else:
            monkeypatch.setattr(memory, "read", fault)
        if kind in ("focus", "validate"):
            response = focus(c, sid) if kind == "focus" else send(c, "再查一下", sid, version=version)
            assert response.status_code == 503 and response.json() == {"detail": "memory_unavailable"}
        else:
            if kind == "sync":
                result = send(c, "再查一下", sid, version=version).json()
            else:
                result = consume(c, submitted["task_id"])[-1][1]
            assert result["outcome"] == "failed" and not result["answer"]
            assert "citation_origins" not in result and "private" not in str(result)
