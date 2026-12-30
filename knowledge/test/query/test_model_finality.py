"""TEST-163 / SC-163 只有确定完成的纯文本消息可以进入结构化决策。"""
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from langchain_core.messages import AIMessage, AIMessageChunk, HumanMessage, SystemMessage

from knowledge.processor.query_process.agent import model
from knowledge.processor.query_process.agent.context import Budget
from knowledge.processor.query_process.agent.routing import Hint


BODY = '{"path":"fast","confidence":0.93}'
STOP = {"finish_reason": "stop"}
PRIVATE = "SYNTH_PRIVATE"


@pytest.mark.parametrize("reason", ["stop", "completed"])
def test_model_finality_valid(isolated, reason):
    """TEST-163 / SC-163 保留 SDK 无拒绝标记和合法终态。"""
    message = AIMessage(content=BODY, response_metadata={"finish_reason": reason, "status": "completed"},
                        additional_kwargs={"refusal": None})
    client = Mock()
    client.invoke.return_value = message
    budget = Budget()
    result = model.StructuredModel(client, budget=budget, reply=len(BODY)).ask("路由", {}, Hint)
    assert result == Hint(path="fast", confidence=.93)
    assert budget.calls == client.invoke.call_count == 1
    assert [m.type for m in client.invoke.call_args.args[0]] == ["system", "human"]


@pytest.mark.parametrize("channel", ["direct", "additional_kwargs", "response_metadata"])
@pytest.mark.parametrize("field, value", [
    ("refusal", PRIVATE), ("refusal", ""), ("status", "incomplete"), ("status", None),
    ("error", {"message": PRIVATE}), ("incomplete_details", {"reason": "max_output_tokens"}),
    ("tool_calls", [{"name": PRIVATE}]), ("invalid_tool_calls", [{"error": PRIVATE}]),
    ("function_call", {"name": PRIVATE}), ("tool_call_chunks", [{"name": PRIVATE}]),
    ("audio", {"data": PRIVATE}), ("finish_reason", "length"), ("stop_reason", "max_tokens"),
])
def test_model_finality_conflict(isolated, channel, field, value):
    """TEST-163 / SC-163 任意通道上的否决都优先于正文，拒绝后禁止自动重试或退还预算。"""
    fields = {field: value}
    packet = AIMessage(content=BODY, response_metadata=STOP)
    if channel == "direct":
        packet = packet.model_copy(update=fields)
    else:
        getattr(packet, channel).update(fields)
    client = Mock()
    client.invoke.return_value = packet
    budget = Budget(limit=1)
    instance = model.StructuredModel(client, budget=budget)
    with pytest.raises(ValueError, match="^model_invalid$"):
        instance.ask("路由", {}, Hint)
    used = budget.used
    with pytest.raises(ValueError, match="^model_budget_exhausted$"):
        instance.ask("路由", {}, Hint)
    assert budget.calls == client.invoke.call_count == 1 and budget.used == used > 0


@pytest.mark.parametrize("message", [
    AIMessageChunk(content=BODY, response_metadata=STOP),
    HumanMessage(content=BODY, response_metadata=STOP),
    SystemMessage(content=BODY, response_metadata=STOP),
    AIMessage(content=BODY),
    AIMessage(content=[{"type": "text", "text": BODY}], response_metadata=STOP),
    SimpleNamespace(content=BODY),
    SimpleNamespace(content=BODY, response_metadata=STOP, additional_kwargs=None),
    SimpleNamespace(content=BODY, response_metadata=STOP, additional_kwargs=[]),
    SimpleNamespace(content=BODY, response_metadata=STOP, tool_calls={}),
    SimpleNamespace(content=BODY, response_metadata=STOP, invalid_tool_calls=""),
    SimpleNamespace(content=BODY, response_metadata={"finish_reason": ["stop"]}),
])
def test_model_finality_shape(isolated, message):
    """TEST-163 / SC-163 拒绝分片、错误角色、混合内容与畸形元数据。"""
    client = SimpleNamespace(invoke=lambda _: message)
    with pytest.raises(ValueError, match="^model_invalid$"):
        model.StructuredModel(client).ask("路由", {}, Hint)


@pytest.mark.parametrize("failure", [ValueError("cancelled"), TimeoutError("expired")])
def test_model_finality_recheck(isolated, failure):
    """TEST-163 / SC-163 预留期间失权，不能把撤销误报成模型格式错误。"""
    budget = Budget()
    client = Mock()
    client.invoke.return_value = AIMessage(content=BODY, response_metadata=STOP)

    def check():
        if budget.calls:
            raise failure

    with pytest.raises(type(failure), match=str(failure)):
        model.StructuredModel(client, check=check, budget=budget).ask("路由", {}, Hint)
    assert budget.calls == 1 and budget.used > 0
    client.invoke.assert_not_called()


def test_model_finality_legacy(isolated):
    """TEST-163 / SC-163 仅允许工具旧替身完全省略结束元数据。字节上限按原文计。"""
    legacy = SimpleNamespace(content=" 甲 ")
    assert model.final_text(legacy, limit=5, allow_legacy=True) == " 甲 "
    for message in (legacy, SimpleNamespace(content="甲", response_metadata={}),
                    AIMessage(content="甲"), SimpleNamespace(content="甲", refusal=PRIVATE),
                    SimpleNamespace(content="甲", status="failed"),
                    SimpleNamespace(content="  "), SimpleNamespace(content="\ud800")):
        with pytest.raises(ValueError, match="^invalid_response$"):
            model.final_text(message, limit=4, allow_legacy=True)
    with pytest.raises(ValueError, match="^invalid_response$"):
        model.final_text(legacy, limit=5)


def test_model_finality_plain_text(isolated):
    """TEST-163 / SC-163 通过校验的原文不能在 HyDE 拼接时替换为另一段内容。"""
    class Changed(str):
        def __format__(self, spec):
            return PRIVATE

    packet = SimpleNamespace(content=Changed(BODY), response_metadata=STOP)
    with pytest.raises(ValueError, match="^invalid_response$"):
        model.final_text(packet, limit=2048)
