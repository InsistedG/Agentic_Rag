"""TEST-298 / SC-298 表格异议、无引文与真实工作台的逐帧交付。"""
import json

import httpx
import pytest

from knowledge.test.query.bge_cases import cases
from knowledge.test.query.bge_terminal import submit
from knowledge.test.query.test_bge_terminal import _record
from knowledge.test.query.test_query_delivery import browser


@pytest.fixture
def table_client(isolated, monkeypatch):
    from knowledge.api.app import create_agent_app
    from knowledge.processor.query_process.agent.catalog import B1Catalog
    from knowledge.processor.query_process.config import get_config
    from knowledge.processor.query_process.retrieval.registry import Registry
    from knowledge.services.agent_query_service import AgentQueryService
    from knowledge.test.query.agent_samples import SamplePlanner
    from knowledge.test.query.bge_tables import table_corpus
    from knowledge.test.query.decision_samples import DecisionLab

    docs = {(row["item_name"], row["content"]): row for row in table_corpus()}
    lab = DecisionLab(lambda item, channel: [text for name, text in docs if name == item])
    lab.entry = lambda name, text: dict(docs[name, text], chunk_id=int(docs[name, text]["chunk_id"]))
    lab.install(monkeypatch)
    catalog = B1Catalog(interfaces=("A1", "B2"), layouts=tuple(q.items for q in cases().values() if q.conditions))
    service = AgentQueryService(catalog=catalog, registry=Registry(get_config()),
                                planner=SamplePlanner(), snapshot="table-terminal")
    app = create_agent_app(service=service, public_catalog=catalog, simulated=True, show_origins=True)
    with browser(app) as client:
        yield client


@pytest.mark.parametrize("case", ["D1", "D2", "D3", "D5", "compare"])
def test_table_terminal(table_client, case):
    sync = submit(table_client, case, False, tables=True)
    assert submit(table_client, case, True, tables=True) == sync
    conflict = case == "D5"
    assert sync["outcome"] == ("conflict" if conflict else "unknown")
    assert sync["done_list"].count("定向补查 1") == sync["done_list"].count("复核条件 1") == int(not conflict)
    origins = sync["citation_origins"]
    assert sync["answer"].count("原片") == len(origins)
    assert all(r["hits"] == [{"channel": "embedding", "round": 1}] for r in origins)
    lines = sync["answer"].split("\n\n")[1:]
    if case == "compare":
        assert lines == ["A1 的接口未找到适用依据。", "B2 的接口未找到适用依据。"]
        assert origins == []
    elif conflict:
        assert [r["item"] for r in origins] == ["D5", "D5", "H1", "S1", "S2"]
        assert "支持 HDMI" in lines[0] and "不支持 HDMI" in lines[1]
    else:
        assert [r["item"] for r in origins] == ["H1", "S1", "S2"]
        assert [line.split()[0] for line in lines] == ["H1", case, "S1", "S2"]
        assert lines[1] == f"{case} 的HDMI 与 VGA 同时输出（1080p 75Hz）未找到适用依据。"


def _replay(case, row, frames, *, tables=True):
    def send(req):
        if req.method == "POST":
            assert req.url.path == "/query"
            assert req.headers["Prefer"] == 'include="citation-origins"'
            assert json.loads(req.content) == {"query": cases()[case].question, "is_stream": bool(frames)}
            return httpx.Response(200, json=row)
        assert req.url.path == "/stream/" + row["task_id"]
        data = "".join(f"event: {name}\ndata: {json.dumps(payload)}\n\n" for name, payload in frames)
        return httpx.Response(200, text=data, headers={"Content-Type": "text/event-stream"})

    with httpx.Client(transport=httpx.MockTransport(send), base_url="https://testserver") as client:
        return submit(client, case, bool(frames), tables=tables)


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("case", ["D1", "D2", "compare"])
def test_table_terminal_requires_table_mode(table_client, stream, case):
    row, frames = _record(table_client, stream, case)
    assert _replay(case, row, frames)["outcome"] == "unknown"
    with pytest.raises(ValueError):
        _replay(case, row, frames, tables=False)


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("case", ["D1", "D2", "D5", "compare"])
def test_table_terminal_wire_contract(table_client, stream, case):
    """保留原响应作阳性对照，逐次只破坏一个终态字段。"""
    row, frames = _record(table_client, stream, case)
    data = frames[-1][1] if stream else row
    original = _replay(case, row, frames)
    if case == "compare":
        assert "citation_origins" not in data and original["citation_origins"] == []
        invalid_origins = [None, [], [{"item": "A1", "chunk_id": "9100000000000002", "hits": []}]]
    else:
        origins = data["citation_origins"]
        invalid_origins = [origins[:-1], origins[::-1], [*origins, origins[0]]]
        for hit in ({"channel": "hyde", "round": 2}, {"channel": "embedding", "round": True}):
            invalid_origins.append([{**origins[0], "hits": [hit]}, *origins[1:]])
    damaged = [{"citation_origins": invalid} for invalid in invalid_origins]
    damaged.extend([{"answer": data["answer"] + "\n\n- 注意：未核实内容。"}, {"status": "failed"},
                    {"error": "timeout"}, {"outcome": "no"}, {"done_list": data["done_list"][:-1]}])
    for patch in damaged:
        altered = {**data, **patch}
        with pytest.raises(ValueError):
            _replay(case, row if stream else altered, [*frames[:-1], ("final", altered)] if stream else [])


@pytest.mark.parametrize("case", ["D1", "D2", "compare"])
def test_table_terminal_no_early_publication(table_client, case):
    row, frames = _record(table_client, True, case)
    assert _replay(case, row, frames)["outcome"] == "unknown"
    for fault in [frames + [frames[-1]], frames[:-1], frames[:2] + frames[3:],
                  [*frames[:-1], ("delta", {"text": "表格内容"}), frames[-1]],
                  [frames[0], ("progress", {**frames[1][1], "citation_origins": []}), *frames[2:]]]:
        with pytest.raises(ValueError):
            _replay(case, row, fault)


@pytest.mark.parametrize("value", [None, 1, "table", []])
def test_table_terminal_requires_explicit_flag(value):
    with pytest.raises(ValueError):
        submit(None, "compare", False, tables=value)
