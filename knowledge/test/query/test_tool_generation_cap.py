"""TEST-261 / SC-261 真实同步 SDK 的最终工具请求，传输只走内存。"""
import json

import httpx
import pytest
from langchain_openai import ChatOpenAI

from knowledge.processor.query_process.agent.context import Budget
from knowledge.test.query.phase2_fixtures import Lab
from knowledge.test.query.test_agent_model_limits import _reply
from knowledge.test.query.test_agent_tools import action, run
from knowledge.tools import llm_utils


@pytest.mark.parametrize("tool", ["hyde", "kg"])
@pytest.mark.parametrize("options,cap,fault", [
    ({}, 2048, None),
    ({"max_tokens": 8192}, 2048, None),
    ({"max_completion_tokens": 512}, 512, None),
    ({"max_tokens": 0}, None, None),
    ({"max_tokens": -1}, None, None),
    ({"extra_body": {"max_tokens": 4096}}, None, None),
    ({"extra_body": {"max_completion_tokens": 32}}, None, None),
    ({"extra_body": {"enable_thinking": False}}, 2048, None),
    ({}, 2048, "truncated"),
    ({}, 2048, "oversized"),
])
def test_tool_generation_cap(isolated, monkeypatch, tool, options, cap, fault):
    """TEST-261 / SC-261 只消费一次，缩小原有较大限制。拒绝错误响应和可覆盖的额外限制。"""
    lab, sent, budget = Lab(), [], Budget(limit=1)
    lab.install(monkeypatch)
    fmt = {"type": "json_object"} if tool == "kg" else None

    def send(request):
        sent.append(json.loads(request.content))
        content = '{"entities":["接口"]}' if tool == "kg" else "SYNTH-HYPOTHESIS"
        if fault == "oversized":
            content = _reply(tool, 2049)
        finish = "length" if fault == "truncated" else "stop"
        message = {"role": "assistant", "content": content}
        return httpx.Response(200, json={"model": "fixture", "id": "offline", "created": 1,
                              "object": "chat.completion", "choices": [
                                  {"index": 0, "finish_reason": finish, "message": message}]})

    with httpx.Client(transport=httpx.MockTransport(send), trust_env=False) as http:
        client = ChatOpenAI(model="fixture", api_key="fixture-only", base_url="https://example.invalid/v1",
                            http_client=http, model_kwargs={"response_format": fmt} if fmt else {}, **options)
        original = client.max_tokens
        monkeypatch.setattr(llm_utils, "get_llm_client", lambda **kw: client)
        current = run()
        current.bind_model_budget(budget)
        result = current.perform(*action("first", tool))
        assert budget.tool_calls == budget.total_calls == 1 and budget.tool_used > 2048
        assert client.max_tokens == original and not http.is_closed
        if cap is None or fault:
            assert result.attempt.status == "error"
            assert not result.candidates and not result.extras and not lab.calls
        else:
            assert result.attempt.status == "ok" and result.candidates
        retry = current.perform(*action("second", tool))
        assert (retry.attempt.status, retry.attempt.reason) == ("error", "budget")
        assert len(sent) == int(cap is not None)
        if sent:
            body, = sent
            assert body.get("response_format") == fmt
            assert body.get("max_completion_tokens") == cap and "max_tokens" not in body
            if "enable_thinking" in options.get("extra_body", {}):
                assert body["enable_thinking"] is False
