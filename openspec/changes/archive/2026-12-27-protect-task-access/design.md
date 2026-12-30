# 任务交付的归属和有效期

## Context

单轮候选的 SSE 队列已有实例归属，但主站状态端点仍按同一主体返回其他实例的答案。响应发送中断可能让会话一直忙。SQLite 清理回滚、检查点到期和补偿异常也会改变调用方能看到的终态。

## Goals / Non-Goals

仅覆盖服务端和隔离测试，沿用接口与已批准的默认图。同步、SSE 和恢复页预期保持已有成功行为。使用合成身份、本地临时库、真实插件和 ASGI 故障注入，上一轮基础 4133、插件 366。无模型、检索、页面协议、依赖或数据迁移变更。若出现错交付，停用受影响候选，回退本次文件差异并保留失败证据。

## Decisions

在查询、状态和恢复路径共同保护任务归属与有效期。响应未交接时撤销占位，已完成结果只在归属和收据有效时返回。

### TASK-204 查询状态归属

knowledge/api/{query_router,query_access,import_file_router}.py、knowledge/utils/task_utils.py、knowledge/test/query/test_task_owner.py。服务端绑定任务归属直到回收，拒绝错实例、错主体和旧代次，原默认域与 UUID 导入兼容。

### TASK-205 提交未交接

knowledge/api/query_router.py、knowledge/utils/{task_utils,sse_util}.py、knowledge/test/query/test_task_dispatch.py。释放未交接的本次任务和队列，下一次可提交。不释放真正执行中的任务，不重跑。

### TASK-206 清理回滚

knowledge/processor/query_process/recovery/store.py、knowledge/test/query/test_store_expiry.py。已确认时间单独持久化。旧任务仍不可读，批量删除全回滚，未到期任务可用，损坏的时间记录不得重建。

### TASK-207 持久图时间

knowledge/processor/query_process/recovery/checkpoint.py、knowledge/test/query/{test_recovery_checkpoint,test_checkpoint_expiry}.py、knowledge/test/recovery/{test_sqlite,test_sqlite_expiry}.py。真实 Saver 的读、写和挂起写入均拒绝过期。重新打开后旧租约仍不可用，整批不留半行，独立接管仍按原协议。

### TASK-208 完成后补偿失败

knowledge/processor/query_process/recovery/manager.py、knowledge/test/query/test_effect_delivery.py。重新核对当前授权和同一租约的完成收据，确认后仍可返回结果和运行号，保持补偿幂等；撤销、到期和错配拒绝交付。

## Risks / Trade-offs

归属不能依赖可能先被销毁的队列。用进程内对象标识显式应用，原默认域兼容。

按任务标识检查，避免依赖固定超时释放仍运行任务。

维护时间的独立短事务有锁开销。重新取锁后复核，数据库本身不可写时停止交付。

保留写入时的数据库约束。插件夹具显式建时间表。以授权和失败处理完成为边界，不承诺断电后修复损坏介质。

保留待办，依赖原版本与幂等标识。跨库写入不承诺原子提交。
