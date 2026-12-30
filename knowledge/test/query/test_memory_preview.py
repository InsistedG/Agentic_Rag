"""SC-110，隔离聊天模板的可用入口和客户端数据边界。"""
from html.parser import HTMLParser
from pathlib import Path
import re


class _Template(HTMLParser):
    def __init__(self):
        super().__init__()
        self.controls = {}
        self.prompts = []
        self.guidance = []
        self.resources = []
        self.ids = set()

    def handle_starttag(self, tag, attrs):
        d = dict(attrs)
        if "id" in d:
            assert d["id"] not in self.ids
            self.ids.add(d["id"])
            self.controls[d["id"]] = (tag, d)
        if "data-query" in d:
            assert tag == "button"
            self.prompts.append(d["data-query"])
            self.guidance.append(d)
        if any(key in d for key in ("href", "src", "action", "srcset")):
            self.resources.append(tag)


def _template():
    path = Path(__file__).with_name("memory_lab.html")
    text = path.read_text(encoding="utf-8")
    parser = _Template()
    parser.feed(text)
    return parser, text


def test_memory_preview_template_prompts():
    """TEST-110 / SC-110 用户能顺序试用双屏追问、更正、再查、遗忘和单品指代。"""
    page, text = _template()
    assert page.prompts[:7] == [
        "H1 通过扩展坞同时连接 S1 和 S2，1080p 75Hz 可行吗？",
        "D1", "更正为 D2", "再查一下", "忘记这套设备", "A1 有哪些接口？", "它有哪些接口？",
    ]
    for label in ("掌柜智库", "离线模拟", "当前设备", "仅限本会话", "实时进度", "新会话", "清空会话"):
        assert label in text
    assert page.controls["stream"][1]["type"] == "checkbox"
    assert page.controls["query"][1]["maxlength"] == "2000"
    assert page.controls["query"][1]["aria-label"]
    assert page.controls["focus"][1]["aria-live"] == "polite"
    assert page.controls["notice"][1]["role"] == "status"
    assert "@media" in text and "prefers-reduced-motion" in text


def test_memory_preview_template_access():
    """TEST-110 / SC-110 只允许同源相对路由和文本渲染，不使用外部资源和凭证。"""
    page, text = _template()
    assert not page.resources
    for part in ("innerHTML", "outerHTML", "insertAdjacentHTML", "localStorage", "document.cookie",
                 "indexedDB", "console.", "http://", "https://", "@import", "user_id", "api_key"):
        assert part not in text
    assert "textContent" in text and "replaceChildren" in text
    assert "same-origin" in text and "no-store" in text and "redirect: 'error'" in text
    # 同源写请求要求真实 Origin。no-referrer 可能让浏览器改发 null。
    assert '<meta name="referrer" content="same-origin">' in text
    assert all(path in text for path in ("/query", "/stream/", "/history/", "/focus"))
    assert "new EventSource(" in text and ".close()" in text
    assert re.search(r"addEventListener\(['\"]final['\"]", text)
    assert not re.search(r"addEventListener\(['\"]delta['\"]", text)


def test_memory_preview_template_session():
    """TEST-110 / SC-110 主动新建和断点恢复分开，清空保留原键及原代次的重试入口。"""
    page, text = _template()
    for name in ("newSession", "clearSession", "refreshFocus", "send"):
        assert page.controls[name][0] == "button"
    for term in ("sessionStorage", "shopkeeper.memory.v1", "session_id", "generation",
                 "pending", "crypto.randomUUID()", "If-Match", "Idempotency-Key",
                 "DELETE", "202", "409", "重试清理", "待补充", "刷新"):
        assert term in text
    assert text.count("sessionStorage.setItem(") == 1
    assert "sessionStorage.clear(" not in text

# 多轮 API 行为，使用真正的会话控制、路由和隔离工具。
import json

import pytest
from fastapi.testclient import TestClient

from knowledge.test.query.test_memory_dialog import PENDING
from knowledge.test.query.memory_preview import create_preview

ORIGIN = "http://127.0.0.1:18765"


def client(app):
    return TestClient(app, base_url=ORIGIN, headers={"Origin": ORIGIN})


def ask(c, text, sid=None, stream=False, *, generation=1):
    headers = {"If-Match": str(generation)} if sid is not None else {}
    raw = c.post("/query", headers=headers, json={"query": text, "session_id": sid, "is_stream": stream,
                                "scope": "user", "consent": True, "user_id": "another"})
    assert raw.status_code == 200
    response = raw.json()
    if stream:
        stream_data = c.get("/stream/" + response["task_id"]).text
        assert stream_data.count("event: final") == 1 and "event: delta" not in stream_data
        before, final = stream_data.split("event: final\ndata: ")
        assert "event: ready" in before and "event: progress" in before
        assert all(x not in before for x in ("原片", "D1", "D2", "SYNTHETIC", "可行"))
        response.update(json.loads(final))
    assert "SYNTHETIC" not in str(response)
    assert response["status"] in ("failed", "completed") and not response["running_list"]
    return response


@pytest.mark.parametrize("stream", [True, False])
def test_memory_preview_api_chain(isolated, monkeypatch, stream):
    """TEST-110 / SC-110 浏览器刷新所需的最小目标，不保留原始历史。"""
    app = create_preview(monkeypatch, ORIGIN)
    with client(app) as c:
        first = ask(c, PENDING, stream=stream)
        sid = first["session_id"]
        focus = f"/history/{sid}/focus"
        assert first["outcome"] == "clarify" and "扩展坞" in first["answer"]
        assert c.get(focus).status_code == 200
        assert c.get(focus).json()["target"]["kind"] == "pending"
        assert "不可行" in ask(c, "D1", sid, not stream)["answer"]
        assert c.get(focus).json()["target"]["item"] == "D1"
        assert "条件下可行" in ask(c, "更正为 D2", sid, stream)["answer"]
        assert c.get(focus).json()["target"]["item"] == "D2"
        assert "D2" in ask(c, "再查一下", sid, not stream)["answer"]
        assert "已忘记" in ask(c, "忘记这套设备", sid, stream)["answer"]
        assert c.get(focus).json() == {"generation": 1, "target": None}
        assert "no-store" in c.get(focus).headers["cache-control"]
        assert ask(c, "再查一下", sid)["outcome"] == "clarify"
        assert c.get(f"/history/{sid}").json()["items"] == []
        assert not app.state.lab.calls["forbidden_storage"]


def test_memory_preview_api_clear(isolated, monkeypatch):
    """TEST-110 / SC-110 跨主体、跨站、旧同键重放都不能影响新记录。"""
    app = create_preview(monkeypatch, ORIGIN)
    with client(app) as c, client(app) as other:
        sid = ask(c, "A1 接口")["session_id"]
        alt = ask(c, "它有哪些接口")
        assert alt["session_id"] != sid and alt["outcome"] == "clarify"
        assert ask(other, "它有哪些接口")["outcome"] == "clarify"
        path = f"/history/{sid}"
        headers = {"Idempotency-Key": "reset", "If-Match": "1"}
        assert other.get(path + "/focus").status_code == 404
        assert other.delete(path, headers=headers).status_code == 404
        assert other.post("/query", json={"query": "它的接口", "session_id": sid}).status_code == 404
        assert c.get(path + "/focus", headers={"Origin": "https://example.invalid"}).status_code == 403
        assert "A1" in ask(c, "它的接口", sid)["answer"]
        assert c.delete(path, headers=headers).json()["generation"] == 2
        assert c.get(path + "/focus").json() == {"generation": 2, "target": None}
        assert ask(c, "它的接口", sid, generation=2)["outcome"] == "clarify"
        ask(c, "B2 的接口", sid, generation=2)
        assert c.delete(path, headers=headers).json()["generation"] == 2
        assert c.get(path + "/focus").json()["target"]["item"] == "B2"


def test_memory_preview_api_clear_retry(isolated, monkeypatch):
    """TEST-110 / SC-110 清理部分失败先不可见，补偿只清旧代次。"""
    app = create_preview(monkeypatch, ORIGIN)
    with client(app) as c:
        sid = ask(c, "A1 接口")["session_id"]
        path = f"/history/{sid}"
        headers = {"Idempotency-Key": "x", "If-Match": "1"}
        assert c.get(path + "/focus").status_code == 200
        store = app.state.memory.provider
        def fail(scope):
            raise TimeoutError
        with monkeypatch.context() as patch:
            patch.setattr(store, "purge", fail)
            assert c.delete(path, headers=headers).status_code == 202
        assert c.get(path + "/focus").json()["target"] is None
        ask(c, "B2 接口", sid, generation=2)
        assert c.delete(path, headers=headers).status_code == 200
        assert c.get(path + "/focus").json()["target"]["item"] == "B2"
        assert store._db.execute("SELECT COUNT(*) FROM memory_values").fetchone()[0] == 1


def test_memory_preview_api_resume_after_error(isolated, monkeypatch):
    """TEST-110 / SC-110 真实工具故障不保存，恢复后可重问。"""
    app = create_preview(monkeypatch, ORIGIN)
    with client(app) as c:
        out = ask(c, "T1 有哪些接口", stream=True)
        assert out["status"] == "failed" and not out["answer"]
        sid = out["session_id"]
        assert ask(c, "它的接口", sid)["outcome"] == "clarify"
        assert "USB" in ask(c, "A1 的接口", sid)["answer"]
        assert "USB" in ask(c, "它的接口", sid, True)["answer"]

def test_memory_preview_result_anchor():
    """TEST-110 / SC-110 窄屏长答案完成时优先让本轮结论可读。"""
    _, html = _template()
    after = html.split("render(turn.body, result.answer);")[1].split("for (const item of samples)")[0]
    assert "bottom();" not in after
    assert "turn.body.scrollIntoView" in after and "block: 'start'" in after


def test_memory_preview_generation_refresh(isolated, monkeypatch):
    """TEST-133 / SC-133 刷新后接受服务端三位刷新率，补充型号不套用默认模式。"""
    with client(create_preview(monkeypatch, ORIGIN)) as c:
        prepared = ask(c, PENDING.replace("75Hz", "120Hz"))
        sid = prepared["session_id"]
        focus = c.get(f"/history/{sid}/focus").json()
        assert focus["target"]["kind"] == "pending"
        assert focus["target"]["mode"] == "1080p 120Hz"
        # 仅抽取前端模式的 ASCII 正则，检查两端共同接受的数位边界。
        page = c.get("/front/chat.html").text
        pattern = re.search(r"!/([^/]+)/\.test\(mode\)", page)[1]
        assert re.fullmatch(pattern, focus["target"]["mode"], re.ASCII)
        for mode in ("100p 10Hz", "9999p 999Hz", "1080p 75Hz"):
            assert re.fullmatch(pattern, mode, re.ASCII)
        for mode in ("1080p 9Hz", "1080p 099Hz", "1080p 1000Hz", "1080p 120Hz!"):
            assert not re.fullmatch(pattern, mode, re.ASCII)
        reply = ask(c, "D2", sid)
        assert reply["outcome"] == "unknown" and "120Hz" in reply["answer"]


@pytest.mark.parametrize("action", ["忘记设备", "B2 的接口", "clear", "expired",
                                    "read_error", "other", "repeat"])
def test_memory_preview_delayed_stream(isolated, monkeypatch, action):
    """TEST-110 / SC-110 已入队旧结果也必须服从最新授权和撤回状态。"""
    app = create_preview(monkeypatch, ORIGIN)
    with client(app) as c:
        manager = app.state.memory
        monkeypatch.setattr(manager, "clock", lambda: 1000)
        sid = ask(c, "A1 的接口")["session_id"]
        raw = c.post("/query", headers={"If-Match": "1"},
                     json={"query": "它有哪些接口", "is_stream": True, "session_id": sid})
        assert raw.status_code == 200
        stream = "/stream/" + raw.json()["task_id"]
        if action == "clear":
            response = c.delete("/history/" + sid, headers={"Idempotency-Key": "reset", "If-Match": "1"})
            assert response.status_code == 200
        elif action == "expired":
            monkeypatch.setattr(manager, "clock", lambda: 1000 + manager.ttl)
        elif action == "read_error":
            def unavailable(*args, **kwargs):
                raise TimeoutError("private_test_marker")
            monkeypatch.setattr(manager, "read", unavailable)
        elif action == "other":
            assert ask(c, "B2 的接口")["session_id"] != sid
        elif action == "repeat":
            assert "A1" in ask(c, "再查一下", sid)["answer"]
        else:
            assert ask(c, action, sid)["status"] == "completed"
        result = c.get(stream)
        if action == "clear":
            assert result.status_code == 404
            return
        assert result.status_code == 200 and result.text.count("event: final") == 1
        final = json.loads(result.text.split("event: final\ndata: ")[1])
        if action in ("other", "repeat"):
            assert final["status"] == "completed" and "A1" in final["answer"]
        else:
            assert final["status"] == "failed" and not final["answer"]
            assert all(x not in result.text for x in ("A1", "原片", "private_test_marker"))
        assert c.get(stream).status_code == 404


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("question", ["A1 的接口", "它有哪些接口", "忘记设备"])
def test_memory_preview_generation_stale(isolated, monkeypatch, stream, question):
    """TEST-133 / SC-133 旧标签不能覆盖、借指代读取或撤销清空后设置的新设备。"""
    from unittest.mock import Mock
    from knowledge.api import query_router

    app = create_preview(monkeypatch, ORIGIN)
    with client(app) as c:
        sid = ask(c, "A1 的接口")["session_id"]
        path = "/history/" + sid
        reset = c.delete(path, headers={"Idempotency-Key": "reset", "If-Match": "1"})
        assert reset.json()["generation"] == 2
        assert "B2" in ask(c, "B2 的接口", sid, stream, generation=2)["answer"]
        before = c.get(path + "/focus").json()
        assert before["target"]["item"] == "B2"
        register = Mock(wraps=query_router.register_query)
        monkeypatch.setattr(query_router, "register_query", register)
        result = c.post("/query", headers={"If-Match": "1"},
                        json={"session_id": sid, "is_stream": stream, "query": question, "generation": 2})
        assert result.status_code == 409 and result.json() == {"detail": "generation_conflict"}
        register.assert_not_called()
        assert c.get(path + "/focus").json() == before


def test_memory_preview_generation_headers(isolated, monkeypatch):
    """TEST-133 / SC-133 既有会话拒绝缺失、含混和非当前代次，接受原格式及带引号的当前值。"""
    from unittest.mock import Mock
    from knowledge.api import query_router

    with client(create_preview(monkeypatch, ORIGIN)) as c:
        sid = ask(c, "A1 的接口")["session_id"]
        body = {"session_id": sid, "query": "它的接口", "generation": 1}
        register = Mock(wraps=query_router.register_query)
        monkeypatch.setattr(query_router, "register_query", register)
        for values in ([], ["*"], [""], ["01"], ["0"], ["2"], ["1, 2"], ['W/"1"'], ["1", "2"], ["1", "1"]):
            result = c.post("/query", headers=[("If-Match", value) for value in values], json=body)
            assert result.status_code == 409 and result.json() == {"detail": "generation_conflict"}
        register.assert_not_called()
        assert "A1" in c.post("/query", headers={"If-Match": '"1"'}, json=body).json()["answer"]
        register.assert_called_once()


def test_memory_preview_generation_race(isolated, monkeypatch):
    """TEST-133 / SC-133 初次鉴权后、进入会话锁前被清空，旧请求不能改绑到新代次。"""
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    from unittest.mock import Mock
    from knowledge.api import query_access, query_router

    with client(create_preview(monkeypatch, ORIGIN)) as c, ThreadPoolExecutor(1) as pool:
        sid = ask(c, "A1 的接口")["session_id"]
        found, release = Event(), Event()
        original = query_access.session_for

        def pause(actor, session_id):
            session = original(actor, session_id)
            if session_id == sid and not found.is_set():
                found.set()
                assert release.wait(10)
            return session

        monkeypatch.setattr(query_access, "session_for", pause)
        register = Mock(wraps=query_router.register_query)
        monkeypatch.setattr(query_router, "register_query", register)
        future = pool.submit(c.post, "/query", headers={"If-Match": "1"},
                             json={"session_id": sid, "query": "它的接口"})
        try:
            assert found.wait(5)
            reset = c.delete("/history/" + sid, headers={"Idempotency-Key": "reset", "If-Match": "1"})
            assert reset.json()["generation"] == 2
        finally:
            release.set()
        assert future.result(timeout=10).status_code == 404
        register.assert_not_called()
        assert c.get("/history/" + sid + "/focus").json() == {"generation": 2, "target": None}


def test_memory_preview_generation_compatibility(isolated, monkeypatch):
    """TEST-133 / SC-133 同一进程里严格宿主和默认应用的版本策略互不影响。"""
    from knowledge.api import query_router

    with client(create_preview(monkeypatch, ORIGIN)), client(query_router.create_query_app()) as c:
        sid = ask(c, "A1 的接口")["session_id"]
        body = {"query": "它的接口", "session_id": sid}
        reply = c.post("/query", json=body)
        assert reply.status_code == 200 and "A1" in reply.json()["answer"]
        assert reply.json()["generation"] == 1


def test_memory_preview_generation_submit():
    """TEST-133 / SC-133 首次创建不发假版本，已有页面在提交前绑定当前代次，冲突不重发。"""
    _, page = _template()
    send = page.split("async function send(text) {")[1].split("for (const item of samples)")[0]
    before, after = send.split("await request('/query',")
    assert "if (session) {" in before
    block = before.split("if (session) {", 1)[1].split("}", 1)[0]
    assert "payload.session_id = session.session_id" in block
    assert "headers['If-Match'] = String(session.generation)" in block
    assert "headers" in after.split("JSON.stringify(payload)")[0]
    assert "await refresh()" in after and "send(" not in after


def test_memory_preview_generation_guidance():
    """TEST-133 / SC-133 只开放当前目标适用的引导，手工输入和起始样例不依赖目标。"""
    page, html = _template()
    initial = {PENDING, "A1 有哪些接口？"}
    forget = "忘记这套设备"
    assert {d["data-query"] for d in page.guidance if "disabled" not in d} == initial
    for kind, extra in [
        ("", set()),
        ("pending", {"D1", forget}),
        ("setup", {"更正为 D2", "再查一下", forget}),
        ("single", {"它有哪些接口？", "再查一下", forget}),
    ]:
        allowed = {d["data-query"] for d in page.guidance
                   if "data-targets" not in d or kind in d["data-targets"].split()}
        assert allowed == initial | extra
    controls = html.split("function controls(lock)")[1].split("function active(")[0]
    assert "item.dataset.targets" in controls and "includes(targetKind)" in controls
    assert "item.disabled = blocked ||" in controls and "query.readOnly = blocked" in controls
    assert "data.target?.kind" in html.split("showFocus(...focusLabel(data.target))")[1]
    assert "targetKind = ''" in html.split("function resetView()")[1].split("function invalidate()")[0]


VERSION = "X-Device-Version"


@pytest.mark.parametrize("stream", [True, False])
@pytest.mark.parametrize("action", ["再查一下", "忘记设备", "更正为 D1", "B2 的接口"])
def test_focus_revision_stale(isolated, monkeypatch, action, stream):
    """TEST-143 / SC-143 页面展示过的目标已被另一标签更正，旧页面不能借新配置作答或撤回。"""
    from unittest.mock import Mock
    from knowledge.api import query_router
    from knowledge.test.query.decision_samples import chain

    app = create_preview(monkeypatch, ORIGIN)
    with client(app) as c:
        sid = ask(c, chain("D1").question)["session_id"]
        path = "/history/" + sid + "/focus"
        previous = c.get(path)
        assert previous.json()["target"]["item"] == "D1"
        headers = {"If-Match": "1", VERSION: previous.headers.get(VERSION, "2")}
        body = {"session_id": sid, "query": "更正为 D2", "is_stream": False}
        assert c.post("/query", headers=headers, json=body).json()["outcome"] == "yes"
        before = c.get(path)
        assert before.json()["target"]["item"] == "D2" and before.json()["generation"] == 1
        register = Mock(wraps=query_router.register_query)
        monkeypatch.setattr(query_router, "register_query", register)
        result = c.post("/query", headers=headers, json=dict(body, query=action, is_stream=stream))
        assert result.status_code == 409 and result.json() == {"detail": "device_conflict"}
        register.assert_not_called()
        assert c.get(path).json() == before.json()
        assert previous.headers[VERSION] != before.headers[VERSION] == c.get(path).headers[VERSION]
        headers[VERSION] = before.headers[VERSION]
        assert c.post("/query", headers=headers, json=dict(body, query="再查一下")).json()["outcome"] == "yes"


def test_focus_revision_expiry(isolated, monkeypatch):
    """TEST-143 / SC-143 读取时已过期，即便代次相同也不使用旧的待补设备。"""
    app = create_preview(monkeypatch, ORIGIN)
    with client(app) as c:
        manager = app.state.memory
        monkeypatch.setattr(manager, "clock", lambda: 9000)
        sid = ask(c, PENDING)["session_id"]
        path = f"/history/{sid}/focus"
        current = c.get(path)
        monkeypatch.setattr(manager, "clock", lambda: 9000 + manager.pending_ttl)
        raw = c.post("/query", headers={"If-Match": "1", VERSION: current.headers.get(VERSION, "2")},
                     json={"session_id": sid, "query": "D2"})
        assert raw.status_code == 409
        fresh = c.get(path)
        assert fresh.json()["target"] is None and fresh.headers[VERSION] != current.headers[VERSION]


def test_focus_revision_invalid(isolated, monkeypatch):
    """TEST-143 / SC-143 重复版本、损坏值和校验异常均不可派发，不回传底层错误。"""
    app = create_preview(monkeypatch, ORIGIN)
    with client(app) as c:
        sid = ask(c, "A1 接口")["session_id"]
        path = f"/history/{sid}/focus"
        v = c.get(path).headers.get(VERSION, "2")
        body = {"session_id": sid, "query": "忘记设备"}
        for values in (["*"], [""], ["0" + v], ["-1"], [v, v], [v + ", " + v], [v + "0"]):
            raw = c.post("/query", headers=[("If-Match", "1"), *((VERSION, x) for x in values)], json=body)
            assert raw.status_code == 409 and raw.json() == {"detail": "device_conflict"}
        assert c.get(path).headers[VERSION] == v
        def fail(*args):
            raise TimeoutError("PRIVATE")
        with monkeypatch.context() as patch:
            patch.setattr(app.state.memory, "read", fail)
            for response in (c.get(path), c.post("/query", headers={"If-Match": "1", VERSION: v}, json=body)):
                assert response.status_code == 503 and "PRIVATE" not in response.text
        assert c.get(path).json()["target"]["item"] == "A1"


@pytest.mark.parametrize("fail_once", [True, False])
def test_focus_revision_clear_retry(isolated, monkeypatch, fail_once):
    """TEST-143 / SC-143 过时页面不能清空更新后的目标，旧代次收据须可安全重放。"""
    app = create_preview(monkeypatch, ORIGIN)
    with client(app) as c:
        sid = ask(c, "A1 接口")["session_id"]
        path = "/history/" + sid
        v = c.get(path + "/focus").headers[VERSION]
        headers = {"Idempotency-Key": "attempt", "If-Match": "1", VERSION: v}
        ask(c, "B1 接口", sid)
        now = c.get(path + "/focus")
        for extra in ([], [("If-Match", "2")], [(VERSION, now.headers[VERSION])]):
            stale = c.delete(path, headers=[*headers.items(), *extra])
            assert stale.status_code == 409
            assert c.get(path + "/focus").json() == now.json()
        headers[VERSION] = now.headers[VERSION]
        with monkeypatch.context() as patch:
            if fail_once:
                def timeout(scope):
                    raise TimeoutError
                patch.setattr(app.state.memory.provider, "purge", timeout)
            initial = c.delete(path, headers=headers)
            assert initial.status_code == (202 if fail_once else 200)
        fresh = c.get(path + "/focus")
        assert fresh.headers[VERSION] == "0" and fresh.json()["generation"] == 2
        ask(c, "B2 接口", sid, generation=2)
        again = c.delete(path, headers=headers)
        assert again.status_code == 200 and again.json()["status"] == "completed"
        assert c.get(path + "/focus").json()["target"]["item"] == "B2"


def test_focus_revision_concurrent(isolated, monkeypatch):
    """TEST-143 / SC-143 获取身份之后、进入登记锁前另一标签更新，不能按旧版本登记。"""
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    from knowledge.api import query_access

    with client(create_preview(monkeypatch, ORIGIN)) as c, ThreadPoolExecutor(1) as pool:
        sid = ask(c, "A1 接口")["session_id"]
        path = f"/history/{sid}/focus"
        v = c.get(path).headers[VERSION]
        found, release = Event(), Event()
        original = query_access.session_for

        def pause(actor, session_id):
            session = original(actor, session_id)
            if session_id == sid and not found.is_set():
                found.set()
                assert release.wait(10)
            return session

        monkeypatch.setattr(query_access, "session_for", pause)
        future = pool.submit(c.post, "/query", headers={"If-Match": "1", VERSION: v},
                             json={"session_id": sid, "query": "忘记设备"})
        try:
            assert found.wait(5)
            assert ask(c, "B1 接口", sid)["outcome"] == "facts"
        finally:
            release.set()
        assert future.result(timeout=10).status_code == 409
        assert c.get(path).json()["target"]["item"] == "B1"


@pytest.mark.parametrize("version", ["0", "9007199254740993", None, "", "01", "-1", "1, 1"])
def test_focus_revision_page(version):
    """TEST-143 / SC-143 运行真实页面脚本。版本无损传递，冲突只重读，重载保留原清理键与版本。"""
    import os
    import subprocess

    page, html = _template()
    script, = re.findall(r"<script>(.*?)</script>", html, re.S)
    harness = r"""
    const vm = require('node:vm');
    const data = JSON.parse(require('node:fs').readFileSync(0, 'utf8'));
    const writes = [];
    let storage = JSON.stringify({session_id:'a'.repeat(48), generation:1});
    let revision = data.version;
    function element() {
      return {disabled:false, checked:false, dataset:{}, isConnected:true, addEventListener(){},
        append(){}, replaceChildren(){}, focus(){}, removeAttribute(){}, scrollIntoView(){},
        cloneNode:element};
    }
    async function load() {
      const dom = Object.fromEntries(data.ids.map(id => [id, element()]));
      const context = vm.createContext({
        document:{getElementById:id=>dom[id], createElement:element, createTextNode:element,
          querySelectorAll:()=>[]}, window:{addEventListener(){}},
        sessionStorage:{getItem:()=>storage, setItem:(key,v)=>{storage=v}, removeItem(){storage=null}},
        crypto:{randomUUID:()=> 'a'.repeat(8)+'-aaaa-aaaa-aaaa-'+'a'.repeat(12)}, confirm:()=>true,
        AbortSignal:{timeout:()=>null},
        fetch:async(path,options)=>{
          if (path.endsWith('/focus')) return {ok:true,status:200,
            headers:{get:k=>k.toLowerCase()==='x-device-version'?revision:null},
            json:async()=>({generation:1,target:null})};
          writes.push([options.method,options.headers]);
          if (options.method === 'POST') {revision='7'; return {ok:false,status:409};}
          if (writes.length===2) throw Error();
          return {ok:true,status:200,json:async()=>({generation:2,status:'completed'})};
        }
      });
      vm.runInContext(data.script,context,{timeout:1000});
      await new Promise(r=>setImmediate(r));
      return {dom, context};
    }
    (async()=>{
      let {dom, context}=await load();
      const blocked=dom.send.disabled && dom.clearSession.disabled;
      if (!blocked) {
        await vm.runInContext("send('再查一下')",context,{timeout:1000});
        await dom.clearSession.onclick();
        const restored=await load();
        await restored.dom.clearSession.onclick();
      }
      console.log(JSON.stringify({blocked,writes}));
    })();
    """
    env = {k: os.environ[k] for k in ("PATH", "SYSTEMROOT", "WINDIR") if k in os.environ}
    result = subprocess.run(["node", "-e", harness], check=True, capture_output=True, encoding="utf-8",
                            env=env, timeout=10, input=json.dumps(dict(ids=list(page.ids), script=script,
                                                                      version=version)))
    trace = json.loads(result.stdout)
    if version not in ("0", "9007199254740993"):
        assert trace == {"blocked": True, "writes": []}
        return
    assert not trace["blocked"]
    assert [op for op, _ in trace["writes"]] == ["POST", "DELETE", "DELETE"]
    query, clear, retry = (headers for _, headers in trace["writes"])
    assert query.get(VERSION) == version and query["If-Match"] == "1"
    assert clear.get(VERSION) == "7" and clear["If-Match"] == "1"
    assert clear["Idempotency-Key"] and retry == clear


def _dock_headers(focus):
    return {"If-Match": str(focus.json()["generation"]), VERSION: focus.headers[VERSION]}


def _dock_clients(app):
    # 客户端会额外计数会话控制表的权限核验。它不属于商品检索。
    calls = app.state.lab.calls.copy()
    assert calls.pop("auth_reads") > 0
    return calls


def _dock_query(c, sid, focus, text, stream, *, delayed=False):
    raw = c.post("/query", headers=_dock_headers(focus),
                 json={"session_id": sid, "query": text, "is_stream": stream})
    assert raw.status_code == 200
    result = raw.json()
    assert result["session_id"] == sid and result["generation"] == focus.json()["generation"]
    if stream:
        path = "/stream/" + result["task_id"]
        if delayed:
            return path
        frames = c.get(path).text
        assert frames.count("event: final") == 1 and "event: delta" not in frames
        before, final = frames.split("event: final\ndata: ")
        assert "event: progress" in before and "原片" not in before
        result = json.loads(final)
    assert result["status"] == "completed"
    return result


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("rate,model,code", [(75, "D2", "yes"), (75, "D1", "no"), (120, "D2", "unknown")])
def test_preview_dock_confirm(isolated, monkeypatch, stream, rate, model, code):
    """TEST-158 / SC-158 待补时连续试探和刷新保留原配置，用户明确补充后才重新检索。"""
    app = create_preview(monkeypatch, ORIGIN)
    with client(app) as c:
        sid = ask(c, PENDING.replace("75Hz", f"{rate}Hz"), stream=stream)["session_id"]
        path = f"/history/{sid}/focus"
        before = c.get(path)
        assert before.json()["target"] == {"kind": "pending", "item": "", "host": "H1",
                                           "left": "S1", "right": "S2", "mode": f"1080p {rate}Hz"}
        for query in ("D2？", "扩展坞是 d1?"):
            out = _dock_query(c, sid, before, query, stream)
            assert out["outcome"] == "clarify" and "原片" not in out["answer"]
            assert not _dock_clients(app)
            assert c.get("/front/chat.html").status_code == 200
            refreshed = c.get(path)
            assert refreshed.json() == before.json() and _dock_headers(refreshed) == _dock_headers(before)
        decision = _dock_query(c, sid, refreshed, model, not stream)
        assert decision["outcome"] == code and f"{rate}Hz" in decision["answer"]
        assert app.state.lab.calls["embedding"] == 4
        updated = c.get(path)
        assert updated.headers[VERSION] != before.headers[VERSION]
        if rate == 75:
            assert updated.json()["target"]["item"] == model
            assert decision["answer"].count("原片") == 4
        else:
            assert updated.json()["target"] is None and "75Hz" not in decision["answer"]


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("old,new,code", [("D1", "D2", "yes"), ("D2", "D1", "no")])
def test_preview_dock_correction(isolated, monkeypatch, stream, old, new, code):
    """TEST-158 / SC-158 质疑已确认型号后停用原配置，只有明确提交完整新问题才重新核验。"""
    from knowledge.test.query.decision_samples import chain

    app = create_preview(monkeypatch, ORIGIN)
    with client(app) as c:
        sid = ask(c, chain(old).question, stream=stream)["session_id"]
        path = f"/history/{sid}/focus"
        before = c.get(path)
        assert before.json()["target"]["item"] == old
        calls = _dock_clients(app)
        out = _dock_query(c, sid, before, f"更正为 {new}？", stream)
        assert out["outcome"] == "clarify" and "原片" not in out["answer"]
        assert chain(new).question in out["answer"]
        current = c.get(path)
        assert current.json()["target"] is None and current.headers[VERSION] != before.headers[VERSION]
        assert _dock_query(c, sid, current, "再查一下", not stream)["outcome"] == "clarify"
        assert _dock_clients(app) == calls
        explicit = _dock_query(c, sid, c.get(path), chain(new).question, stream)
        assert explicit["outcome"] == code and explicit["answer"].count("原片") == 4
        assert c.get(path).json()["target"]["item"] == new
        assert app.state.lab.calls["embedding"] == calls["embedding"] + 4


@pytest.mark.parametrize("stream", [False, True])
def test_preview_dock_isolation(isolated, monkeypatch, stream):
    """TEST-158 / SC-158 会话号及正确版本不能越权，另一会话不能补充，主动撤回后拒绝重放。"""
    app = create_preview(monkeypatch, ORIGIN)
    with client(app) as c, client(app) as other:
        sid = ask(c, PENDING, stream=stream)["session_id"]
        path = f"/history/{sid}/focus"
        before = c.get(path)
        assert _dock_query(c, sid, before, "D2？", stream)["outcome"] == "clarify"
        fresh = c.get(path)
        assert ask(other, "D2", stream=stream)["outcome"] == "clarify"
        assert other.get(path).status_code == 404
        body = {"session_id": sid, "query": "D2", "is_stream": stream}
        assert other.post("/query", headers=_dock_headers(fresh), json=body).status_code == 404
        separate = ask(c, "D2", stream=stream)
        assert separate["session_id"] != sid and separate["outcome"] == "clarify"
        assert c.get(path).json() == before.json()
        assert _dock_query(c, sid, fresh, "忘记设备", stream)["outcome"] == "forgotten"
        stale = c.post("/query", headers=_dock_headers(before), json=body)
        assert stale.status_code == 409 and stale.json() == {"detail": "device_conflict"}
        assert c.get(path).json()["target"] is None
        assert _dock_query(c, sid, c.get(path), "D2", stream)["outcome"] == "clarify"
        assert not _dock_clients(app)


@pytest.mark.parametrize("action", ["expire", "forget", "clear", "replace"])
def test_preview_dock_delayed(isolated, monkeypatch, action):
    """TEST-158 / SC-158 已入队的型号澄清，订阅前若到期、撤销、清空或更换应不可见。"""
    app = create_preview(monkeypatch, ORIGIN)
    manager = app.state.memory
    now = 1000
    monkeypatch.setattr(manager, "clock", lambda: now)
    with client(app) as c:
        sid = ask(c, PENDING)["session_id"]
        path = f"/history/{sid}"
        before = c.get(path + "/focus")
        now += manager.pending_ttl - 1
        sse = _dock_query(c, sid, before, "型号是 D2？", True, delayed=True)
        current = c.get(path + "/focus")
        if action == "clear":
            headers = {**_dock_headers(current), "Idempotency-Key": "reset"}
            assert c.delete(path, headers=headers).status_code == 200
            assert c.get(sse).status_code == 404
            return
        if action == "expire":
            now += 1
        elif action == "forget":
            assert _dock_query(c, sid, current, "忘记这套设备", False)["outcome"] == "forgotten"
        else:
            assert _dock_query(c, sid, current, "A1 的接口", False)["outcome"] == "facts"
        response = c.get(sse)
        assert response.status_code == 200 and response.text.count("event: final") == 1
        result = json.loads(response.text.split("event: final\ndata: ")[1])
        assert result["status"] == "failed" and not result["answer"]
        assert all(term not in response.text for term in ("D2", "1080p", "原片"))
        assert c.get(sse).status_code == 404
        if action == "expire":
            expired = c.get(path + "/focus")
            assert expired.json()["target"] is None and expired.headers[VERSION] != before.headers[VERSION]
            assert not _dock_clients(app)


def test_preview_dock_buttons(isolated, monkeypatch):
    """TEST-158 / SC-158 用真实 focus 响应重放页面恢复脚本，核验试探后的补型号与撤回按钮。"""
    import os
    import subprocess

    with client(create_preview(monkeypatch, ORIGIN)) as c:
        sid = ask(c, PENDING)["session_id"]
        path = f"/history/{sid}/focus"
        before = c.get(path)
        assert _dock_query(c, sid, before, "D2？", True)["outcome"] == "clarify"
        after = c.get(path)
        html = c.get("/front/chat.html").text

    page = _Template()
    page.feed(html)
    script, = re.findall(r"<script>(.*?)</script>", html, re.S)
    payload = dict(script=script, ids=list(page.ids), focus=after.json(), version=after.headers[VERSION],
                   samples=[dict(query=d["data-query"], targets=d.get("data-targets")) for d in page.guidance])
    harness = r"""
    const vm = require('node:vm');
    const data = JSON.parse(require('node:fs').readFileSync(0, 'utf8'));
    const element = () => ({addEventListener(){}, replaceChildren(){}, setAttribute(){}});
    const dom = Object.fromEntries(data.ids.map(id => [id, element()]));
    const samples = data.samples.map(dataset => ({...element(), dataset}));
    const calls = [];
    const ctx = vm.createContext({
      window:{addEventListener(){}}, AbortSignal:{timeout:()=>null},
      document:{getElementById:id=>dom[id], createElement:element, querySelectorAll:()=>samples},
      sessionStorage:{getItem:()=>JSON.stringify({session_id:'a'.repeat(48), generation:1}), setItem(){}},
      fetch:async(path,options)=>{
        calls.push([path.endsWith('/focus'), options.method || 'GET']);
        return {ok:true,status:200,headers:{get:k=>k==='X-Device-Version'?data.version:null},
                json:async()=>data.focus};
      }
    });
    vm.runInContext(data.script,ctx,{timeout:1000});
    setImmediate(()=>console.log(JSON.stringify({calls, ready:!dom.send.disabled && !dom.query.readOnly,
      allowed:samples.filter(s=>!s.disabled && s.dataset.targets).map(s=>s.dataset.query)})));
    """
    env = {k: os.environ[k] for k in ("PATH", "SYSTEMROOT", "WINDIR") if k in os.environ}
    result = subprocess.run(["node", "-e", harness], input=json.dumps(payload), env=env,
                            capture_output=True, check=True, timeout=10, encoding="utf-8")
    assert json.loads(result.stdout) == {"calls": [[True, "GET"]], "ready": True,
                                         "allowed": ["D1", "忘记这套设备"]}


@pytest.mark.parametrize("expired", [False, True])
def test_preview_dock_setup_delayed(isolated, monkeypatch, expired):
    """TEST-158 / SC-158 已停用配置的澄清模板仍受原有效期约束，到期瞬间禁止迟到交付。"""
    from knowledge.test.query.decision_samples import chain

    app = create_preview(monkeypatch, ORIGIN)
    manager = app.state.memory
    now = 1000
    monkeypatch.setattr(manager, "clock", lambda: now)
    with client(app) as c:
        sid = ask(c, chain("D1").question)["session_id"]
        path = f"/history/{sid}/focus"
        before = c.get(path)
        assert before.json()["target"]["item"] == "D1"
        calls = _dock_clients(app)
        now += manager.ttl - 1
        sse = _dock_query(c, sid, before, "更正为 D2？", True, delayed=True)
        current = c.get(path)
        assert current.json()["target"] is None and current.headers[VERSION] != before.headers[VERSION]
        if expired:
            now += 1
        response = c.get(sse)
        assert response.status_code == 200 and response.text.count("event: final") == 1
        prefix, final = response.text.split("event: final\ndata: ")
        assert all(term not in prefix for term in ("D2", "1080p", "原片"))
        result = json.loads(final)
        if expired:
            assert result["status"] == "failed" and not result["answer"]
            assert "D2" not in response.text and "1080p" not in response.text
        else:
            assert result["status"] == "completed" and result["outcome"] == "clarify"
            assert chain("D2").question in result["answer"] and "原片" not in result["answer"]
        assert c.get(sse).status_code == 404 and _dock_clients(app) == calls
