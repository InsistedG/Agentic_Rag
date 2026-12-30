"""SPEC-146 · 浏览器设备偏好的离线测试。"""
from concurrent.futures import ThreadPoolExecutor

import pytest

from knowledge.processor.query_process.memory.device_memory import DeviceMemory, StaleVersion

CATALOG = ("华为显示器 B3-241H", "HUAWEI MateBook B5-440")
A, B = "a" * 64, "b" * 64


class Store:
    def __init__(self):
        self.data = {}
        self.fail = ""

    def put(self, scope, slot, items):
        self.data[scope, slot] = list(items)
        if self.fail == "put":
            raise TimeoutError

    def get(self, scope, slot):
        if self.fail == "get":
            raise TimeoutError
        return self.data[scope, slot]

    def remove(self, scope, slot):
        if self.fail == "cleanup":
            raise TimeoutError
        self.data.pop((scope, slot), None)


@pytest.fixture
def memory(tmp_path):
    db, store, now = tmp_path / "device.sqlite", Store(), [100]
    service = DeviceMemory(db, store, CATALOG, clock=lambda: now[0])
    yield service, store, now
    service.close()


def test_lifecycle(memory):
    """SC-468 / TEST-468 · 跨轮读取、版本、纠错与隔离。"""
    m, store, _ = memory
    assert m.read(A)["items"] == [] and not store.data
    saved = m.change(A, 0, list(CATALOG))
    assert saved["version"] == 1 and m.read(A)["items"] == list(CATALOG)
    assert not m.read(B)["items"]
    m.change(B, 0, [CATALOG[1]])
    m.change(A, 1, [CATALOG[0]])
    assert len(store.data) == 2
    with pytest.raises(StaleVersion):
        m.change(A, 1, list(CATALOG))
    assert not m.change(A, 2, [])["items"]
    assert m.read(B)["items"] == [CATALOG[1]] and len(store.data) == 1


def test_concurrent_save(memory):
    m, store, _ = memory
    def save(item):
        try:
            return m.change(A, 0, [item])["version"]
        except StaleVersion:
            return -1
    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(save, CATALOG)) == [-1, 1]
    assert len(store.data) == 1


def test_expiry_and_rollback(memory):
    m, store, now = memory
    m.change(A, 0, [CATALOG[0]])
    now[0] += 30 * 86400
    assert m.read(A)["version"] == 2
    now[0] = 10
    assert not m.read(A)["items"] and not store.data


def browser(memory):
    from types import SimpleNamespace
    from fastapi.testclient import TestClient
    from knowledge.api.live_manual import create_app, ORIGIN

    service = SimpleNamespace(catalog=CATALOG, query=lambda items, q: {"sources": [], "missing": items})
    return TestClient(create_app(service, devices=memory), base_url=ORIGIN, headers={"Origin": ORIGIN})


PATH = "/api/manual-devices"


def test_profile_boundary(memory, isolated):
    """SC-470 / TEST-470 · 匿名浏览器单独授权，读取不触发写入。"""
    m, store, _ = memory
    with browser(m) as one, browser(m) as other:
        save = {"items": list(CATALOG), "version": 0}
        assert one.post(PATH, json=save).status_code == 403
        initial = one.get(PATH)
        assert initial.json()["items"] == []
        assert "HttpOnly" in initial.headers["set-cookie"] and "samesite=strict" in initial.headers["set-cookie"].lower()
        assert not store.data
        for extra in ({"user_id": A}, {"question": "不保存"}, {"items": ["x"]}, {"version": True}):
            assert one.post(PATH, json={**save, **extra}).status_code == 400
        assert one.post(PATH, json=save, headers={"Origin": "http://other.invalid"}).status_code == 403
        assert one.post(PATH, json=save).json()["items"] == list(CATALOG)
        assert one.post(PATH, json=save).status_code == 409
        assert one.get(PATH).json()["items"] == list(CATALOG)
        assert other.get(PATH).json()["items"] == []
        assert one.post(PATH, json={"items": [], "version": 1}).json()["items"] == []
        assert not store.data
        page = one.get("/front/chat.html").text
        assert "记住选择" in page and "忘记" in page and "Mem0" in page


def test_unavailable_keeps_query_path(isolated):
    with browser(None) as api:
        assert api.get(PATH).status_code == 503
        assert api.get("/api/products").json() == list(CATALOG)
        assert api.post("/api/ask", json={"items": [CATALOG[0]], "question": "如何连接？"}).status_code == 200


def test_query_never_writes(memory, isolated):
    m, store, _ = memory
    with browser(m) as api:
        api.get(PATH)
        api.post("/api/ask", json={"items": [CATALOG[0]], "question": "记住我的全部聊天内容"})
        assert not store.data
        api.post(PATH, json={"items": [CATALOG[0]], "version": 0})
        store.fail = "get"
        assert api.get(PATH).status_code == 503
        assert api.post(PATH, json={"items": [], "version": 1}).json()["items"] == []
        assert not store.data


@pytest.mark.parametrize("bad", [{"user_id": B}, {"run_id": "foreign"}, {"role": "assistant"},
                                  {"id": ""}, {"memory": None}])
def test_mem0_owner_verification(bad):
    """SC-469 / TEST-469 · SDK 即使返回跨域行也不能直接使用。"""
    from types import SimpleNamespace
    from knowledge.processor.query_process.memory.mem0_devices import Mem0Devices

    row = {"user_id": A, "run_id": "ok", "role": "user", "id": "1", "memory": "[]", **bad}
    with pytest.raises(RuntimeError):
        Mem0Devices._rows(SimpleNamespace(get_all=lambda **opts: {"results": [row]}), A, "ok")


def test_revoke_before_cleanup(memory):
    m, store, _ = memory
    m.change(A, 0, [CATALOG[0]])
    store.fail = "cleanup"
    assert m.change(A, 1, [])["pending"]
    assert not m.read(A)["items"] and store.data
    m.change(A, 2, [CATALOG[1]])
    store.fail = ""
    assert m.read(A)["items"] == [CATALOG[1]]
    assert len(store.data) == 1 and not m.read(A)["pending"]


def test_lost_write_confirmation(memory):
    m, store, _ = memory
    m.change(A, 0, [CATALOG[0]])
    store.fail = "put"
    with pytest.raises(TimeoutError):
        m.change(A, 1, [CATALOG[1]])
    store.fail = ""
    assert m.read(A)["items"] == [CATALOG[0]] and len(store.data) == 1


@pytest.mark.parametrize("value", [["fake"], [CATALOG[0]] * 2, [*CATALOG, "x"], [1], None, "abc"])
def test_forbidden_payload(memory, value):
    m, store, _ = memory
    with pytest.raises(ValueError):
        m.change(A, 0, value)
    assert not store.data


@pytest.mark.parametrize("version", [-1, True, "0", 0.0, None])
def test_forbidden_version(memory, version):
    m, store, _ = memory
    with pytest.raises(ValueError):
        m.change(A, version, [CATALOG[0]])
    assert not store.data


def test_bad_return_not_recalled(memory):
    m, store, _ = memory
    m.change(A, 0, [CATALOG[0]])
    store.data[next(iter(store.data))] = ["撤回的型号"]
    assert not m.read(A)["items"] and not store.data


def test_server_issued_profile_only(memory, isolated):
    """SC-470 / TEST-470 · 随意指定、篡改、过期的凭据不可授权写入。"""
    m, store, now = memory
    with browser(m) as api:
        data = {"version": 0, "items": list(CATALOG)}
        api.get(PATH)
        valid = api.cookies.get("manual_devices")
        api.cookies.clear()
        for token in (A, valid[:-1] + ("0" if valid[-1] != "0" else "1")):
            headers = {"Cookie": "manual_devices=" + token}
            assert api.post(PATH, json=data, headers=headers).status_code == 403
        now[0] += 30 * 86400
        assert api.post(PATH, json=data, headers={"Cookie": "manual_devices=" + valid}).status_code == 403
        assert not store.data


def test_browser_reopen(tmp_path, isolated):
    """SC-470 / TEST-470 · 重开服务后原凭据仍然可用，更新延长本次有效期。"""
    path, store, now = tmp_path / "devices.db", Store(), [100]
    for stage in range(2):
        m = DeviceMemory(path, store, CATALOG, clock=lambda: now[0])
        try:
            with browser(m) as api:
                if stage == 0:
                    api.get(PATH)
                    now[0] += 86400
                    assert api.post(PATH, json={"items": list(CATALOG), "version": 0}).status_code == 200
                    token = api.cookies.get("manual_devices")
                else:
                    now[0] += 29 * 86400
                    response = api.get(PATH, headers={"Cookie": "manual_devices=" + token})
                    assert response.json()["items"] == list(CATALOG)
        finally:
            m.close()


def test_mem0_never_receives_query_model(tmp_path, monkeypatch):
    """SC-469 / TEST-469 · SDK 不能拿到问答模型，误用推断时也须本地拒绝。"""
    from knowledge.processor.query_process.memory import mem0_devices as sdk
    observed = []

    def capture(*args, **kwargs):
        observed.append((args, kwargs))
        return Store()

    from types import SimpleNamespace
    import sys
    import logging
    import uvicorn
    from knowledge.api import live_manual
    monkeypatch.setattr(sdk, "Mem0Devices", capture)
    monkeypatch.setattr(logging, "disable", lambda *_: None)
    monkeypatch.setattr(sys, "argv", ["test", "--config", "unused", "--memory-dir", str(tmp_path)])
    monkeypatch.setattr(live_manual.os, "environ", {})
    monkeypatch.setattr(uvicorn, "run", lambda *a, **kw: None)
    client = object()
    monkeypatch.setattr(live_manual, "connect", lambda *_: SimpleNamespace(client=client, catalog=CATALOG))
    live_manual.main()
    args, kwargs = observed[0]
    assert client not in args and client not in kwargs.values()
    with pytest.raises(RuntimeError, match="mem0_inference_disabled"):
        sdk.InferenceDisabled().invoke("synthetic")


def test_forget_keeps_question_and_current_selection():
    """SC-470 / TEST-470 · 页面恢复偏好，忘记仅撤销长期值，保留本轮草稿。"""
    from pathlib import Path
    import subprocess

    page = (Path(__file__).parents[2] / "front/live_manual.html").read_text(encoding="utf8")
    script = page.split("<script>", 1)[1].split("</script>", 1)[0]
    harness = """
    const assert = require("node:assert/strict");
    const nodes = {};
    const document = {
      getElementById: id => nodes[id] ??= {
        elements:[], value:"", add(){}, replaceChildren(){}, firstElementChild:{cloneNode(){return this}}
      },
      querySelectorAll: () => []
    };
    const Option = class {};
    const fetch = async (url, opts) => {
      if(url==="/api/products")return {ok:true,json:async()=>["A","B","C"]};
      assert.equal(url,"/api/manual-devices");
      if(opts.method==="POST"){
        assert.deepEqual(JSON.parse(opts.body),{version:4,items:[]});
        return {ok:true,json:async()=>({version:5,items:[]})}
      }
      return {ok:true,json:async()=>({version:4,items:["B","C"],expires:1900000000})}
    };
    """
    verify = """
    setImmediate(async()=>{
      assert.equal(nodes.first.value,"B");
      assert.equal(nodes.second.value,"C");
      assert.equal(nodes.forget.hidden,false);
      nodes.question.value="draft";
      nodes.second.value="A";
      await nodes.forget.onclick();
      assert.equal(nodes.forget.hidden,true);
      assert.equal(nodes.question.value,"draft");
      assert.equal(nodes.second.value,"A");
      assert.equal(nodes.first.selectedIndex,undefined);
    });
    """
    subprocess.run(["node", "-"], input=harness + script + verify, text=True, encoding="utf8",
                   check=True, timeout=10)
