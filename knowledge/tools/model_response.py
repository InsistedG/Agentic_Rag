"""导入和查询共用的模型消息终态检查。此处不初始化客户端、预算或图。"""
from langchain_core.messages import AIMessage, BaseMessage, BaseMessageChunk


def _check_signals(get):
    """消息属性、额外字段和返回元数据都不能带有冲突信号。"""
    if (get("finish_reason", "stop") not in ("stop", "completed")
            or get("stop_reason", None) not in (None, "stop", "completed", "end_turn")
            or get("status", "completed") != "completed"):
        raise ValueError
    for name in ("refusal", "error", "incomplete_details", "function_call", "audio"):
        if get(name, None) is not None:
            raise ValueError
    for name in ("tool_calls", "invalid_tool_calls", "tool_call_chunks"):
        if get(name, []) != []:
            raise ValueError


def checked_content(response, *, allow_legacy=False):
    """先确认结束原因，包括没有正文的拒答。是否允许空答重试由调用方决定。"""
    if isinstance(response, BaseMessage) and (
            not isinstance(response, AIMessage) or isinstance(response, BaseMessageChunk)):
        raise ValueError
    missing = object()
    metadata = getattr(response, "response_metadata", missing)
    extra = getattr(response, "additional_kwargs", {})
    if not isinstance(extra, dict):
        raise ValueError
    if metadata is missing and allow_legacy and not isinstance(response, BaseMessage):
        if any(key in extra or hasattr(response, key) for key in ("finish_reason", "stop_reason", "status")):
            raise ValueError
    else:
        if not isinstance(metadata, dict) or "finish_reason" not in metadata:
            raise ValueError
        _check_signals(metadata.get)
    _check_signals(extra.get)
    _check_signals(lambda name, default: getattr(response, name, default))
    return response.content


def final_text(response, *, limit, allow_legacy=False) -> str:
    """只接收最终纯文本。旧工具替身可不携带返回元数据，显式空或损坏的元数据不可豁免。"""
    try:
        body = checked_content(response, allow_legacy=allow_legacy)
        if (type(limit) is not int or type(body) is not str or not body.strip()
                or len(body.encode("utf-8")) > limit):
            raise ValueError
        return body
    except Exception:
        raise ValueError("invalid_response") from None
