"""显式装配的单轮候选。查询路由负责授权登记、终态提交与回收。"""
import re

from knowledge.processor.query_process.agent.catalog import B1Catalog, CATALOG_FALLBACK, DISPLAY_MISSING
from knowledge.processor.query_process.agent.routing import Intent, consistent_request, route
from knowledge.processor.query_process.agent.service import DecisionService
from knowledge.processor.query_process.agent.tools import (
    ActionScope, ToolRun, copy_manual_versions, validate_action_scope,
)
from knowledge.processor.query_process.base import BaseNode
from knowledge.processor.query_process.retrieval.registry import Registry
from knowledge.utils import task_utils as tasks


_PROGRESS = frozenset({
    "路径与取证", "核对必要条件", "定向补查 1", "定向补查 2", "复核条件 1", "复核条件 2",
    "重排剩余任务", "整理可见证据", "核验陈述和来源", "答案已核验", "保守退出",
})


def _within_catalog(catalog, intent):
    """口径须与服务端目录一致，防止解析异常将任意文本作为缺项交付。"""
    if intent.failed or not consistent_request(intent):
        return False
    if not intent.goals:
        if intent.entities or intent.conditions:
            return False
        if not intent.missing:
            return route(intent).path == "direct"
        return (intent.missing == (CATALOG_FALLBACK,)
                or intent.missing == tuple(x for x in DISPLAY_MISSING if x in intent.missing))
    if intent.missing or any(e.status != "confirmed" or not e.name or e.options for e in intent.entities):
        return False
    if tuple(g.item for g in intent.goals) != intent.items:
        return False
    if intent.conditions:
        return intent.items in catalog.layouts
    return all(item in catalog.interfaces for item in intent.items)


class AgentQueryService:
    """每个应用绑定一个目录版本。客户端由服务端部署，不能从请求中指定。"""

    def __init__(self, *, catalog: B1Catalog, registry: Registry, snapshot: str, planner,
                 manual_versions: dict[str, str] | None = None, allowed_actions: ActionScope | None = None,
                 filter_display_modes: bool = False, read_mode_paragraphs: bool = False,
                 reuse_single_step: bool = False):
        if (type(catalog) is not B1Catalog or type(registry) is not Registry or type(filter_display_modes) is not bool
                or type(read_mode_paragraphs) is not bool or type(reuse_single_step) is not bool
                or type(snapshot) is not str or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,128}", snapshot)
                or not callable(getattr(planner, "invoke", None))):
            raise ValueError("invalid_agent_resources")
        versions = copy_manual_versions(manual_versions)
        allowed = set(catalog.interfaces).union(*catalog.layouts)
        if not versions.keys() <= allowed:
            raise ValueError("invalid_manual_versions")
        validate_action_scope(allowed_actions, items=allowed)
        self._filter_display_modes = filter_display_modes
        self._read_mode_paragraphs = read_mode_paragraphs
        self._reuse_single_step = reuse_single_step
        self._allowed_actions = allowed_actions
        self._manual_versions = versions
        self._catalog = catalog
        self._registry = Registry(registry.config)
        self._snapshot = snapshot
        self._planner = planner

    @property
    def reuse_single_step(self) -> bool:
        """页面的合法进度序列必须与该实例的执行策略一致。"""
        return self._reuse_single_step

    @property
    def catalog(self) -> B1Catalog:
        """宿主可核对待公开的冻结目录，查询仍使用构造时绑定的实例。"""
        return self._catalog

    def _begin(self, state):
        if (type(state) is not dict or state.keys() != {"original_query", "session_id", "task_id", "is_stream"}
                or type(state["is_stream"]) is not bool or type(state["task_id"]) is not str
                or type(state["session_id"]) is not str or type(state["original_query"]) is not str
                or not state["original_query"].strip() or len(state["original_query"]) > 2000):
            raise ValueError("invalid_query_state")
        task = state["task_id"]
        if tasks.get_task_status(task) != tasks.TASK_STATUS_PROCESSING:
            raise ValueError("inactive_query")
        run = ToolRun(self._registry, session=tasks.query_session(task), task_id=task,
                      snapshot=self._snapshot, manual_versions=self._manual_versions,
                      allowed_actions=self._allowed_actions)
        run.authority.check_scope(state)
        return run

    def _resolve(self, run, question):
        resolved = run.call(self._catalog.resolve, question)
        if type(resolved) is not Intent or resolved.question != question:
            raise ValueError("invalid_resolution")
        try:
            intent = Intent.model_validate(resolved.model_dump(warnings="error"))
        except Exception:
            raise ValueError("invalid_resolution") from None
        if not _within_catalog(self._catalog, intent):
            raise ValueError("invalid_resolution")

        return intent

    def _decision(self, run, *, progress=None, collect_origins=False, budget=None, rounds=2):
        return DecisionService(run, self._planner, progress=progress, collect_origins=collect_origins,
                               budget=budget, rounds=rounds,
                               filter_display_modes=self._filter_display_modes,
                               read_mode_paragraphs=self._read_mode_paragraphs,
                               reuse_single_step=self._reuse_single_step)

    @staticmethod
    def _progress(run, is_stream):
        task = run.authority.task_id
        current = None

        def progress(label):
            nonlocal current
            run.check()
            if label is not None and label not in _PROGRESS:
                raise ValueError("invalid_progress")
            if current:
                tasks.add_done_task(task, current)
            current = label
            if label:
                tasks.add_running_task(task, label)
            if is_stream:
                BaseNode._push_progress(task)

        return progress

    def stream(self, state, *, collect_origins=False):
        run = self._begin(state)
        intent = self._resolve(run, state["original_query"])
        progress = self._progress(run, state["is_stream"])

        # 仅进度回调可在核验前发送。路由沿用 answer_output 识别唯一交付。
        service = self._decision(run, progress=progress, collect_origins=collect_origins)
        result = service.respond(intent)
        progress(None)
        run.check()
        output = {"answer": result.text, "outcome": result.code}
        if collect_origins is True and result.citation_origins:
            output["citation_origins"] = result.citation_origins
        yield {"answer_output": output}
