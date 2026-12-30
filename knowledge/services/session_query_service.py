"""显式装配的同步会话候选，独享进程内记忆，不注册 HTTP 路由。"""
from threading import Lock
from time import time

from knowledge.processor.query_process.agent.routing import display_parts
from knowledge.processor.query_process.exceptions import QueryProcessError
from knowledge.processor.query_process.memory.contracts import Access, Source, Target
from knowledge.processor.query_process.memory.dialog import Dialog
from knowledge.processor.query_process.memory.manager import MemoryManager
from knowledge.processor.query_process.memory.provider import LocalProvider
from knowledge.utils import task_utils as tasks

from .agent_query_service import AgentQueryService


class SessionQueryService:
    def __init__(self, query: AgentQueryService, *, clock=time):
        if type(query) is not AgentQueryService or not callable(clock):
            raise ValueError("invalid_session_resources")
        self._lock = Lock()
        self._runs = set()
        self._closed = False
        self._query = query
        self._memory = MemoryManager(LocalProvider(), clock=clock)

    def close(self):
        with self._lock:
            self._closed = True
            for run in self._runs:
                run.cancelled.set()
        self._memory.provider.close()

    def _display_target(self, intent):
        """目录解析后才绑定角色。多缺项、不在目录中的排列都不建立目标。"""
        parts = display_parts(intent.question)
        if not parts or intent.failed:
            return None
        items, resolution, rate = parts
        host, dock, left, right = items
        common = dict(host=host, left=left, right=right)
        layouts = self._query.catalog.layouts
        if dock == "扩展坞":
            if (resolution and rate and intent.missing == ("扩展坞型号",)
                    and any((h, l, r) == (host, left, right) for h, _, l, r in layouts)):
                return Target(kind="pending", mode=f"{resolution}p {rate}Hz", **common)
        elif items in layouts:
            if resolution and rate and intent.goals and intent.items == items:
                return Target(kind="setup", item=dock, mode=f"{resolution}p {rate}Hz", **common)
            if resolution and not rate and intent.missing == ("刷新率",):
                return Target(kind="pending_mode", item=dock, mode=f"{resolution}p", **common)
            if rate and not resolution and intent.missing == ("目标分辨率",):
                return Target(kind="pending_mode", item=dock, mode=f"{rate}Hz", **common)
        return None

    def respond(self, state, *, collect_origins=False):
        if type(state) is not dict or state.get("is_stream") is not False:
            raise ValueError("invalid_session_request")
        return self._respond(state, owner=self, collect_origins=collect_origins)

    def _respond(self, state, *, owner, collect_origins):
        if type(state) is not dict:
            raise ValueError("invalid_session_request")
        state = state.copy()
        task = state.get("task_id")
        if owner is None or type(task) is not str or tasks.owned_query_session(task, owner) is None:
            raise ValueError("invalid_session_task")
        run = self._query._begin(state)
        with self._lock:
            if self._closed:
                raise ValueError("session_closed")
            self._runs.add(run)
        try:
            progress = self._query._progress(run, state["is_stream"]) if owner is not self else None
            reply = self._turn(run, state["original_query"], collect_origins, progress)
            if progress:
                progress(None)
            run.check()
            with self._lock:
                if self._closed:
                    raise ValueError("session_closed")
                return reply
        except QueryProcessError:
            # 节点会包装执行错误。先核对撤销与关闭，再传播普通节点故障。
            run.check()
            raise
        finally:
            with self._lock:
                self._runs.discard(run)

    def _turn(self, run, question, collect_origins, progress):
        task = run.authority.task_id
        service = self._query._decision(run, progress=progress, collect_origins=collect_origins)
        dialog = Dialog(self._memory, lambda text: self._query._resolve(run, text),
                        dock_options=(layout[1] for layout in self._query.catalog.layouts),
                        pending_target=self._display_target, strict_replies=True)
        # 只表示本次内部事件的两端，不伪造消息或写入外部历史。
        source = Source(user=task + ".user", assistant=task + ".assistant")
        return dialog.respond(Access(run.authority.session), source, question, service)
