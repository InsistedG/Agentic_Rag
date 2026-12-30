"""SC-177 通过内存传输给真实 Chat Completions SDK 回送原始响应。"""
import json

import httpx
import pytest
from langchain_openai import ChatOpenAI

from knowledge.processor.query_process.agent.context import Budget
from knowledge.processor.query_process.agent.service import DecisionService
from knowledge.test.query.decision_samples import DecisionLab, chain, resolve_decision
from knowledge.test.query.test_agent_tools import action, run
from knowledge.test.query.test_sdk_dispatch import _completion, _PRIVATE
from knowledge.test.query.test_tool_finality import _body


def _packet(role, messages):
    if role in ("planner", "writer"):
        return _completion(role, messages, "ok").json()
    return {"id": "fixture", "created": 1, "object": "chat.completion", "model": "fixture",
            "choices": [{"index": 0, "finish_reason": "stop",
                         "message": {"role": "assistant", "content": _body(role)}}]}


def _raw(packet, case):
    choice, = packet["choices"]
    message = choice["message"]
    envelopes = {"packet": packet, "choice": choice, "message": message}
    if case == "valid":
        packet["status"] = choice["status"] = message["status"] = "completed"
        message["refusal"] = None
    elif case == "nulls":
        # SDK 的可选字段允许 null，此时没有额外动作或拒绝。
        message.update(refusal=None, tool_calls=None, function_call=None, audio=None)
    elif case == "multiple":
        packet["choices"].append(dict(choice, index=1, message=dict(message, refusal=_PRIVATE)))
    elif case == "empty":
        packet["choices"] = []
    elif case == "chunk":
        packet["object"] = "chat.completion.chunk"
    elif case.startswith("index-"):
        choice["index"] = {"index-one": 1, "index-false": False, "index-str": "0", "index-float": 0.}[case]
    elif case.startswith("missing-"):
        name = case.removeprefix("missing-")
        del (message if name == "role" else choice)[name]
    elif case == "user":
        message["role"] = "user"
    elif case == "truncated":
        choice["finish_reason"] = "length"
    elif case.startswith("duplicate-"):
        # 保留重复的原始字段，末次值为合法正文，直接转为 dict 会丢掉首个冲突值。
        name = case.removeprefix("duplicate-")
        key = json.dumps(name) + ":"
        original = json.dumps(packet, ensure_ascii=False)
        assert original.count(key) == 1
        return original.replace(key, key + json.dumps(_PRIVATE) + "," + key)
    else:
        level, field = case.split("-")
        envelopes[level][field] = {
            "status": "incomplete", "refusal": _PRIVATE, "error": {"message": _PRIVATE},
            "stop_reason": "max_tokens", "incomplete_details": {"reason": "max_output_tokens"},
            "finish_reason": "content_filter", "audio": {"data": _PRIVATE},
            "tool_calls": [{"type": "function", "id": "t", "function": {"name": "tool", "arguments": "{}"}}],
        }[field]
    return json.dumps(packet, ensure_ascii=False)


@pytest.mark.parametrize("role, json_mode, case", [
    # 四条链路各跑一次正常和多候选对照，其余边界分配给不同角色及两类 SDK 调用。
    (role, role in ("writer", "kg"), case)
    for role, faults in (
        ("planner", ["empty", "index-one", "missing-role", "message-status", "choice-refusal",
                     "packet-error", "duplicate-choices", "choice-stop_reason"]),
        ("writer", ["nulls", "index-false", "missing-finish_reason", "packet-status", "choice-error",
                    "message-refusal", "duplicate-index", "message-audio"]),
        ("hyde", ["index-float", "user", "truncated", "choice-status", "message-error",
                  "packet-refusal", "duplicate-content", "packet-incomplete_details"]),
        ("kg", ["missing-index", "index-str", "chunk", "packet-finish_reason", "message-tool_calls",
                "message-finish_reason", "duplicate-role", "duplicate-finish_reason"]),
    ) for case in ("valid", "multiple", *faults)
])
def test_sdk_envelope(isolated, monkeypatch, caplog, role, json_mode, case):
    """TEST-177 / SC-177 单次请求必须只收到一条完整助手回复，解析前不得丢弃冲突信号。"""
    from knowledge.tools import llm_utils

    lab, sent = DecisionLab(), []
    lab.install(monkeypatch)
    current, budget = run(), Budget(limit=1)
    options = {"response_format": {"type": "json_object"}} if json_mode else {}

    def respond(request):
        data = json.loads(request.content)
        raw = _raw(_packet(role, data["messages"]), case)
        sent.append((request.method, request.url.path, data["n"], data.get("response_format"),
                     budget.total_calls, budget.total_used))
        return httpx.Response(200, content=raw.encode("utf-8"), headers={"content-type": "application/json"})

    with httpx.Client(transport=httpx.MockTransport(respond), trust_env=False) as http:
        shared = ChatOpenAI(model="fixture", api_key="fixture-only", base_url="https://example.invalid/v1",
                            n=1, http_client=http, http_socket_options=(), model_kwargs=options)
        if role in ("planner", "writer"):
            service = DecisionService(current, shared if role == "planner" else None,
                                      writer=shared if role == "writer" else None, budget=budget)
            intent = chain("D2") if role == "planner" else resolve_decision("A1 有哪些接口？")
            outcome = service.respond(intent)
        else:
            monkeypatch.setattr(llm_utils, "get_llm_client", lambda *a, **kw: shared)
            current.bind_model_budget(budget)
            outcome = current.perform(*action(tool=role))

    assert sent == [("POST", "/v1/chat/completions", 1, options.get("response_format"), 1, budget.total_used)]
    assert budget.total_calls == 1 and budget.total_used > 0
    assert _PRIVATE not in repr(outcome) + caplog.text
    valid = case in ("valid", "nulls")
    if role in ("planner", "writer"):
        # 写作在 A1 取证后执行，失败时不再有合格答案或引用。规划拒绝则根本不取证。
        count = 1 if role == "writer" else (4 if valid else 0)
        assert outcome.attempts == lab.calls["embedding"] == lab.calls["encode"] == count
        assert outcome.eligible is valid
        if valid:
            assert outcome.code == ("yes" if role == "planner" else "facts")
            assert outcome.text.count("原片") == len(outcome.citations) == count
        else:
            assert outcome.code == ("failed" if role == "planner" else "unknown")
            assert not outcome.citations and "原片" not in outcome.text
    elif valid:
        assert outcome.attempt.status == "ok" and outcome.candidates
        assert lab.calls["encode"] == lab.calls["kg_load" if role == "kg" else "hyde"] == 1
    else:
        assert outcome.attempt.status == "error" and outcome.attempt.started
        assert not outcome.candidates and not outcome.extras and not lab.calls
