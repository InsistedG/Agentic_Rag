"""SC-423 / TEST-423 · 双接法的同步提交与页面交付。"""
from itertools import permutations

import pytest
from fastapi.testclient import TestClient

from knowledge.test.query.bge_markdown import corpus
from knowledge.test.query.test_catalog_session_query import HIGH
from knowledge.utils import task_utils as tasks


ORIGIN = "http://127.0.0.1:18778"
PAGE = "/front/chat.html"
BODY = {"left": "D1", "right": "D2", "hz": 75}


@pytest.fixture
def client(isolated, monkeypatch):
    from knowledge.test.query.paired_display_preview import create_preview
    with TestClient(create_preview(monkeypatch, ORIGIN), base_url=ORIGIN, headers={"Origin": ORIGIN}) as c:
        yield c


@pytest.mark.parametrize("origin", [None, ORIGIN[:-1]+"7", ORIGIN+"/", "http://localhost:18778"])
def test_origin(monkeypatch, origin):
    from knowledge.test.query.paired_display_preview import create_preview
    with pytest.raises(ValueError):
        create_preview(monkeypatch, origin)


def test_page(client):
    assert {r.path for r in client.app.routes} == {PAGE, "/query"}
    r = client.get(PAGE)
    assert r.status_code == 200 and "扩展坞" in r.text and "对比" in r.text
    assert "no-store" in r.headers["cache-control"]
    for part in ("default-src 'none'", "connect-src 'self'", "frame-ancestors 'none'", "form-action 'none'"):
        assert part in r.headers["content-security-policy"]
    assert client.get(PAGE, headers={"Host": "other.invalid"}).status_code == 400
    assert client.post("/query", json=BODY, headers={"Origin": ORIGIN[:-1]+"7"}).status_code == 403
    assert not client.cookies


@pytest.mark.parametrize("patch", [
    {"left": "D2"}, {"right": "D1"}, {"left": "d1"}, {"right": "D4"}, {"right": "D2\n"},
    {"hz": True}, {"hz": None}, {"hz": 75.0}, {"hz": "75"}, {"hz": 120},
    {"query": "SYNTHETIC_PRIVATE"}, {"session_id": "SYNTHETIC_PRIVATE"}, {"collect_origins": True},
])
def test_invalid_not_dispatched(client, patch, monkeypatch):
    monkeypatch.setattr(tasks, "register_query", lambda *a, **k: pytest.fail("不得登记"))
    r = client.post("/query", json=BODY | patch)
    assert r.status_code == 422 and r.json() == {"detail": "invalid_request"}
    assert not client.cookies


@pytest.mark.parametrize("left,right", list(permutations(HIGH, 2)))
@pytest.mark.parametrize("hz", [60, 75])
def test_deliver_both(client, left, right, hz):
    r = client.post("/query", json=dict(left=left, right=right, hz=hz))
    assert r.status_code == 200 and "no-store" in r.headers["cache-control"]
    assert list(client.cookies) == ["paired_preview_18778"]
    group = r.json()
    assert set(group) == {"mode", "rows"} and group["mode"] == f"1080p {hz}Hz"
    docs = {(x["item_name"], x["chunk_id"]): x["content"].splitlines() for x in corpus()}
    for dock, row in zip((left, right), group["rows"], strict=True):
        assert set(row) == {"dock", "outcome", "attempts", "rounds", "evidence"}
        code = HIGH[dock] if hz == 75 else "yes"
        assert (row["dock"], row["outcome"]) == (dock, code)
        assert row["attempts"] == 4+int(code == "unknown") and row["rounds"] == int(code == "unknown")
        evidence = row["evidence"]
        assert list(evidence) == [dock, "H1", "S1", "S2"]
        for item, clips in evidence.items():
            assert len(clips) == ({"conflict": 2, "unknown": 0}.get(code, 1) if item == dock else 1)
            for clip in clips:
                assert set(clip) == {"chunk_id", "text", "polarity"}
                text = clip["text"]
                assert text in docs[item, clip["chunk_id"]] and group["mode"] in text
                assert clip["polarity"] == ("refutes" if "不支持" in text else "supports")
        if code == "conflict":
            a, b = evidence[dock]
            assert a["chunk_id"] == b["chunk_id"] and a["polarity"] != b["polarity"]


@pytest.mark.parametrize("fault", ["normal", "exception", "failed", "order", "partial", "expired"])
def test_private_failure_and_release(client, fault, monkeypatch):
    from dataclasses import replace
    from knowledge.services.display_comparison_service import DisplayComparisonService
    original = DisplayComparisonService.compare
    seen = []

    def compare(self, state):
        seen.append(state["task_id"])
        if fault == "exception":
            raise RuntimeError("SYNTHETIC_PRIVATE")
        result = original(self, state)
        if fault == "failed":
            return replace(result, status="failed")
        if fault == "order":
            return replace(result, rows=result.rows[::-1])
        if fault == "partial":
            return replace(result, rows=result.rows[:1])
        if fault == "expired":
            tasks.release_query(state["task_id"])
        return result

    monkeypatch.setattr(DisplayComparisonService, "compare", compare)
    r = client.post("/query", json=BODY)
    if fault == "normal":
        assert r.status_code == 200
    else:
        assert r.status_code == 503 and r.json() == {"detail": "comparison_unavailable"}
    key, = seen
    assert key not in tasks._in_flight.values() and key not in r.text
    assert not tasks.get_task_result(key, "answer")
    assert tasks.get_task_status(key) in ("completed", "failed", "")


@pytest.mark.parametrize("corruption", ["answer", "missing", "moved", "outcome", "extra", "mode", "attempts"])
def test_inconsistent_projection_rejected(client, corruption, monkeypatch):
    from dataclasses import replace
    from knowledge.services.display_comparison_service import DisplayComparisonService
    original = DisplayComparisonService.compare

    def invalid(self, state):
        result = original(self, state)
        left, right = result.rows
        out = right.outcome
        patch = {
            "answer": dict(text=left.outcome.text),
            "missing": dict(citations=out.citations[1:]),
            "moved": dict(citations=left.outcome.citations),
            "outcome": dict(code="no"), "extra": dict(citations=out.citations*2),
            "attempts": dict(attempts=10),
        }.get(corruption, {})
        right = replace(right, outcome=replace(out, **patch),
                        mode="1080p 60Hz" if corruption == "mode" else right.mode)
        return replace(result, rows=(left, right))

    monkeypatch.setattr(DisplayComparisonService, "compare", invalid)
    r = client.post("/query", json=BODY)
    assert r.status_code == 503 and r.json() == {"detail": "comparison_unavailable"}


@pytest.mark.parametrize("fault", ["ok", "busy", "down", "partial", "expired"])
def test_release_one_shot_slot(client, monkeypatch, fault):
    """SC-423 / TEST-423 · 临时身份不得让已结束的比较继续占用容量。"""
    from knowledge.api.query_access import WorkbenchSessions
    from knowledge.services.display_comparison_service import DisplayComparisonService

    original = tasks.register_query
    seen = []

    def register(session, *, owner):
        seen.append(session)
        assert session.is_current() and len(session.directory) == 1
        if fault == "busy":
            return None
        if fault == "down":
            raise RuntimeError("SYNTHETIC_UNAVAILABLE")
        return original(session, owner=owner)

    monkeypatch.setattr(WorkbenchSessions, "CAPACITY", 1)
    with monkeypatch.context() as patch:
        patch.setattr(tasks, "register_query", register)
        if fault == "partial":
            patch.setattr(DisplayComparisonService, "compare", lambda *_: None)
        if fault == "expired":
            def expired(self, state):
                tasks.release_query(state["task_id"])
                return None
            patch.setattr(DisplayComparisonService, "compare", expired)
        response = client.post("/query", json=BODY)
        assert response.status_code == {"ok": 200, "busy": 409}.get(fault, 503)
        assert "SYNTHETIC_UNAVAILABLE" not in response.text
    assert client.post("/query", json=BODY).status_code == 200
    first, = seen
    assert not first.is_current() and len(first.directory) == 0


def test_one_shot_capacity_and_cleanup_guard():
    from fastapi import HTTPException
    from knowledge.api.query_access import WorkbenchSessions
    directory = WorkbenchSessions()
    directory.CAPACITY = 1
    with directory.one_shot("actor") as first:
        assert first.is_current()
        with pytest.raises(HTTPException) as exc:
            with directory.one_shot("other"):
                pytest.fail("不得绕过在途容量")
        assert exc.value.status_code == 503
    assert not first.is_current() and len(directory) == 0
    persistent = WorkbenchSessions(on_expire=lambda key: pytest.fail("不能代替到期回收"))
    with pytest.raises(ValueError):
        with persistent.one_shot("actor"):
            pytest.fail("有记忆的会话不允许使用一次性接口")
    assert len(persistent) == 0


def test_one_shot_does_not_revoke_reused_id(monkeypatch):
    from knowledge.api import query_access as access
    directory = access.WorkbenchSessions()
    clock = [0.]
    monkeypatch.setattr(access, "monotonic", lambda: clock[0])
    monkeypatch.setattr(access.secrets, "token_hex", lambda n: "a" * (2*n))
    with directory.one_shot("actor") as first:
        clock[0] += directory.IDLE_SECONDS
        other = directory.resolve("actor", None)
        assert not first.is_current() and other.sid == first.sid
    assert other.is_current() and len(directory) == 1


def test_concurrent_one_shot_slot(client, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    from knowledge.api.query_access import WorkbenchSessions
    from knowledge.services.display_comparison_service import DisplayComparisonService
    entered, resume = Event(), Event()
    original = DisplayComparisonService.compare

    def pause(self, state):
        entered.set()
        assert resume.wait(6)
        return original(self, state)

    monkeypatch.setattr(WorkbenchSessions, "CAPACITY", 1)
    monkeypatch.setattr(DisplayComparisonService, "compare", pause)
    with ThreadPoolExecutor(1) as worker:
        pending = worker.submit(client.post, "/query", json=BODY)
        try:
            assert entered.wait(5)
            assert client.post("/query", json=BODY).status_code == 503
        finally:
            resume.set()
        assert pending.result(timeout=6).status_code == 200
    assert client.post("/query", json=BODY).status_code == 200
