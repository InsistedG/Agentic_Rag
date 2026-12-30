"""查询调度、订阅与终态的隔离回归。"""
import asyncio
import json
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from knowledge.api import query_router as router
from knowledge.utils import task_utils as tasks, sse_util as sse


def browser(app=router.app):
    return TestClient(app, base_url="https://testserver", headers={"Origin": "https://testserver"})


def submit(c, sid=None, stream=True, query="D"):
    return c.post("/query", json={"session_id": sid, "query": query, "is_stream": stream})


def test_concurrent(controls, replay, monkeypatch):
    """TEST-034 / SC-034 同会话并发拒绝，独立会话继续。"""
    entered, release = Event(), Event()
    calls = []
    def graph(state):
        calls.append(state["task_id"])
        if len(calls) == 1:
            entered.set()
            assert release.wait(5)
        yield {"answer_output": {"answer": "ok", "outcome": "answer"}}

    with browser() as c, ThreadPoolExecutor(1) as pool:
        sid = submit(c, stream=False).json()["session_id"]
        monkeypatch.setattr(router.query_app, "stream", graph)
        job = pool.submit(submit, c, sid)
        try:
            assert entered.wait(3)
            q = sse.get_sse_queue(calls[0])
            assert submit(c, sid, False).status_code == 409
            assert submit(c, sid).status_code == 409
            assert len(calls) == 1 and sse.get_sse_queue(calls[0]) is q
            assert tasks.get_task_status(calls[0]) == "processing"
            assert submit(c, stream=False).json()["answer"] == "ok"
        finally:
            release.set()
        row = job.result(timeout=4).json()
        assert submit(c, sid).status_code == 200
        queue = sse.claim_queue(row["task_id"])
        assert c.get("/stream/" + row["task_id"]).status_code == 409
        assert sse.get_sse_queue(row["task_id"]) is queue
        sse.remove_sse_queue(row["task_id"], queue)


def test_queue_lifecycle(controls, replay):
    """TEST-037 / SC-037 断开、迟到首次订阅、队列实例保护、到期回收。"""
    async def exercise():
        async def connected():
            return False
        stream = SimpleNamespace(is_disconnected=connected)
        tid = "fixture"
        old = sse.create_sse_queue(tid)
        sse.push_sse_event(tid, "final", {"status": "completed"})
        gen = sse.sse_generator(tid, stream)
        assert "ready" in await anext(gen)
        assert "final" in await anext(gen)
        fresh = sse.create_sse_queue(tid)
        assert await asyncio.wait_for(anext(gen, None), 2) is None
        assert old is not fresh and sse.get_sse_queue(tid) is fresh
        stream.is_disconnected = lambda: asyncio.sleep(0, result=True)
        events = [item async for item in sse.sse_generator(tid, stream)]
        assert len(events) == 1 and sse.get_sse_queue(tid) is None
    asyncio.run(exercise())
    with browser() as c:
        row = submit(c, query="?").json()
        sid, older = row["session_id"], row["task_id"]
        newer = submit(c, sid).json()["task_id"]
        assert len({older, newer, sid}) == 3
        assert c.get("/stream/" + sid).status_code == 404
        late = c.get("/stream/" + older)
        assert "请确认" in late.text and "event: delta" not in late.text
        assert sse.get_sse_queue(newer) is not None
        assert c.get("/stream/" + older).status_code == 404
        tasks.reap_queries(now=float("inf"))
        assert sse.get_sse_queue(newer) is None
        assert tasks.query_session(newer) is None and not tasks.get_task_status(newer)
        assert tasks.get_task_result(older, "answer") == ""


def events(response):
    return [(block.splitlines()[0][7:], json.loads(block.splitlines()[1][6:]))
            for block in response.text.strip().split("\n\n")]


def test_explicit_result(controls, replay, monkeypatch):
    """TEST-035 / SC-035 探测同步运行中事件循环、末更新与唯一终态。"""
    from knowledge.api.app import app
    from threading import get_ident
    threads = []

    def graph(state):
        threads.append(get_ident())
        tasks.add_running_task(state["task_id"], "rerank")
        yield {"answer_output": {"answer": "confirmed", "outcome": "answer"}}
        yield {"join": {}}

    monkeypatch.setattr(router.query_app, "stream", graph)
    with browser(app) as c:
        loop_tid = c.portal.call(get_ident)
        response = submit(c, stream=False).json()
        assert threads[0] != loop_tid
        assert response["answer"] == "confirmed" and response["status"] == "completed"
        tid = submit(c).json()["task_id"]
        rows = events(c.get("/stream/" + tid))
        assert [k for k, d in rows].count("final") == 1
        assert rows[0][0] == "ready" and rows[-1][1]["answer"] == "confirmed"
        status = c.get("/status/" + tid).json()
        assert status["status"] == rows[-1][1]["status"] == "completed"
        assert status["running_list"] == [] and status["answer"] == "confirmed"


@pytest.mark.parametrize("stream,mode", [(False, "raise"), (False, "empty"), (True, "partial"), (True, "empty")])
def test_generation_failure(controls, replay, monkeypatch, stream, mode):
    """TEST-036 / SC-036 中断、空答、同步异常不得写成功或自动重试。"""
    from knowledge.api.app import app
    from knowledge.tools import llm_utils
    from knowledge.processor.query_process.nodes.answer_output import AnswerOutputNode
    with browser(app) as c:
        sid = submit(c, stream=False).json()["session_id"]
        replay.writes.clear()
        calls, memory = [], []

        def invoke(prompt):
            calls.append("invoke")
            if mode == "raise":
                raise RuntimeError("failure")
            return SimpleNamespace(content="  ")

        def chunks(prompt):
            calls.append("stream")
            if mode == "partial":
                yield SimpleNamespace(content="unfinished")
                raise TimeoutError
            yield SimpleNamespace(content="")

        monkeypatch.setattr(AnswerOutputNode, "_update_long_term_memory",
                            lambda *args: memory.append("memory"))
        monkeypatch.setattr(llm_utils, "get_llm_client", lambda: SimpleNamespace(invoke=invoke, stream=chunks))
        data = submit(c, sid, stream).json()
        if stream:
            tid = data["task_id"]
            messages = events(c.get("/stream/" + tid))
            assert sum(k == "final" for k, v in messages) == 1
            if mode == "partial":
                assert any(k == "delta" and v["delta"] == "unfinished" for k, v in messages)
            data = messages[-1][1]
            status = c.get("/status/" + tid).json()
            assert status["status"] == "failed" and status["running_list"] == []
        assert data["answer"] == "" and data["error"] and data["status"] == "failed"
        assert len(calls) == 1 and not memory and "assistant" not in replay.writes
    page = Path("knowledge/front/chat.html").read_text(encoding="utf-8")
    assert "未完成" in page and "生成中" in page


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("reason", ["stop", "length", "content_filter"])
def test_finish_reason(controls, replay, monkeypatch, stream, reason):
    """TEST-036 / SC-036 非空残稿不可发布，流式结束原因可能只在空尾块。"""
    import httpx
    from knowledge.api.app import app
    from knowledge.processor.query_process.nodes.answer_output import AnswerOutputNode
    from knowledge.tools import llm_utils

    requests, memory = [], []

    def respond(request):
        requests.append(request.method)
        common = dict(id="fixture", created=123456, model="fixture")
        message = {"role": "assistant", "content": "synthetic"}
        if not stream:
            choice = dict(index=0, message=message, finish_reason=reason)
            return httpx.Response(200, json=dict(common, object="chat.completion", choices=[choice]))
        frames = []
        for delta, finish in ((message, None), ({}, reason)):
            choice = dict(index=0, delta=delta, finish_reason=finish)
            frame = dict(common, object="chat.completion.chunk", choices=[choice])
            frames.append("data: " + json.dumps(frame) + "\n\n")
        return httpx.Response(200, headers={"Content-Type": "text/event-stream"},
                              content=("".join(frames) + "data: [DONE]\n\n").encode())

    with httpx.Client(transport=httpx.MockTransport(respond)) as http, browser(app) as c:
        client = llm_utils.ChatOpenAI(model="fixture", api_key="fixture-only",
                                      base_url="https://example.invalid/v1", http_client=http)
        monkeypatch.setattr(llm_utils, "get_llm_client", lambda: client)
        monkeypatch.setattr(AnswerOutputNode, "_update_long_term_memory", lambda *a: memory.append(1))
        result = submit(c, stream=stream).json()
        if stream:
            tid = result["task_id"]
            rows = events(c.get("/stream/" + tid))
            assert [kind for kind, _ in rows].count("final") == 1 and rows[-1][0] == "final"
            result = rows[-1][1]
            status = c.get("/status/" + tid).json()
            assert status["status"] == result["status"] and status["answer"] == result["answer"]
        assert requests == ["POST"]
        expected = ("completed", "synthetic", 1, 1) if reason == "stop" else ("failed", "", 0, 0)
        assert (result["status"], result["answer"], replay.writes.count("assistant"), len(memory)) == expected


def test_failed_questions_excluded(isolated, monkeypatch):
    """TEST-036 / SC-036 无回答的用户问题不参与成功摘要。"""
    from knowledge.tools import mongo_history_utils as hist
    from bson import ObjectId
    ids = [ObjectId() for i in range(5)]
    rows = [dict(role="user", _id=ids[0]), dict(role="user", _id=ids[1]),
            dict(role="assistant", _id=ids[2], clarifies_message=str(ids[1])),
            dict(role="user", _id=ids[3]), dict(role="assistant", _id=ids[4], reply_to=str(ids[3]))]
    class Table:
        def find(self, where):
            assert where == {"session_id": "mine"}
            return SimpleNamespace(sort=lambda *args: rows)
    monkeypatch.setattr(hist, "_get_collection", Table)
    assert [r["_id"] for r in hist.summary_delta("mine", "")] == list(map(str, ids[-2:]))


def test_diagnostics(controls, replay, monkeypatch, caplog, capsys):
    """TEST-038 / SC-038 应用、SDK、评测、诊断事件与控制台的合成标记。"""
    import logging
    from knowledge.tools import chat_memory_utils as memory, milvus_utils as milvus
    from knowledge.evaluation.retrieval_evaluator import RetrievalEvaluator
    from knowledge.api.app import app
    from knowledge.processor.query_process.nodes.item_name_confirm import ItemNameConfirmNode

    caplog.set_level(logging.INFO)
    marker = "SYNTH_PRIVATE_9478"

    def fail(*a, **kw):
        raise RuntimeError(marker)

    with browser(app) as c:
        row = submit(c, query=marker).json()
        tid, sid = row["task_id"], row["session_id"]
        response = c.get("/stream/" + tid)
        messages = events(response)
        failure = c.post("/query", json={"query": {"content": marker}})
        monkeypatch.setattr(ItemNameConfirmNode, "_extract_item_names", fail)
        error = submit(c, sid, False, marker)
        assert error.json()["status"] == "failed"

    for name in ("import.neo4j", "import.embedding", "openai._base_client", "pymongo.command"):
        logging.getLogger(name).warning("client failure %s", marker)
    logging.getLogger("uvicorn.access").info('%s - "%s %s HTTP/%s" %d',
                                            "local", "GET", "/stream/" + tid, "1.1", 200)
    monkeypatch.setattr(milvus, "_client", None)
    monkeypatch.setattr(milvus, "MilvusClient", fail)
    assert milvus.get_milvus_client(marker) is None
    monkeypatch.setattr(memory, "_get_summary_collection", fail)
    assert memory.get_memory_summary(marker) == {}
    monkeypatch.setattr(router.query_app, "invoke", fail)
    evaluator = RetrievalEvaluator()
    records = evaluator._run_pipeline([{"query": marker}])
    rows, _, _ = evaluator._aggregate(records, [])
    assert rows[0]["error"] == "pipeline_error"
    assert replay.count
    body = error.json()
    assert body.pop("session_id") == sid  # 经授权的会话标识是响应契约的一部分。
    out = capsys.readouterr()
    diagnostics = (caplog.text + out.out + out.err + failure.text + json.dumps(body)
                   + json.dumps(rows) + response.text)
    assert marker not in diagnostics and sid not in diagnostics and tid not in diagnostics
    assert all(set(d) <= {"status", "done_list", "running_list", "msg"}
               for kind, d in messages if kind in ("progress", "node_log"))
    assert "console." not in Path("knowledge/front/chat.html").read_text(encoding="utf-8")


def test_client_diagnostics(isolated, monkeypatch, caplog):
    """TEST-038 / SC-038 存储、模型客户端连接参数及异常文本禁止出现在日志。"""
    import logging
    from knowledge.tools import mongo_history_utils as hist, reranker_utils as rr
    caplog.set_level(logging.INFO)
    marker = "SYNTH_CLIENT_6382"
    monkeypatch.setattr(hist, "_client", None)
    monkeypatch.setattr(hist, "get_config", lambda: SimpleNamespace(mongo_url=marker))
    monkeypatch.setattr(hist, "MongoClient", lambda *a, **kw: object())
    hist._get_client()
    monkeypatch.setattr(rr, "_reranker", None)
    monkeypatch.setenv("BGE_RERANKER_LARGE", marker)
    monkeypatch.setattr(rr, "FlagReranker", lambda **kw: (_ for _ in ()).throw(RuntimeError(marker)))
    assert rr.get_reranker_model() is None
    assert marker not in caplog.text


def test_compatibility(controls, replay):
    """TEST-039 / SC-039 两种模式的正常、澄清和事件顺序。"""
    from knowledge.api.app import app
    with browser(app) as c:
        for query in ("D", "?"):
            sync = submit(c, stream=False, query=query).json()
            assert {"message", "session_id", "status", "answer", "error"} <= sync.keys()
            assert sync["status"] == "completed" and not sync["error"]
            response = submit(c, query=query).json()
            assert {"message", "session_id", "task_id"} <= response.keys()
            rows = events(c.get("/stream/" + response["task_id"]))
            kinds = [k for k, v in rows]
            assert kinds[0] == "ready" and kinds[-1] == "final" and kinds.count("final") == 1
            assert "node_log" in kinds and "progress" in kinds
            assert ("delta" in kinds) == (query == "D")
            assert rows[-1][1]["answer"] == sync["answer"]
            assert rows[-1][1]["outcome"] == ("answer" if query == "D" else "clarification")
    assert replay.writes.count("assistant") == 4


def test_no_sdk_retry(isolated, monkeypatch):
    """TEST-036 / SC-036 使用真实 ChatOpenAI 与内存 Transport，429 只发一次。"""
    import httpx
    from knowledge.tools import llm_utils
    from knowledge.processor.query_process.nodes.answer_output import AnswerOutputNode
    sent = []

    def respond(request):
        sent.append(request.method)
        return httpx.Response(429, json={"error": {"message": "throttled"}},
                              headers={"retry-after-ms": "1"})

    with httpx.Client(transport=httpx.MockTransport(respond)) as http:
        shared = llm_utils.ChatOpenAI(model="fixture", api_key="fixture-only",
                                      base_url="https://example.invalid", http_client=http)
        initial = shared.root_client.max_retries
        monkeypatch.setattr(llm_utils, "get_llm_client", lambda: shared)
        result = AnswerOutputNode().process({"original_query": "D", "evaluation": True,
                                            "reranked_docs": [{"text": "A"}]})
        assert result["outcome"] == "failed"
        assert sent == ["POST"] and shared.root_client.max_retries == initial


def test_history_error(controls, replay, monkeypatch, caplog):
    """TEST-038 / SC-038 用户读取历史时存储错误必须转成可处理的安全响应。"""
    from knowledge.api.app import app
    def fail(*a, **kw):
        raise RuntimeError("SYNTH_HISTORY_BACKEND")

    with browser(app) as c:
        sid = submit(c, stream=False).json()["session_id"]
        monkeypatch.setattr(router, "get_recent_messages", fail)
        resp = c.get("/history/" + sid)
        assert resp.status_code == 503 and resp.json() == {"detail": "history_unavailable"}
        assert "SYNTH_HISTORY_BACKEND" not in caplog.text
