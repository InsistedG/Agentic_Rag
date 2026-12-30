import json
from threading import Lock
import queue
import asyncio
from typing import Dict, Any, Optional, AsyncGenerator
from fastapi import Request


class SSEEvent:
    READY = "ready"         # 连接建立
    PROGRESS = "progress"   # 任务节点进度
    DELTA = "delta"         # LLM 流式输出增量
    FINAL = "final"         # 最终完整答案


# 全局 SSE 任务队列存储
# Key: task_id, Value: queue.Queue
_task_stream: Dict[str, queue.Queue] = {}
_lock = Lock()


def get_sse_queue(task_id: str) -> Optional[queue.Queue]:
    """获取指定任务的队列"""
    return _task_stream.get(task_id)


def create_sse_queue(task_id: str, *, owner=None) -> queue.Queue:
    """创建并注册一个新的 SSE 队列"""
    q = queue.Queue(maxsize=512)
    q.owner = owner
    q.subscribed = q.finished = False
    with _lock:
        _task_stream[task_id] = q
    return q


def claim_queue(task_id: str, *, owner=None):
    from fastapi import HTTPException
    with _lock:
        q = _task_stream.get(task_id)
        # 在同一把锁内先过应用归属，再检查独占订阅，避免透露其他实例的订阅状态。
        if q is None or q.owner is not owner:
            raise HTTPException(404, "not_found")
        if getattr(q, "subscribed", False):
            raise HTTPException(409, "already_subscribed")
        q.subscribed = True
        return q


def remove_sse_queue(task_id: str, instance):
    with _lock:
        if _task_stream.get(task_id) is instance:
            _task_stream.pop(task_id, None)


def _sse_pack(event: str, data: Dict[str, Any]) -> str:
    """打包 SSE 消息格式"""
    payload = json.dumps(data, ensure_ascii=False)
    return f"event: {event}\ndata: {payload}\n\n"


def push_sse_event(task_id: str, event: str, data: Dict[str, Any]):
    """限制积压，保留一个终态位置。丢失的增量由完整 final 覆盖。"""
    with _lock:
        q = _task_stream.get(task_id)
        if q is None or q.finished:
            return
        if event == SSEEvent.FINAL:
            q.finished = True
        elif q.qsize() >= q.maxsize - 1:
            return
        q.put_nowait({"event": event, "data": data})


async def sse_generator(task_id: str, request: Request, instance=None) -> AsyncGenerator[str, None]:
    q = instance if instance is not None else get_sse_queue(task_id)
    # 应用专属队列不能由旧的按任务号读取入口接管。拒绝时也不能执行下方清理。
    if q is None or (q.owner is not None and (instance is None or not q.subscribed)):
        return
    try:
        yield _sse_pack(SSEEvent.READY, {})
        while get_sse_queue(task_id) is q and not await request.is_disconnected():
            try:
                msg = await asyncio.to_thread(q.get, True, 0.5)
            except queue.Empty:
                continue
            if get_sse_queue(task_id) is not q:
                break
            payload = _sse_pack(msg["event"], msg["data"])
            # 序列化期间可能发生撤销或队列替换，在交付前再次核对实例。
            if get_sse_queue(task_id) is not q:
                break
            yield payload
            if msg["event"] == SSEEvent.FINAL:
                break
    except (ConnectionResetError, BrokenPipeError):
        return
    finally:
        remove_sse_queue(task_id, q)
