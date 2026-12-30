"""匿名凭证、历史、派生数据与清空的离线验证。"""
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

ORIGIN = "https://testserver"


def client(app):
    return TestClient(app, base_url=ORIGIN, headers={"Origin": ORIGIN})


def submit(c, sid=None, **kw):
    return c.post("/query", json={"query": "D", "session_id": sid, **kw})


def test_identity(controls, replay, monkeypatch):
    """TEST-028 / SC-028 匿名签发、伪造、过期与密钥缺失。"""
    from knowledge.api.query_router import create_query_app

    with client(create_query_app()) as c:
        response = submit(c)
        header = response.headers.get("set-cookie", "").lower()
        assert "httponly" in header and "secure" in header and "samesite=strict" in header
        sid = response.json()["session_id"]
        assert submit(c, sid).json()["answer"] == "ok"
        assert len(controls.docs) == 1
        key, token = next(iter(c.cookies.items()))
        c.cookies.clear()
        assert submit(c, sid, user_id=sid).status_code == 401
        c.cookies.set(key, token + "tampered")
        assert submit(c, sid).status_code == 401
        c.cookies.clear()
        c.cookies.set(key, token)
        from knowledge.api import query_access
        monkeypatch.setattr(query_access, "_now", lambda: 10**11)
        assert submit(c, sid).status_code == 401
        monkeypatch.delenv("QUERY_SIGNING_KEY")
        assert submit(c).status_code == 503
        assert replay.writes.count("assistant") == 2


def test_private_endpoints(controls, replay, monkeypatch):
    """TEST-029 / SC-029 另一个主体不能触碰任务、读取结果或删除。"""
    from uuid import uuid4
    from knowledge.api import query_router
    from knowledge.api.app import app
    from knowledge.utils import sse_util, task_utils

    touched = []
    monkeypatch.setattr(query_router, "get_recent_messages", lambda *a, **kw: touched.append("read") or [])
    monkeypatch.setattr(query_router, "clear_history", lambda *a, **kw: touched.append("delete") or 1)
    with client(app) as owner, client(app) as other:
        row = submit(owner, is_stream=True).json()
        sid, tid = row["session_id"], row["task_id"]
        submit(other)
        events = sse_util.get_sse_queue(tid)
        before = events.qsize()
        assert other.get("/status/" + tid).status_code == 404
        assert other.get("/stream/" + tid).status_code == 404
        assert submit(other, sid).status_code == 404
        assert other.get("/history/" + sid).status_code == 404
        assert other.delete("/history/" + sid).status_code == 404
        assert not touched and replay.writes.count("assistant") == 2
        assert sse_util.get_sse_queue(tid) is events and events.qsize() == before
        assert owner.get("/status/" + tid).json()["answer"] == "ok"
        assert owner.get("/status/" + sid).status_code == 404
        uid = str(uuid4())
        task_utils.update_task_status(uid, "completed")
        task_utils.set_task_result(uid, "answer", "hidden")
        assert other.get("/status/" + uid).json() == dict(
            status="completed", answer="", error="", done_list=[], running_list=[])
        assert other.get("/stream/" + uid).status_code == 404


def test_origin_and_legacy(controls, replay):
    """TEST-030 / SC-030 两个入口均拒绝跨站和旧号，前端显式重建。"""
    from knowledge.api import query_router
    from knowledge.api.app import app

    for instance in (app, query_router.app):
        with client(instance) as c:
            assert submit(c, "sess-legacy").status_code == 401
            sid = submit(c).json()["session_id"]
            assert submit(c, "sess-legacy").status_code == 404
            for origin in ("https://untrusted.invalid", "null"):
                headers = {"Origin": origin}
                response = c.post("/query", json={"query": "D"}, headers=headers)
                assert response.status_code == 403
                assert "access-control-allow-origin" not in response.headers
                assert c.delete("/history/" + sid, headers=headers).status_code == 403
            c.headers.pop("origin")
            assert submit(c).status_code == 403
    assert len(controls.docs) == 2
    page = Path("knowledge/front/chat.html").read_text(encoding="utf-8")
    # 页面随机 DOM 元素 ID 与会话无关，检查全部会话赋值来源。
    assert [line.strip() for line in page.splitlines() if "sessionId =" in line] == [
        "let sessionId = localStorage.getItem('kb_session_id');",
        "sessionId = null;", "sessionId = data.session_id;"]
    assert "confirm(" in page and "新建会话" in page


def test_window_and_role(controls, monkeypatch):
    """TEST-031 / SC-031 时间并列按 ID；真实角色和成对记录各出现一次。"""
    from knowledge.processor.query_process.nodes.answer_output import AnswerOutputNode
    from knowledge.tools import mongo_history_utils as history
    from knowledge.api import query_router

    class Cursor(list):
        def sort(self, fields, direction=None):
            for key, order in reversed([(fields, direction)] if direction else fields):
                super().sort(key=lambda r: r[key], reverse=order < 0)
            return self

        def limit(self, n):
            return self[:n]

    class Table:
        def find(self, where):
            assert where == {"session_id": "mine"}
            return Cursor(dict(timestamp=i // 3, _id=i) for i in range(16, 0, -1))

        def update_one(self, where, update):
            assert where["session_id"] == "mine"
            return SimpleNamespace(matched_count=0)

    monkeypatch.setattr(history, "_get_collection", Table)
    rows = history.get_recent_messages("mine")
    assert [r["_id"] for r in rows] == [str(i) for i in range(7, 17)]
    assert history.save_chat_message("mine", "user", "Q", message_id="1" * 24) == ""
    records = [dict(role="user", text="Q"), dict(role="assistant", text="A"),
               dict(user_question="U", assistant_answer="R")]
    text, _ = AnswerOutputNode._format_history(records, 500)
    assert text.splitlines() == ["用户: Q", "助手: A", "用户: U", "助手: R"]
    monkeypatch.setattr(query_router, "get_recent_messages", lambda *a, **kw: records)
    monkeypatch.setattr(query_router.query_app, "stream", lambda s: iter([{"answer_output": {"answer": "ok"}}]))
    with client(query_router.app) as c:
        path = "/history/" + submit(c).json()["session_id"]
        for limit in ("0", "101", "-1", "1.0", "abc"):
            assert c.get(path, params={"limit": limit}).status_code == 422
        for limit in (1, 100):
            payload = c.get(path, params={"limit": limit}).json()
            assert [r["text"] for r in payload["items"]] == ["Q", "A", "U", "R"]


def test_memory_cursor(controls, monkeypatch, caplog):
    """TEST-032 / SC-032 成功配对、重放、增量摘要与真实键。"""
    from knowledge.processor.query_process.nodes.answer_output import AnswerOutputNode
    from knowledge.processor.query_process.config import QueryConfig
    from knowledge.tools import chat_memory_utils as mem, mongo_history_utils as hist
    from knowledge.tools import llm_utils, embedding_utils

    node = AnswerOutputNode(QueryConfig(memory_summary_every_n_messages=6, long_term_memory_enabled=True))
    rows, answers, updates, prompts, fragments = [], [], [], [], []
    state = {"original_query": "D", "answer": "ok", "session_id": "mine"}
    monkeypatch.setattr(hist, "save_chat_message", lambda **kw: answers.append(kw) or "a1")
    state["message_id"] = "u1"
    node._write_history(state)
    assert state.get("assistant_message_id") == "a1" and answers[0]["reply_to"] == "u1"

    def read_summary(sid, *, strict):
        assert strict
        return updates[-1] if updates else {}

    monkeypatch.setattr(mem, "get_memory_summary", read_summary)
    monkeypatch.setattr(mem, "upsert_memory_summary", lambda **kw: updates.append(kw))
    monkeypatch.setattr(hist, "summary_delta", lambda sid, after:
                        rows[int(after or 0):], raising=False)
    monkeypatch.setattr(embedding_utils, "generate_hybrid_embeddings",
                        lambda texts: {"dense": [[1]], "sparse": [{}]})
    monkeypatch.setattr(mem, "get_milvus_client", lambda: SimpleNamespace(
        has_collection=lambda **kw: True,
        query=lambda **kw: [row for row in fragments if row["memory_id"] in kw["filter"]],
        insert=lambda **kw: fragments.extend(kw["data"])))
    monkeypatch.setattr(llm_utils, "get_llm_client", lambda **kw: SimpleNamespace(
        invoke=lambda prompt: prompts.append(prompt) or SimpleNamespace(content='{"summary":"prior"}')))
    for size in (6, 12, 14, 18):
        for i in range(len(rows) + 1, size + 1):
            rows.append(dict(role="user" if i % 2 else "assistant", text=f"row-{i:02d}", _id=str(i)))
        state.update(message_id=str(size-1), assistant_message_id=str(size))
        node._update_long_term_memory(state)
        node._update_long_term_memory(state)
    assert [x["message_count"] for x in updates] == [6, 12, 18]
    assert len(prompts) == 3 and "prior" in prompts[1] and "row-01" not in prompts[1]
    assert "row-13" in prompts[2] and "row-18" in prompts[2]
    assert [row["memory_id"] for row in fragments] == [
        mem.build_memory_id("mine", str(i-1), str(i)) for i in (6, 12, 14, 18)]
    for key in ("message_id", "assistant_message_id"):
        node._update_long_term_memory({**state, key: ""})
    assert len(fragments) == 4 and "missing_message_id" in caplog.text


def test_summary_read_timeout(controls, monkeypatch):
    """TEST-032 / SC-032 摘要读超时不从头生成，恢复后重放仍只写一次。"""
    from knowledge.processor.query_process.config import QueryConfig
    from knowledge.processor.query_process.nodes.answer_output import AnswerOutputNode
    from knowledge.tools import chat_memory_utils as mem, llm_utils, mongo_history_utils as hist

    class Summaries:
        def __init__(self):
            self.doc = None
            self.timeout = False
            self.writes = []

        def find_one(self, where):
            if self.timeout:
                raise TimeoutError("synthetic_timeout")
            return dict(self.doc) if self.doc else None

        def update_one(self, where, update, upsert):
            self.doc = {"_id": "fixture", **update["$set"]}
            self.writes.append(self.doc["source_message_ids"][-1])

    table = Summaries()
    prompts, cursors = [], []
    rows = [dict(_id=str(i), role="user" if i % 2 else "assistant", text=f"row-{i}")
            for i in range(1, 7)]

    def delta(sid, after):
        cursors.append(after)
        return rows[int(after or 0):]

    def summarize(prompt):
        prompts.append(prompt)
        return SimpleNamespace(content='{"summary":"prior"}')

    monkeypatch.setattr(mem, "_get_summary_collection", lambda: table)
    monkeypatch.setattr(mem, "save_memory_snippet", lambda **kw: True)
    monkeypatch.setattr(hist, "summary_delta", delta)
    monkeypatch.setattr(llm_utils, "get_llm_client", lambda **kw: SimpleNamespace(invoke=summarize))
    node = AnswerOutputNode(QueryConfig(memory_summary_every_n_messages=6, long_term_memory_enabled=True))
    state = dict(session_id="fixture", original_query="D", answer="ok",
                 message_id="5", assistant_message_id="6")
    for timeout in (False, True, False):
        table.timeout = timeout
        node._update_long_term_memory(state)
    assert (len(prompts), table.writes, cursors) == (1, ["6"], ["", "6"])
    assert table.doc["message_count"] == 6


@pytest.mark.parametrize("advanced", [False, True])
def test_summary_stale_update(controls, monkeypatch, advanced):
    """TEST-032 / SC-032 生成期间水位已推进，迟到结果不能覆盖新摘要或另插一行。"""
    from knowledge.processor.query_process.config import QueryConfig
    from knowledge.processor.query_process.nodes.answer_output import AnswerOutputNode
    from knowledge.tools import chat_memory_utils as mem, llm_utils, mongo_history_utils as hist

    previous = [str(i) for i in range(1, 7)]
    current = [str(i) for i in range(7, 13)]
    saved = dict(_id="fixture", scope_type="session", scope_id="mine",
                 message_count=6, source_message_ids=previous, summary="old")
    writes = []

    def update(where, change, upsert):
        if all(saved.get(k) == v for k, v in where.items()) or upsert:
            writes.append(change["$set"]["summary"])
            saved.update(change["$set"])

    def summarize(prompt):
        if advanced:
            saved.update(message_count=12, source_message_ids=current, summary="new")
        return SimpleNamespace(content='{"summary":"late"}')

    table = SimpleNamespace(find_one=lambda where: dict(saved), update_one=update)
    monkeypatch.setattr(mem, "_get_summary_collection", lambda: table)
    monkeypatch.setattr(mem, "save_memory_snippet", lambda **kw: True)
    monkeypatch.setattr(hist, "summary_delta", lambda sid, after: [
        dict(_id=i, role="user" if int(i) % 2 else "assistant", text=f"row-{i}") for i in current
    ] if after == "6" else [])
    monkeypatch.setattr(llm_utils, "get_llm_client", lambda **kw: SimpleNamespace(invoke=summarize))
    node = AnswerOutputNode(QueryConfig(memory_summary_every_n_messages=6, long_term_memory_enabled=True))
    node._update_long_term_memory(dict(session_id="mine", original_query="D", answer="ok",
                                      message_id="11", assistant_message_id="12"))
    assert saved["message_count"] == 12 and saved["source_message_ids"] == current
    if advanced:
        assert saved["summary"] == "new" and not writes
    else:
        assert saved["summary"] == "late" and writes == ["late"]


def test_clear_replay(controls, replay, monkeypatch):
    """TEST-033 / SC-033 部分失败和丢响应重试都只指向旧代次。"""
    from knowledge.api import query_router as router, query_access as access
    from knowledge.tools import chat_memory_utils as mem
    from knowledge.utils.task_utils import query_session
    from knowledge.processor.query_process.nodes.answer_output import AnswerOutputNode
    from fastapi import HTTPException

    messages, summaries, fragments = {}, set(), set()
    first = []
    class Summary:
        def delete_many(self, where):
            assert where["scope_type"] == "session"
            summaries.discard(where["scope_id"])

        def find_one(self, where):
            return True if where["scope_id"] in summaries else None

    class Vector:
        def has_collection(self, **kw):
            return True

        def delete(self, **kw):
            if not first:
                first.append(1)
                raise RuntimeError("unavailable")
            for scope in list(fragments):
                if scope in kw["filter"]:
                    fragments.remove(scope)

        def query(self, **kw):
            return [s for s in fragments if s in kw["filter"]]

    monkeypatch.setattr(mem, "_get_summary_collection", Summary)
    monkeypatch.setattr(mem, "get_milvus_client", Vector)
    with client(router.app) as c:
        row = submit(c, is_stream=True).json()
        sid, tid = row["session_id"], row["task_id"]
        old = query_session(tid)
        path = "/history/" + sid
        monkeypatch.setattr(router, "get_recent_messages", lambda scope, limit: messages.get(scope, []))
        monkeypatch.setattr(router, "clear_history", lambda scope: len(messages.pop(scope, [])))
        for key in (old.scope, "other"):
            messages[key] = [{"role": "user", "text": "old"}]
            summaries.add(key)
            fragments.add(key)
        assert c.get(path).json().get("generation") == 1
        assert c.delete(path).status_code == 400
        headers = {"Idempotency-Key": "stable-one", "If-Match": "1"}
        pending = c.delete(path, headers=headers)
        assert pending.status_code == 202 and pending.json()["status"] == "pending"
        assert pending.json()["generation"] == 2 and c.get(path).json()["items"] == []
        assert old.scope not in summaries and old.scope in fragments
        assert c.get("/stream/" + tid).status_code == 404
        with pytest.raises(HTTPException):
            AnswerOutputNode()._write_history({"task_id": tid, "session_id": old.scope, "answer": "late"})
        assert replay.writes.count("assistant") == 1
        new = access.session_for(old.actor, sid)
        messages[new.scope] = [{"role": "user", "text": "new"}]
        for _ in range(2):
            result = c.delete(path, headers=headers)
            assert result.status_code == 200 and result.json()["deleted_count"] == 1
            assert result.json()["generation"] == 2
            assert c.get(path).json()["items"][0]["text"] == "new"
        assert fragments == summaries == {"other"} and "other" in messages
        assert c.delete(path, headers={**headers, "If-Match": "2"}).status_code == 409
        assert c.delete(path, headers={**headers, "Idempotency-Key": "stale"}).status_code == 409
        headers = {"Idempotency-Key": "stable-two", "If-Match": "2"}
        assert c.delete(path, headers=headers).json()["generation"] == 3
        current = access.session_for(old.actor, sid)
        messages[current.scope] = [{"role": "user", "text": "keep"}]
        assert c.delete(path, headers=headers).json()["generation"] == 3
        assert c.get(path).json()["items"][0]["text"] == "keep"
        monkeypatch.setattr(access, "_controls", lambda: 1 / 0)
        assert c.get(path).status_code == 503 and c.delete(path, headers=headers).status_code == 503


def test_clear_ack_loss(controls, replay, monkeypatch):
    """TEST-033 / SC-033 写入成功但确认超时，旧流立即停发，重试只撤销原代次。"""
    import asyncio
    from knowledge.api import query_router as router
    from knowledge.api.app import app
    from knowledge.tools import chat_memory_utils as mem
    from knowledge.utils import sse_util as sse, task_utils as tasks

    update = controls.update_one

    def lose_ack(where, change):
        result = update(where, change)
        if where["generation"] == 1:
            raise TimeoutError
        return result

    messages = {}
    monkeypatch.setattr(controls, "update_one", lose_ack)
    monkeypatch.setattr(router, "get_recent_messages", lambda scope, limit: messages.get(scope, []))
    monkeypatch.setattr(router, "clear_history", lambda scope: len(messages.pop(scope, [])))
    monkeypatch.setattr(mem, "clear_summary", lambda scope: None)
    monkeypatch.setattr(mem, "clear_fragments", lambda scope: None)

    async def exercise(c):
        row = submit(c, is_stream=True).json()
        sid, tid = row["session_id"], row["task_id"]
        path = "/history/" + sid
        headers = {"Idempotency-Key": "clear-lost-ack", "If-Match": "1"}
        messages[tasks.query_session(tid).scope] = [{"role": "user", "text": "old"}]
        request = SimpleNamespace(is_disconnected=lambda: asyncio.sleep(0, result=False))
        stream = sse.sse_generator(tid, request, sse.claim_queue(tid))
        assert (await anext(stream)).startswith("event: ready")
        assert c.delete(path, headers=headers).status_code == 503
        assert c.get(path).json()["generation"] == 2
        assert c.get("/status/" + tid).status_code == 404
        assert [event.splitlines()[0] async for event in stream] == []

        # 模拟已登记旧任务在撤销后才创建队列。重试要回收它，同时保护新一轮。
        sse.create_sse_queue(tid)
        new_tid = submit(c, sid, is_stream=True).json()["task_id"]
        messages[tasks.query_session(new_tid).scope] = [{"role": "user", "text": "new"}]
        retried = c.delete(path, headers=headers)
        assert retried.status_code == 200 and retried.json()["deleted_count"] == 1
        assert retried.json()["generation"] == 2
        assert sse.get_sse_queue(tid) is None
        assert c.get(path).json()["items"][0]["text"] == "new"
        fresh = c.get("/stream/" + new_tid)
        assert fresh.status_code == 200 and "event: delta" in fresh.text
        assert fresh.text.count("event: final") == 1

    with client(app) as c:
        asyncio.run(exercise(c))


def test_clear_during_pack(isolated, monkeypatch):
    """TEST-033 / SC-033 事件打包时撤销旧队列，已出队的正文也不得交付。"""
    import asyncio
    from knowledge.utils import sse_util as sse

    tid = "fixture-revoked"
    instance = sse.create_sse_queue(tid)
    sse.push_sse_event(tid, sse.SSEEvent.DELTA, {"delta": "synthetic"})
    pack = sse._sse_pack

    def revoke_during_pack(event, data):
        if event == sse.SSEEvent.DELTA:
            sse.remove_sse_queue(tid, instance)
        return pack(event, data)

    monkeypatch.setattr(sse, "_sse_pack", revoke_during_pack)

    async def exercise():
        request = SimpleNamespace(is_disconnected=lambda: asyncio.sleep(0, result=False))
        stream = sse.sse_generator(tid, request, instance)
        assert (await anext(stream)).startswith("event: ready")
        assert await anext(stream, None) is None

    asyncio.run(exercise())


def test_clear_client(isolated):
    """TEST-033 / SC-033 前端在提交前保留清理目标和原始请求键。"""
    script = Path("knowledge/front/chat.html").read_text(encoding="utf-8")
    block = script.split("btnClear.addEventListener('click'")[1]
    assert block.index("localStorage.setItem") < block.index("method: 'DELETE'")
    assert "Idempotency-Key" in block and "If-Match" in block
    assert "res.status === 202" in block and "清理待重试" in block
