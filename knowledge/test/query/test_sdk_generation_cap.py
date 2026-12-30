"""TEST-260 / SC-260 检查实际发给同步 Chat Completions 的生成上限和回包边界。"""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from copy import deepcopy
import json
from threading import Barrier

import httpx
from langchain_openai import ChatOpenAI
from pydantic import BaseModel
import pytest

from knowledge.processor.query_process.agent.context import Budget
from knowledge.processor.query_process.agent.graph import ScopedModel
from knowledge.processor.query_process.agent.model import StructuredModel
from knowledge.test.query.test_sdk_scope import _run


class Reply(BaseModel):
    text: str


@contextmanager
def _client(sent, *, meet=None, text="正常", finish="stop", **options):
    def respond(request):
        body = json.loads(request.content)
        sent.append(body)
        if meet is not None:
            meet.wait(timeout=4.)
        content = json.dumps({"text": text}, ensure_ascii=False)
        choice = dict(index=0, finish_reason=finish, message={"role": "assistant", "content": content})
        return httpx.Response(200, json=dict(id="fixture", created=1, object="chat.completion",
                                             model="fixture", choices=[choice]))

    with httpx.Client(transport=httpx.MockTransport(respond), trust_env=False) as http:
        client = ChatOpenAI(model="fixture", api_key="fixture-only", base_url="https://example.invalid/v1",
                            http_client=http, http_socket_options=(), **options)
        original = deepcopy((client.max_tokens, client.model_kwargs, client.extra_body))
        root, completions = client.root_client, client.client
        yield client
        assert client.root_client is root and client.client is completions and not http.is_closed
        assert original == (client.max_tokens, client.model_kwargs, client.extra_body)


def _ask(client, budget, reply=128):
    model = ScopedModel(_run([10.]), StructuredModel(client, budget=budget, reply=reply))
    return model.ask("原样返回", {"case": reply}, Reply).text


def _cap(body):
    assert "max_tokens" not in body
    value = body.get("max_completion_tokens")
    assert type(value) is int and value > 0
    return value


@pytest.mark.parametrize("json_mode", [False, True])
@pytest.mark.parametrize("options,expected", [
    ({}, 128), ({"max_tokens": 8192}, 128), ({"max_completion_tokens": 8192}, 128),
    ({"max_tokens": 128}, 128), ({"max_tokens": 64}, 64), ({"max_completion_tokens": 64}, 64),
])
def test_sdk_generation_cap_request(isolated, options, expected, json_mode):
    sent, budget = [], Budget()
    kwargs = {"response_format": {"type": "json_object"}} if json_mode else {}
    with _client(sent, model_kwargs=kwargs, **options) as client:
        assert _ask(client, budget) == "正常"
    assert len(sent) == budget.total_calls == 1
    assert sent[0].get("response_format") == kwargs.get("response_format")
    assert _cap(sent[0]) == expected


@pytest.mark.parametrize("alias", ["max_tokens", "max_completion_tokens"])
def test_sdk_generation_cap_promoted(isolated, alias):
    sent = []
    with pytest.warns(UserWarning, match="model_kwargs"):
        with _client(sent, model_kwargs={alias: 64}) as client:
            assert client.max_tokens == 64 and alias not in client.model_kwargs
            assert _ask(client, Budget()) == "正常"
    assert len(sent) == 1 and _cap(sent[0]) == 64


@pytest.mark.parametrize("field", ["model_kwargs", "extra_body"])
@pytest.mark.parametrize("alias", ["max_tokens", "max_completion_tokens"])
@pytest.mark.parametrize("value", [64, 8192, None])
def test_sdk_generation_cap_override(isolated, field, alias, value):
    sent, budget = [], Budget()
    with _client(sent, max_tokens=90) as client:
        # 模拟装配后残留的字段，区分构造时已被 SDK 正常提升的别名。
        params = {alias: value}
        changed = client.model_copy(update={field: params})
        with pytest.raises(ValueError, match="model_invalid"):
            _ask(changed, budget)
        assert params == {alias: value}
    assert not sent and budget.total_calls == 1


@pytest.mark.parametrize("limit", [0, -1, True, 1.5, "64"])
def test_sdk_generation_cap_invalid(isolated, limit):
    sent, budget = [], Budget()
    with _client(sent) as client:
        changed = client.model_copy(update={"max_tokens": limit})
        with pytest.raises(ValueError, match="model_invalid"):
            _ask(changed, budget)
    assert not sent and budget.total_calls == 1


def test_sdk_generation_cap_parallel(isolated):
    sent, budget = [], Budget()
    with _client(sent, max_tokens=320, meet=Barrier(2)) as shared:
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda reply: _ask(shared, budget, reply), (96, 512)))
        assert results == ["正常", "正常"]
    assert len(sent) == budget.total_calls == 2
    assert {json.loads(body["messages"][-1]["content"])["case"]: _cap(body)
            for body in sent} == {96: 96, 512: 320}


@pytest.mark.parametrize("finish,delta", [("stop", 0), ("stop", -1), ("length", 0)])
def test_sdk_generation_cap_text(isolated, finish, delta):
    sent, budget = [], Budget()
    text = "手册" * 10
    size = len(json.dumps({"text": text}, ensure_ascii=False).encode("utf-8"))
    with _client(sent, text=text, finish=finish, max_tokens=64) as client:
        if finish == "stop" and delta == 0:
            assert _ask(client, budget, size) == text
        else:
            with pytest.raises(ValueError, match="model_invalid"):
                _ask(client, budget, size + delta)
    assert len(sent) == budget.total_calls == 1
    assert _cap(sent[0]) == 64


def test_sdk_generation_cap_unscoped(isolated):
    sent = []
    with _client(sent, max_tokens=8192) as client:
        assert _ask(client, Budget()) == "正常"
        assert StructuredModel(client, budget=Budget(), reply=128).ask("原样返回", {}, Reply).text == "正常"
    assert [_cap(body) for body in sent] == [128, 8192]
