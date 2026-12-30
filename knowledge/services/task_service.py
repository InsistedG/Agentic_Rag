"""任务服务"""

from knowledge.utils.task_utils import (
    TASK_STATUS_COMPLETED,
    TASK_STATUS_FAILED,
    add_running_task,
    add_done_task,
    update_task_status,
    get_task_status,
    get_running_task_list,
    get_done_task_list,
)


IMPORT_FAILURE_MESSAGE = "导入失败，请先核对入库情况，避免重复导入"


class TaskService:
    """任务状态管理服务"""

    def mark_node_running(self, task_id: str, node_name: str) -> None:
        add_running_task(task_id, node_name)

    def mark_node_done(self, task_id: str, node_name: str) -> None:
        add_done_task(task_id, node_name)

    def update_task_status(self, task_id: str, status: str) -> None:
        update_task_status(task_id, status)

    def get_task_info(self, task_id: str, *, query: bool = False) -> dict:
        from knowledge.utils.task_utils import query_progress
        if query:
            return query_progress(task_id)

        # UUID 导入任务只按本次读到的状态投影，旧结果中的异常和答案一律不对外返回。
        status = get_task_status(task_id)
        terminal = status in (TASK_STATUS_COMPLETED, TASK_STATUS_FAILED)
        return {
            "status": status,
            "done_list": get_done_task_list(task_id),
            "running_list": [] if terminal else get_running_task_list(task_id),
            "answer": "",
            "error": IMPORT_FAILURE_MESSAGE if status == TASK_STATUS_FAILED else "",
        }
