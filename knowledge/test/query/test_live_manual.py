"""SPEC-145 · 独立真实手册入口的离线边界。"""
import json
from types import SimpleNamespace

import pytest

from knowledge.services import live_manual_service as live


A = "华为显示器 B3-241H"
B = "HUAWEI MateBook B5-440"
QUESTION = "分别如何用 HDMI 连接？"


class Model:
    def __init__(self, *values):
        self.values = iter(values)
        self.calls = []

    def ask(self, task, data, schema, run):
        self.calls.append(data)
        return schema.model_validate_json(json.dumps(next(self.values)))


def test_plans_are_catalog_bound(isolated):
    """SC-465 / TEST-465 · 模型只填检索词，商品和工具由服务端绑定。"""
    model = Model({"queries": [{"slot": 2, "terms": "连接显示器"}, {"slot": 1, "terms": "HDMI"}]})
    intent, plan = live.plan_query(model, None, (A, B), QUESTION)
    assert intent.items == (A, B)
    assert [g.attribute for g in intent.goals] == ["HDMI", "连接显示器"]
    assert [(s.goal, s.tool, s.after) for s in plan.steps] == [("g1", "embedding", ()), ("g2", "embedding", ())]
    assert len(model.calls) == 1 and set(model.calls[0]) == {"question", "products"}


@pytest.mark.parametrize("rows", [
    [], [{"slot": 1, "terms": "USB"}], [{"slot": 1, "terms": "a"}] * 2,
    [{"slot": 1, "terms": "a"}, {"slot": 3, "terms": "b"}],
    [{"slot": True, "terms": "a"}, {"slot": 2, "terms": "b"}],
    [{"slot": 1, "terms": "a", "tool": "web"}, {"slot": 2, "terms": "b"}],
    [{"slot": 1, "terms": " "}, {"slot": 2, "terms": "b"}],
])
def test_invalid_plan_rejected(rows, isolated):
    with pytest.raises(ValueError):
        live.plan_query(Model({"queries": rows}), None, (A, B), QUESTION)


@pytest.mark.parametrize(("items", "question"), [
    ([], QUESTION), ([A, A], QUESTION), ([A, B, "c"], QUESTION), (['" or true'], QUESTION),
    ([B], ""), ([A], "x" * 301), ([A], "a\x00b"), ([B], "sk-" + "0" * 32),
])
def test_refuse_before_model(items, question, isolated):
    with pytest.raises(ValueError):
        live.check_selection((A, B), items, question)


def rig(monkeypatch, **opts):
    from knowledge.test.query.decision_samples import DecisionLab
    from knowledge.processor.query_process.config import get_config
    from knowledge.processor.query_process.retrieval.registry import Registry
    lab = DecisionLab(lambda n, channel: [n + " 支持 HDMI 连接。\n" + n + " 支持 HDMI 连接。",
                                          "https://example.invalid/private", "secret@domain.com"])
    lab.install(monkeypatch)
    return live.LiveManualService((A, B), Registry(get_config()), opts["client"], opts["confirm"]), lab


class Client:
    def __init__(self, refs=(1, 2)):
        self.sent = []
        self.refs = refs

    def invoke(self, messages):
        payload = json.loads(messages[-1].content)
        self.sent.append(payload)
        answer = {"refs": list(self.refs)} if "lines" in payload else {
            "queries": [{"slot": i, "terms": "HDMI 连接"} for i, _ in enumerate(payload["products"], 1)]}
        return SimpleNamespace(content=json.dumps(answer), response_metadata={"finish_reason": "stop"})


def test_real_graph_exact_lines(isolated, monkeypatch):
    """SC-466 / TEST-466 · 真实图按所选型号分路，模型只能选原文，证据去重。"""
    client = Client()
    service, lab = rig(monkeypatch, client=client, confirm=lambda rows: set(rows))
    result = service.query([A, B], QUESTION)
    assert lab.calls["embedding"] == 2 and len(client.sent) == 2
    assert [row["item"] for row in result["sources"]] == [A, B]
    for row in result["sources"]:
        assert row["text"] == row["item"] + " 支持 HDMI 连接。"
        assert row["chunk_id"].isdigit() and row["chunk_id"] not in str(client.sent)
    assert len(client.sent[-1]["lines"]) == 2 and "domain.com" not in str(client.sent)
    assert "example.invalid" not in str(client.sent)
    assert not result["missing"]


@pytest.mark.parametrize("refs", [(99,), (1, 1), (True,), (-1,), (0,)])
def test_reject_invented_or_duplicate_sources(isolated, monkeypatch, refs):
    service, _ = rig(monkeypatch, client=Client(refs), confirm=lambda rows: set(rows))
    with pytest.raises(ValueError):
        service.query([A], QUESTION)


def test_no_graph_owner_no_external_evidence(isolated, monkeypatch):
    client = Client()
    service, _ = rig(monkeypatch, client=client, confirm=lambda rows: {(B, row[1]) for row in rows})
    result = service.query([A], QUESTION)
    assert result["missing"] == [A] and not result["sources"] and len(client.sent) == 1


def test_partial_and_no_answer(isolated, monkeypatch):
    for refs in ((1,), ()):
        client = Client(refs)
        service, _ = rig(monkeypatch, client=client, confirm=lambda rows: set(rows))
        result = service.query([A, B], QUESTION)
        assert result["missing"] == ([B] if refs else [A, B])
        assert len(result["sources"]) == len(refs)


def test_wrong_product_never_dispatched(isolated, monkeypatch):
    client = Client()
    service, lab = rig(monkeypatch, client=client, confirm=lambda rows: set(rows))
    with pytest.raises(ValueError):
        service.query(["not-in-catalog"], QUESTION)
    assert not client.sent and not lab.calls["embedding"]


def app_with(service):
    from fastapi.testclient import TestClient
    from knowledge.api import live_manual as host
    return TestClient(host.create_app(service), base_url="http://127.0.0.1:18781")


ORIGIN = {"Origin": "http://127.0.0.1:18781"}
BODY = {"items": [A], "question": QUESTION}


def test_local_api(isolated):
    """SC-467 / TEST-467 · 本机前端、数据范围、单次提交和敏感错误。"""
    calls = []

    def respond(items, question):
        calls.append(items)
        if len(calls) > 1:
            raise RuntimeError("PRIVATE")
        return {"sources": [], "missing": items}

    with app_with(SimpleNamespace(catalog=(A,), query=respond)) as api:
        page = api.get("/front/chat.html")
        assert page.status_code == 200 and "DeepSeek" in page.text and "textContent" in page.text
        assert "innerHTML" not in page.text and "no-store" in page.headers["cache-control"]
        assert api.get("/api/products").json() == [A]
        assert api.get("/api/products", headers={"host": "foreign.invalid"}).status_code == 403
        for headers in ({}, {"Origin": "null"}, {"Origin": "https://other.invalid"}):
            assert api.post("/api/ask", json=BODY, headers=headers).status_code == 403
        for body in ({}, {**BODY, "api_key": "PRIVATE"}, {**BODY, "items": [B]},
                     {**BODY, "question": "a" * 301}, {**BODY, "question": 3}):
            r = api.post("/api/ask", json=body, headers=ORIGIN)
            assert r.status_code == 400 and "PRIVATE" not in r.text
        assert not calls
        assert api.post("/api/ask", json=BODY, headers=ORIGIN).json()["missing"] == [A]
        failed = api.post("/api/ask", json=BODY, headers=ORIGIN)
        assert failed.status_code == 503 and "PRIVATE" not in failed.text


def test_busy_rejected(isolated):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    entered, finish = Event(), Event()

    def blocked(items, question):
        entered.set()
        assert finish.wait(6)
        return {"sources": []}

    with app_with(SimpleNamespace(catalog=(A,), query=blocked)) as api, ThreadPoolExecutor(1) as executor:
        waiting = executor.submit(api.post, "/api/ask", json=BODY, headers=ORIGIN)
        try:
            assert entered.wait(3)
            assert api.post("/api/ask", json=BODY, headers=ORIGIN).status_code == 429
        finally:
            finish.set()
        assert waiting.result().status_code == 200


def test_fixed_deepseek(isolated, monkeypatch):
    from knowledge.api import live_manual as host
    monkeypatch.setenv("OPENAI_BASE_URL", "https://other.invalid/")
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    with pytest.raises(ValueError):
        host.deepseek()
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-only")
    model = host.deepseek()
    assert model.model_name == "deepseek-flash" and model.max_retries == 0
    assert str(model.root_client.base_url).rstrip("/") == "https://api.deepseek.com"
    assert model.root_client._client.follow_redirects is False


def test_selection_filter_and_budget(isolated):
    docs = [{"item_name": A, "title": "手册", "chunk_id": "1",
             "content": "\n".join(["重复原文，不能多次入选。"] * 40 + [f"内容{i}" * 80 for i in range(100)])}]
    entries = live._visible_lines(docs, [A])
    assert len(json.dumps([r for r, _ in entries], ensure_ascii=False).encode()) <= 9700
    assert len({r["text"] for r, _ in entries}) == len(entries) > 1


def test_late_interface_line_survives_context_budget(isolated):
    """SC-466 / TEST-466 · 前部菜单和图片地址不能挤掉靠后的接口原句。"""
    docs = [{"item_name": B, "chunk_id": "3", "title": "开关机",
             "content": "\n".join([f"第{i}行设置菜单和亮度。" * 10 for i in range(30)])},
            {"item_name": B, "chunk_id": "4", "title": "菜单", "content": "HDMI https://example.invalid/"},
            {"item_name": B, "chunk_id": "5", "title": "安装",
             "content": "将线缆一端接入显示器的 HDMI 接口，另一端接入计算机。"}]
    lines = live._visible_lines(docs, [A, B], question=QUESTION)
    assert lines[0][1]["chunk_id"] == "5"
    assert not any(r["chunk_id"] == "4" for _, r in lines)
    assert len(json.dumps([r for r, _ in lines], ensure_ascii=False).encode()) <= 4850


@pytest.mark.parametrize("leading", ["![合成示意图]", "]"])
def test_mixed_image_preserves_verbatim_instructions(leading, isolated):
    """SC-466 / TEST-466 · 混排、切片从图片中段开始和带参数链接。"""
    step = "双指上下滑动：滚动浏览屏幕或文档。"
    link = "(https://example.invalid/foo.png?signature=PRIVATE)"
    text = leading + link + "；" + step + " ![不能引用图注]" + link + "；仅部分型号支持该操作。"
    rows = [{"content": text, "item_name": B, "title": "触摸板", "chunk_id": "8"}]
    options = live._visible_lines(rows, [B], question="如何滚动？")
    assert [r["text"] for _, r in options] == [step, "仅部分型号支持该操作。"]
    assert all(r["text"] in text for r, _ in options)
    assert "PRIVATE" not in str(options) and "图注" not in str(options)


def test_reject_unclosed_images_and_links(isolated):
    rows = [{"content": "https://example.invalid/x\n![图注](https://example.invalid/secretSecret\n"
                        "![不完整的图片说明\n不要泄露 sk-" + "a" * 32,
             "item_name": A, "title": "图示", "chunk_id": "99"}]
    assert not live._visible_lines(rows, [A])


def test_dependency_failures_do_not_publish(isolated, monkeypatch):
    """SC-466 / TEST-466 · 依赖故障不降级为无来源回答。"""
    client = Client((1,))
    service, lab = rig(monkeypatch, client=client, confirm=lambda rows: set(rows))
    monkeypatch.setattr(lab, "compute_score", lambda pairs: [float("nan")] * len(pairs))
    with pytest.raises(RuntimeError, match="rerank_unavailable"):
        service.query([A], QUESTION)
    assert len(client.sent) == 1


def test_image_list_marker_does_not_duplicate_quote(isolated):
    """SC-466 / TEST-466 · 图标前的列表符不能让同一原句计入两次。"""
    step = "双指上下滑动：滚动浏览屏幕或文档。"
    docs = [{"item_name": B, "title": "触摸板", "chunk_id": str(i), "content": text}
            for i, text in enumerate((step + "- ![图标](https://example.invalid/image)",
                                      step, "型号后缀为 ABC-"))]
    options = live._visible_lines(docs, [B])
    assert [x["text"] for x, _ in options] == [step, "型号后缀为 ABC-"]


def test_invalid_model_packet_stops_before_search(isolated, monkeypatch):
    client = SimpleNamespace(invoke=lambda _: SimpleNamespace(
        content='{"queries":[],"queries":[]}', response_metadata={"finish_reason": "stop"}))
    service, lab = rig(monkeypatch, client=client, confirm=lambda rows: set(rows))
    with pytest.raises(ValueError, match="model_invalid"):
        service.query([A], QUESTION)
    assert not lab.calls["embedding"]


def test_readonly_graph_failure_stops_selection(isolated, monkeypatch):
    def unavailable(rows):
        raise TimeoutError

    client = Client((1,))
    service, _ = rig(monkeypatch, client=client, confirm=unavailable)
    with pytest.raises(TimeoutError):
        service.query([A], QUESTION)
    assert len(client.sent) == 1
