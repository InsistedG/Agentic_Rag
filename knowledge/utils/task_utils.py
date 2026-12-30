"""任务追踪工具 — 内存字典管理 running / done / status"""

from typing import TYPE_CHECKING, Dict, List
from collections import defaultdict
from dataclasses import dataclass
from threading import RLock, Timer
from time import monotonic

if TYPE_CHECKING:
    from knowledge.api.query_access import Session

# 正在运行的节点列表（key: task_id, value: [node_name, ...]）
_tasks_running_list: Dict[str, List[str]] = defaultdict(list)
# 已完成的节点列表
_tasks_done_list: Dict[str, List[str]] = defaultdict(list)
# 任务结果预留
_tasks_result: Dict[str, Dict[str, str]] = defaultdict(dict)
# 任务总体状态
_tasks_status: Dict[str, str] = {}

TASK_STATUS_PROCESSING = "processing"
TASK_STATUS_COMPLETED = "completed"
TASK_STATUS_FAILED = "failed"

# 节点名称 → 中文展示名映射
_NODE_NAME_TO_CN: Dict[str, str] = {
    "upload_file": "上传文件",
    "entry": "检查文件",
    "pdf_to_md_node": "PDF转Markdown",
    "md_img_node": "Markdown图片处理",
    "document_split": "文档切分",
    "item_name_recognition": "主体名称识别",
    "bge_embedding": "向量生成",
    "import_milvus": "导入向量数据库",
    "knowledge_graph": "导入知识图谱",
    "__end__": "处理完成",
    # 查询流程节点
    "item_name_confirm": "确认问题产品",
    "multi_search": "多路搜索分发",
    "search_embedding": "向量检索",
    "search_embedding_hyde": "HyDE增强检索",
    "query_kg": "知识图谱查询",
    "web_search_mcp": "网络搜索",
    "join": "结果汇合",
    "rrf": "RRF融合排序",
    "rerank": "重排序精排",
    "answer_output": "生成答案",
}


def _to_cn(node_name: str) -> str:
    return _NODE_NAME_TO_CN.get(node_name, node_name)


def add_running_task(task_id: str, node_name: str) -> None:
    running = _tasks_running_list[task_id]
    if node_name not in running:
        running.append(node_name)


def remove_running_task(task_id: str, node_name: str) -> None:
    running = _tasks_running_list.get(task_id, [])
    if node_name in running:
        running.remove(node_name)


def add_done_task(task_id: str, node_name: str) -> None:
    if node_name in _tasks_running_list[task_id]:
        _tasks_running_list[task_id].remove(node_name)
    done = _tasks_done_list[task_id]
    if node_name not in done:
        done.append(node_name)


def get_running_task_list(task_id: str) -> List[str]:
    return [_to_cn(n) for n in _tasks_running_list.get(task_id, [])]


def get_done_task_list(task_id: str) -> List[str]:
    return [_to_cn(n) for n in _tasks_done_list.get(task_id, [])]


def get_task_status(task_id: str) -> str:
    return _tasks_status.get(task_id, "")


def update_task_status(task_id: str, status_name: str) -> None:
    _tasks_status[task_id] = status_name


def set_task_result(task_id: str, key: str, value: str) -> None:
    _tasks_result[task_id][key] = value


def get_task_result(task_id: str, key: str, default: str = "") -> str:
    return _tasks_result.get(task_id, {}).get(key, default)


def clear_task_progress(task_id: str) -> None:
    """只清除进度（running/done/result），不清除 status。"""
    _tasks_running_list.pop(task_id, None)
    _tasks_done_list.pop(task_id, None)
    _tasks_result.pop(task_id, None)


def clear_task(task_id: str) -> None:
    _tasks_running_list.pop(task_id, None)
    _tasks_done_list.pop(task_id, None)
    _tasks_status.pop(task_id, None)
    _tasks_result.pop(task_id, None)


# 导入任务保留原 UUID，查询域使用另行分配的 q_ 键。
@dataclass(slots=True)
class _QueryTask:
    session: "Session"
    owner: object | None
    comparison_claimed: bool = False


_queries: dict[str, _QueryTask] = {}
_in_flight = {}
_query_lock = RLock()
_expires = {}
_reaper = None
RETENTION_SECONDS = 300


def register_query(session, *, owner=None):
    from uuid import uuid4
    with _query_lock:
        if session.sid in _in_flight:
            return None
        task_id = "q_" + uuid4().hex
        _queries[task_id] = _QueryTask(session, owner)
        _in_flight[session.sid] = task_id
        _expires[task_id] = monotonic() + RETENTION_SECONDS
        try:
            _schedule_reaper()
        except Exception:
            del _in_flight[session.sid], _queries[task_id], _expires[task_id]
            raise
        return task_id


def discard_pending_query(task_id, queue):
    """仅由尚未启动工作线程的请求调用，按任务号和队列实例撤销占位。"""
    from knowledge.utils.sse_util import get_sse_queue, remove_sse_queue
    with _query_lock:
        session = query_session(task_id)
        if session and _in_flight.get(session.sid) == task_id:
            # 建队列也可能在登记后、返回实例之前失败。
            remove_sse_queue(task_id, queue if queue is not None else get_sse_queue(task_id))
            clear_task(task_id)
            del _in_flight[session.sid], _queries[task_id], _expires[task_id]


def release_query(task_id):
    with _query_lock:
        session = query_session(task_id)
        if session and _in_flight.get(session.sid) == task_id:
            del _in_flight[session.sid]
            _expires[task_id] = monotonic() + RETENTION_SECONDS


def query_session(task_id):
    task = _queries.get(task_id)
    return task.session if task else None


def owned_query_session(task_id, owner):
    """对外查询必须匹配任务所属应用。流结束后结果仍受同一归属保护。"""
    task = _queries.get(task_id)
    return task.session if task and task.owner is owner else None


def check_comparison(task_id, owner, *, claim=False):
    """只允许专属同步宿主在登记期内领取一次，随原任务一同回收。"""
    with _query_lock:
        task = _queries.get(task_id)
        if (not task or owner is None or task.owner is not owner
                or _in_flight.get(task.session.sid) != task_id
                or _tasks_status.get(task_id) != TASK_STATUS_PROCESSING
                or task.comparison_claimed == claim):
            raise ValueError("inactive_comparison")
        if claim:
            task.comparison_claimed = True


def session_guard(state):
    """仅 API 任务带有服务端登记的会话。直接节点自测沿用原调用方式。"""
    from contextlib import nullcontext
    task_id = state.get("task_id", "")
    session = query_session(task_id)
    if session:
        if state.get("session_id") != session.scope:
            raise RuntimeError("invalid_scope")
        return session.guard()
    if task_id.startswith("q_"):
        raise RuntimeError("unknown_task")
    return nullcontext()


def _schedule_reaper():
    global _reaper
    if _reaper is None and _expires:
        timer = Timer(30, _on_timer)
        timer.daemon = True
        timer.start()
        _reaper = timer


def _on_timer():
    global _reaper
    with _query_lock:
        _reaper = None
        reap_queries()
        _schedule_reaper()


def reap_queries(now=None):
    from knowledge.utils.sse_util import get_sse_queue, remove_sse_queue
    now = monotonic() if now is None else now
    with _query_lock:
        for key, expiry in list(_expires.items()):
            if now < expiry:
                continue
            q = get_sse_queue(key)
            running = _in_flight.get(_queries[key].session.sid) == key
            if q is not None and (not running or not q.subscribed):
                remove_sse_queue(key, q)
            if not running:
                clear_task(key)
                del _queries[key], _expires[key]


def revoke_queues(session):
    from knowledge.utils.sse_util import get_sse_queue, remove_sse_queue
    with _query_lock:
        for key, task in _queries.items():
            if task.session == session:
                remove_sse_queue(key, get_sse_queue(key))


def finish_query(task_id, answer, error, outcome):
    """同一临界区写入本轮结果并结束进度。"""
    with _query_lock:
        _tasks_running_list.pop(task_id, None)
        # 工作台正文只随本次响应或专属 SSE 交付，不能先写入公共结果再清空。
        retain = getattr(query_session(task_id), "retain_answer", True)
        _tasks_result[task_id] = dict(answer=answer if retain else "", error=error, outcome=outcome)
        _tasks_status[task_id] = TASK_STATUS_FAILED if error else TASK_STATUS_COMPLETED
        return {**_tasks_result[task_id], "answer": answer, "status": _tasks_status[task_id],
                "done_list": get_done_task_list(task_id), "running_list": []}


def query_progress(task_id):
    with _query_lock:
        return {"status": get_task_status(task_id), "done_list": get_done_task_list(task_id),
                "running_list": get_running_task_list(task_id),
                "answer": get_task_result(task_id, "answer"), "error": get_task_result(task_id, "error")}
