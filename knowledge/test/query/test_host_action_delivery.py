"""TEST-330 / SC-330 真实单轮 BGE 宿主与 ChatOpenAI，SDK 仅接收手写的内存回包。"""
from collections import Counter
import json
from types import SimpleNamespace

import httpx
from langchain_openai import ChatOpenAI
import pytest

from knowledge.processor.query_process.agent.tools import ToolRun
from knowledge.test.query import agent_samples
from knowledge.test.query.bge_cases import cases
from knowledge.test.query.bge_terminal import submit
from knowledge.test.query.test_bge_live_preview import host
from knowledge.test.query.test_query_delivery import events


def _plan(tool="embedding", *, delayed=True, extra=False):
    """主机先行，两屏并行。扩展坞可同主机起步，也可等待两屏成功。"""
    steps = [
        dict(key="origin", goal="g1", tool="embedding"),
        dict(key="left", goal="g3", tool="embedding", after=["origin"]),
        dict(key="right", goal="g4", tool="embedding", after=["origin"]),
    ]
    if extra:
        steps.append(dict(key="first", goal="g2", tool="embedding"))
    steps.append(dict(key="dock", goal="g2", tool=tool, after=["left", "right"] if delayed else []))
    return dict(version=1, steps=steps)


@pytest.fixture
def bridge(request, isolated, monkeypatch):
    seen = SimpleNamespace(plan=_plan(), requests=[], actions=[])
    original = ToolRun.perform

    def observe(run, step, goal, round_no=1):
        action = (round_no, goal.item, step.tool)
        seen.actions.append(action)
        # 即使策略失效，也不允许非法步骤调用任何底层客户端。
        if not (round_no == 1 and step.tool == "embedding") and action != (2, "D3", "hyde"):
            raise RuntimeError("unexpected_tool")
        return original(run, step, goal, round_no)

    def respond(req):
        seen.requests.append(req)
        reply = dict(index=0, finish_reason="stop",
                     message=dict(role="assistant", content=json.dumps(seen.plan)))
        return httpx.Response(200, json=dict(id="fixture", created=1, object="chat.completion",
                                             model="fixture", choices=[reply]))

    monkeypatch.setattr(ToolRun, "perform", observe)
    with httpx.Client(transport=httpx.MockTransport(respond), trust_env=False) as http:
        planner = ChatOpenAI(model="fixture", api_key="fixture-only", base_url="https://example.invalid/v1",
                             http_client=http, http_socket_options=(), max_retries=2, timeout=60.,
                             model_kwargs={"response_format": {"type": "json_object"}})
        monkeypatch.setattr(agent_samples, "SamplePlanner", lambda: planner)
        # 先注入 SDK 再按原入口创建真实应用，沿用隔离索引、重排分数与旧图禁用检查。
        seen.client, seen.ranker, _ = request.getfixturevalue("host")
        yield seen
        assert planner.max_retries == 2 and planner.max_tokens is None and not http.is_closed


def _check_single_request(bridge, case):
    request, = bridge.requests
    assert (request.method, request.url.path) == ("POST", "/v1/chat/completions")
    assert request.headers.get("x-stainless-retry-count") == "0"
    assert all(0 < v <= 25 for v in request.extensions["timeout"].values())
    body = json.loads(request.content)
    assert body["max_completion_tokens"] == 2048 and "max_tokens" not in body
    assert body["response_format"] == {"type": "json_object"} and not body.get("stream")
    intent = cases()[case]
    assert json.loads(body["messages"][-1]["content"]) == {
        "question": intent.question, "goals": [goal.model_dump() for goal in intent.goals],
        "conditions": list(intent.conditions), "max_tasks": 8,
    }


@pytest.mark.parametrize("stream", [False, True], ids=["sync", "sse"])
@pytest.mark.parametrize("tool,case", [("kg", "D2"), ("hyde", "D3")])
@pytest.mark.parametrize("delayed,extra", [(False, False), (True, False), (True, True)])
def test_host_action_rejects_entire_plan(bridge, stream, tool, case, delayed, extra):
    """合法目标、已覆盖目标的附加动作和末端违规都必须在第一个 Send 前整体拦截。"""
    bridge.plan = _plan(tool, delayed=delayed, extra=extra)
    response = bridge.client.post("/query", headers={"Prefer": 'include="citation-origins"'},
                                  json={"query": cases()[case].question, "is_stream": stream,
                                        "allowed_actions": [[1, case, tool]], "snapshot": "override"})
    assert response.status_code == 200
    row = response.json()
    if stream:
        assert "answer" not in row and "citation_origins" not in row
        frames = events(bridge.client.get("/stream/" + row["task_id"]))
        assert frames[0] == ("ready", {}) and frames[-1][0] == "final"
        assert all(k in ("progress", "node_log") and "answer" not in v for k, v in frames[1:-1])
        assert "citation_origins" not in str(frames[:-1])
        row = frames[-1][1]
    _check_single_request(bridge, case)
    assert bridge.actions == []
    bridge.ranker.compute_score.assert_not_called()
    assert row["status"] == row["outcome"] == "failed" and row["error"] == "query_failed"
    assert not row["answer"] and not row["running_list"] and "citation_origins" not in row
    assert "答案已核验" not in row["done_list"] and "unexpected_tool" not in str(row)


@pytest.mark.parametrize("stream", [False, True], ids=["sync", "sse"])
@pytest.mark.parametrize("case,outcome,refs", [
    ("D1", "no", 4), ("D2", "yes", 4), ("D3", "unknown", 3), ("D5", "conflict", 5),
])
def test_host_action_accepts_diamond(bridge, stream, case, outcome, refs):
    """手写菱形计划保留依赖。只有 D3 在全部首轮取证结束后执行一次 HyDE。"""
    result = submit(bridge.client, case, stream)
    _check_single_request(bridge, case)
    assert result["outcome"] == outcome and len(result["citation_origins"]) == refs
    assert bridge.actions[0] == (1, "H1", "embedding")
    assert Counter(bridge.actions[1:3]) == Counter([(1, "S1", "embedding"), (1, "S2", "embedding")])
    tail = [(1, case, "embedding")]
    if case == "D3":
        tail.append((2, "D3", "hyde"))
    assert bridge.actions[3:] == tail
    assert bridge.ranker.compute_score.call_count == len(bridge.actions)
    assert all(len(c.args[0]) == 5 for c in bridge.ranker.compute_score.call_args_list)


@pytest.mark.parametrize("stream", [False, True], ids=["sync", "sse"])
def test_failed_increment_keeps_initial_evidence_private(monkeypatch, request, stream):
    """首轮正常。受信宿主去掉唯一补查授权后，不得将已有原片作为正常答案发出。"""
    from knowledge.services import agent_query_service as service
    from knowledge.test.query.test_bge_live_preview import _send

    original = service.AgentQueryService

    def first_round_only(**options):
        actions = options["allowed_actions"]
        assert (2, "D3", "hyde") in actions
        options["allowed_actions"] = actions - {(2, "D3", "hyde")}
        return original(**options)

    monkeypatch.setattr(service, "AgentQueryService", first_round_only)
    bridge = request.getfixturevalue("bridge")
    row = _send(bridge.client, cases()["D3"].question, stream)
    _check_single_request(bridge, "D3")
    assert len(bridge.actions) == bridge.ranker.compute_score.call_count == 4
    assert all(turn == 1 and tool == "embedding" for turn, _, tool in bridge.actions)
    assert row["status"] == row["outcome"] == "failed"
    assert not row["answer"] and "citation_origins" not in row
    assert "原片" not in str(row) and "答案已核验" not in row["done_list"]
