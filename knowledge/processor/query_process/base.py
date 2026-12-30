"""查询流程节点基类

定义统一的节点接口规范，提供通用功能。
"""

from abc import ABC, abstractmethod
from typing import TypeVar, Optional
import logging
from langsmith import tracing_context
import time
from concurrent.futures import ThreadPoolExecutor
from threading import BoundedSemaphore
from copy import copy
from dataclasses import replace
from types import SimpleNamespace

from knowledge.processor.query_process.config import QueryConfig, get_config
from knowledge.processor.query_process.exceptions import QueryProcessError
from knowledge.utils.sse_util import push_sse_event
from knowledge.utils.task_utils import add_running_task, add_done_task, get_done_task_list, get_running_task_list, \
    get_task_status, remove_running_task

_BRANCHES = {
    "search_embedding": ("embedding", "embedding_chunks"),
    "search_embedding_hyde": ("hyde", "hyde_embedding_chunks"),
    "query_kg": ("kg", "kg_chunks"),
    "web_search_mcp": ("web", "web_search_docs"),
}
# 同步 SDK 超时后仍可能运行。只在工作线程真正结束时归还配额。
_workers = ThreadPoolExecutor(max_workers=12, thread_name_prefix="retrieval")
_slots = BoundedSemaphore(12)

T = TypeVar("T")  # 泛型状态类型


class DispatchFailure(RuntimeError):
    """只暴露受控原因，调用方不记录底层错误正文。"""


def bounded_call(operation, deadline, clock=time.monotonic, *, wait_for_slot=False):
    """复用唯一的进程工作池。已提交的槽位仅由 Future 完成回调释放。"""
    remaining = deadline - clock()
    if remaining <= 0:
        raise TimeoutError
    slots = _slots
    # 只有候选动作允许短暂等待。等待计入原时限，不增加池容量或排队提交。
    acquired = (slots.acquire(timeout=min(.1, remaining)) if wait_for_slot
                else slots.acquire(blocking=False))
    if not acquired:
        if wait_for_slot and clock() >= deadline:
            raise TimeoutError
        raise DispatchFailure("capacity")
    if wait_for_slot and clock() >= deadline:
        slots.release()
        raise TimeoutError

    def call():
        from knowledge.tools.milvus_utils import query_clock, query_deadline
        clock_token = query_clock.set(clock)
        token = query_deadline.set(deadline)
        try:
            with tracing_context(enabled=False):
                return operation()
        finally:
            query_deadline.reset(token)
            query_clock.reset(clock_token)

    try:
        future = _workers.submit(call)
    except Exception:
        slots.release()
        raise DispatchFailure("submit_failed") from None
    future.add_done_callback(lambda _: slots.release())
    result = future.result(timeout=max(0., deadline - clock()))
    if clock() >= deadline:
        raise TimeoutError
    return result


class BaseNode(ABC):
    """查询流程节点基类。

    所有节点类都应继承此基类，实现 process 方法。
    基类提供统一的日志、任务追踪和错误处理。

    Attributes:
        name: 节点名称，子类应覆盖。
        config: 配置对象。
        logger: 日志记录器。

    Example:
        >>> class MyNode(BaseNode):
        ...     name = "my_node"
        ...
        ...     def process(self, state):
        ...         # 实现具体逻辑
        ...         return state
        ...
        >>> # 作为 LangGraph 节点使用
        >>> node = MyNode()
        >>> workflow.add_node("my_node", node)
    """

    name: str = "base_node"

    def __init__(self, config: Optional[QueryConfig] = None):
        """初始化节点。

        Args:
            config: 配置对象，默认使用全局配置。
        """
        self.config = config or get_config()
        self.tool_budget = None
        self.guarded_tool = False
        self.logger = logging.getLogger(f"query.{self.name}")

    def check_client(self):
        """独立节点沿用原流程。受控候选仅在本次节点副本上绑定动作检查。"""

    def tool_llm(self, **options):
        if self.guarded_tool or self.tool_budget is not None:
            # 受控调用待实际预留后再复制客户端，使用执行器时钟。
            from knowledge.tools.llm_utils import get_llm_client
            return get_llm_client(**options)
        return query_llm(**options)

    def invoke_tool_model(self, client, prompt):
        remaining = self.check_client()
        if self.tool_budget is not None:
            try:
                self.tool_budget.reserve_tool(prompt)
            except ValueError as exc:
                if str(exc) == "model_budget_exhausted":
                    raise DispatchFailure("budget") from None
                raise
            remaining = self.check_client()
        if self.guarded_tool or self.tool_budget is not None:
            from .agent.model import bounded_chat
            client = bounded_chat(client, remaining, self.check_client,
                                  output_tokens=2048, budget=self.tool_budget)
            self.check_client()
        response = client.invoke(prompt)
        self.check_client()
        if self.guarded_tool or self.tool_budget is not None:
            from .agent.model import final_text
            # 下游只读取这次验过的正文，避免再次访问客户端的动态属性。
            body = final_text(response, limit=2048, allow_legacy=True)
            return SimpleNamespace(content=body)
        return response

    def __call__(self, state: T) -> T:
        """节点执行入口。

        LangGraph 调用节点时会调用此方法。
        提供统一的日志输出、任务追踪和异常处理。

        Args:
            state: 图状态字典。

        Returns:
            更新后的状态字典。

        Raises:
            QueryProcessError: 节点执行失败时抛出。
        """

        task_id = state.get("task_id", "")
        is_stream = state.get("is_stream", False)

        try:
            self.logger.info(f"--- {self.name} 开始 ---")
            if task_id:
                add_running_task(task_id, self.name)
                if is_stream:
                    self._push_progress(task_id)

            node = self
            retrieval = getattr(self, "retrieval", None)
            if retrieval is None and state.get("evaluation") and state.get("eval_overrides"):
                node = copy(self)
                node.config = replace(self.config, **state["eval_overrides"])
            if retrieval is not None:
                result = retrieval.process(node, state)
            elif self.name in _BRANCHES:
                result = node._bounded_search(state)
            else:
                result = node.process(state)
            if self.name in _BRANCHES:
                branch = _BRANCHES[self.name][0]
                if result[branch + "_status"]["status"] in ("timeout", "error"):
                    if task_id:
                        remove_running_task(task_id, self.name)
                    return result
            self.logger.info(f"--- {self.name} 完成 ---")
            if task_id:
                add_done_task(task_id, self.name)
                if is_stream:
                    self._push_progress(task_id)

            return result
        except Exception:
            if task_id:
                remove_running_task(task_id, self.name)
            self.logger.error("节点执行失败 node=%s", self.name)
            raise QueryProcessError(message="node_failed", node_name=self.name) from None

    def _bounded_search(self, state):
        source, output = _BRANCHES[self.name]
        started = time.monotonic()
        limit = getattr(self.config, source + "_timeout_s")
        deadline = min(started + limit, state.get("retrieval_deadline", started + limit))

        result = {}
        try:
            result = bounded_call(lambda: self.process(dict(state)), deadline, time.monotonic)
            status = result.pop("_status", None) or ("ok" if result.get(output) else "empty")
        except DispatchFailure as exc:
            status = 'timeout' if str(exc) == 'capacity' else 'error'
        except TimeoutError:
            status = "timeout"
        except Exception:
            status = "error"
        detail = {"status": status, "elapsed_ms": round((time.monotonic() - started) * 1000, 3)}
        reason = result.pop("_reason", None)
        if reason:
            detail["reason"] = reason
        result[source + "_status"] = detail
        return result

    @staticmethod
    def _push_progress(task_id: str):
        push_sse_event(task_id, "progress", {
            "status": get_task_status(task_id),
            "done_list": get_done_task_list(task_id),
            "running_list": get_running_task_list(task_id),
        })

    @abstractmethod
    def process(self, state: T) -> T:
        """节点核心处理逻辑。

        子类必须实现此方法。

        Args:
            state: 图状态字典。

        Returns:
            更新后的状态字典。
        """
        pass

    def log_step(self, step_name: str, message: str = ""):
        """记录步骤日志。

        Args:
            step_name: 步骤名称。
            message: 附加信息。
        """
        log_msg = f"[{step_name}]"
        if message:
            log_msg += f" {message}"
        self.logger.info(log_msg)


def setup_logging(level: int = logging.INFO):
    """配置查询流程日志。

    Args:
        level: 日志级别，默认 INFO。
    """
    logging.basicConfig(
        level=level,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )


def _safe_client_event(record):
    """收紧共享进程中可能暴露连接串、请求体和模型路径的客户端日志。"""
    if record.name == "uvicorn.access":
        args = record.args
        if isinstance(args, tuple) and len(args) == 5:
            if not str(args[2]).startswith(("/query", "/history/", "/stream/", "/status/q_")):
                return True
            record.args = (args[0], args[1], "/query/[private]", args[3], args[4])
            return True
    record.msg = "client_event"
    record.args = ()
    record.exc_info = record.exc_text = record.stack_info = None
    return True


for _name in (
    "uvicorn.access", "import.neo4j", "import.embedding", "httpx", "httpcore.connection",
    "httpcore.http11", "httpcore.http2", "openai._base_client", "pymongo.command",
    "pymongo.serverSelection", "pymongo.connection", "pymongo.topology", "pymilvus",
    "neo4j.io", "neo4j.pool", "mcp.client.streamable_http", "openai.agents",
    "openai.agents.tracing", "ragas.executor", "ragas.llms.base",
):
    logging.getLogger(_name).addFilter(_safe_client_event)


def query_llm(*args, **kwargs):
    """在查询侧关闭 SDK 隐式重试，保留导入侧缓存及连接池配置。"""
    from knowledge.tools.llm_utils import get_llm_client
    from knowledge.tools.milvus_utils import query_deadline

    shared = get_llm_client(*args, **kwargs)
    if not hasattr(shared, "root_client"):
        return shared
    deadline = query_deadline.get()
    timeout = 60 if deadline is None else deadline - time.monotonic()
    if timeout <= 0:
        raise TimeoutError
    client = shared.root_client.with_options(max_retries=0, timeout=timeout)
    return shared.model_copy(update={"root_client": client, "client": client.chat.completions,
                                     "max_retries": 0, "request_timeout": timeout})
