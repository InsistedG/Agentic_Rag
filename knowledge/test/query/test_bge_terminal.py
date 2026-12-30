"""TEST-278 / SC-278 工作台终态与冻结原片一致，每个 SSE 帧均受检查。"""
import json

import httpx
import pytest

from knowledge.test.query.bge_cases import EXPECTED, cases, corpus
from knowledge.test.query.test_query_delivery import browser


@pytest.fixture
def workbench(isolated, monkeypatch):
    """真实工作台，合成客户端按冻结原片号返回。"""
    from knowledge.api.app import create_agent_app
    from knowledge.processor.query_process.agent.catalog import B1Catalog
    from knowledge.processor.query_process.config import get_config
    from knowledge.processor.query_process.retrieval.registry import Registry
    from knowledge.services.agent_query_service import AgentQueryService
    from knowledge.test.query.agent_samples import SamplePlanner
    from knowledge.test.query.decision_samples import DecisionLab
    from knowledge.test.query.workbench_catalog import INTERFACES, LAYOUTS

    lab = DecisionLab()
    docs = {(d["item_name"], d["content"]): d for d in corpus()}
    lab.entry = lambda name, text: dict(docs[name, text], chunk_id=int(docs[name, text]["chunk_id"]))
    lab.install(monkeypatch)
    catalog = B1Catalog(interfaces=INTERFACES, layouts=LAYOUTS)
    service = AgentQueryService(catalog=catalog, registry=Registry(get_config()),
                                planner=SamplePlanner(), snapshot="test-terminal")
    app = create_agent_app(service=service, public_catalog=catalog, simulated=True, show_origins=True)
    with browser(app) as client:
        yield client


@pytest.mark.parametrize("case,refs", [("D1", 4), ("D2", 4), ("D3", 3), ("D5", 5), ("compare", 2)])
def test_bge_terminal_delivery(workbench, case, refs):
    from knowledge.test.query.bge_terminal import submit

    sync = submit(workbench, case, False)
    streamed = submit(workbench, case, True)
    assert sync == streamed
    assert sync["outcome"] == EXPECTED[case]
    assert sync["answer"].count("原片") == len(sync["citation_origins"]) == refs
    assert sync["done_list"][-1] == "答案已核验"
    assert ("定向补查 1" in sync["done_list"]) == (case == "D3")


def _record(client, stream, case="D3"):
    """在客户端外层改动已离开应用的字节，避免污染实际业务和服务内部记录。"""
    post = client.post("/query", headers={"Prefer": 'include="citation-origins"'},
                       json={"is_stream": stream, "query": cases()[case].question})
    row = post.json()
    frames = []
    if stream:
        events = client.get("/stream/" + row["task_id"])
        for frame in events.text.removesuffix("\n\n").split("\n\n"):
            name, data = frame.split("\n")
            frames.append((name[7:], json.loads(data[6:])))
    return row, frames


def _reject(row, frames, stream=True, *, status=200, transform=lambda body: body):
    from knowledge.test.query.bge_terminal import submit

    def send(req):
        if req.method == "POST":
            return httpx.Response(status, json=row)
        data = "".join(f"event: {name}\ndata: {json.dumps(payload)}\n\n" for name, payload in frames)
        return httpx.Response(200, text=transform(data), headers={"Content-Type": "text/event-stream"})

    with httpx.Client(transport=httpx.MockTransport(send), base_url="https://testserver") as client:
        with pytest.raises(ValueError):
            submit(client, "D3", stream)


@pytest.mark.parametrize("stream", [True, False])
@pytest.mark.parametrize("fault", [
    "status", "error", "running", "unchecked", "no_retry", "extra", "missing", "outcome", "title",
    "claim", "wrong_model", "text", "receipt", "answer_id", "duplicate", "numeric", "wrong_id",
    "channel", "bool", "round", "extended", "extra_hit", "session", "generation", "message", "http",
])
def test_bge_terminal_rejects_damage(workbench, stream, fault):
    row, frames = _record(workbench, stream)
    data = frames[-1][1] if stream else row
    origins = data["citation_origins"]
    label = origins[0]
    hit = label["hits"][0]
    if fault == "status":
        data["status"] = "processing"
    if fault == "error":
        data["error"] = "query_failed"
    if fault == "running":
        data["running_list"].append("整理可见证据")
    if fault == "unchecked":
        data["done_list"].pop()
    if fault == "no_retry":
        data["done_list"].remove("定向补查 1")
    if fault == "extra":
        data["draft"] = "private"
    if fault == "missing":
        del data["citation_origins"]
    if fault == "outcome":
        data["outcome"] = "yes"
    if fault == "title":
        data["answer"] = data["answer"].replace("资料不足", "资料充足")
    if fault == "claim":
        data["answer"] += "\n\n支持 D3 双屏输出。"
    if fault == "wrong_model":
        data["answer"] = data["answer"].replace("〔H1", "〔D1")
    if fault == "text":
        data["answer"] = data["answer"].replace("75Hz", "60Hz")
    if fault == "receipt":
        data["answer"] = data["answer"].replace("未找到适用依据", "资料暂时无法读取")
    if fault == "answer_id":
        data["answer"] = data["answer"].replace(label["chunk_id"], "0")
    if fault == "duplicate":
        origins.append(label)
    if fault == "numeric":
        label["chunk_id"] = int(label["chunk_id"])
    if fault == "wrong_id":
        label["chunk_id"] = origins[1]["chunk_id"]
    if fault == "channel":
        hit["channel"] = "hyde"
    if fault == "bool":
        hit["round"] = True
    if fault == "round":
        hit["round"] = 2
    if fault == "extended":
        label["draft"] = "private"
    if fault == "extra_hit":
        label["hits"].append(hit)
    if fault == "session":
        row["session_id"] = "invalid"
    if fault == "generation":
        row["generation"] = True
    if fault == "message":
        row["message"] += "private"
    _reject(row, frames, stream, status=500 if fault == "http" else 200)


@pytest.mark.parametrize("fault", [
    "task", "submit", "ready", "delta", "progress", "snippet", "shape", "step", "log", "size",
    "final", "duplicate", "late", "line", "cr", "duplicate_field", "truncated", "trailing",
])
def test_bge_terminal_rejects_frames(workbench, fault):
    row, frames = _record(workbench, True)
    if fault == "task":
        row["task_id"] = "q_../other"
    if fault == "submit":
        row["answer"] = "private"
    if fault == "ready":
        frames.pop(0)
    if fault == "delta":
        frames.insert(1, ("delta", {"text": "private"}))
    if fault == "progress":
        frames.pop(1)
    if fault == "snippet":
        frames[1][1]["running_list"] = ["原片 1"]
    if fault == "shape":
        frames[2][1]["citation_origins"] = []
    if fault == "step":
        frames[1], frames[2] = frames[2], frames[1]
    if fault == "log":
        frames[-2][1]["msg"] += "private"
    if fault == "size":
        frames[-2][1]["msg"] = "答案字数 0"
    if fault == "final":
        frames.pop()
    if fault == "duplicate":
        frames.append(frames[-1])
    if fault == "late":
        frames.append(("progress", {}))
    transform = {
        "line": lambda text: text.replace("\n\n", "\ndata: private\n\n", 1),
        "cr": lambda text: text.replace('{"status":', '{\r"status":', 1),
        "duplicate_field": lambda text: text.replace('{"status":', '{"status": "private", "status":', 1),
        "truncated": lambda text: text.removesuffix("\n\n"),
        "trailing": lambda text: text + "private",
    }
    _reject(row, frames, transform=transform.get(fault, lambda body: body))
