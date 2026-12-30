## 1. 实施及验证

- [x] 1.1 TASK-453 [SC-405 / TEST-405] knowledge/services/agent_query_service.py、knowledge/test/query/test_catalog_session_query.py。锁定旧入口，提取运行、目录解析与服务组装，单轮仍不读记忆。
- [x] 1.2 TASK-454 [SC-406 / TEST-406] knowledge/services/session_query_service.py、knowledge/test/query/test_catalog_session_query.py。实例独享内存、任务来源绑定、会话隔离、失效和重放。
- [x] 1.3 TASK-455 [SC-407 / TEST-407] 同两份文件及 knowledge/processor/query_process/memory/dialog.py。目录内完整问法及单一待补、端口排列、口语更正与跨接法拒绝，复用原有多轮决策和遗忘。
- [x] 1.4 TASK-456 [SC-408 / TEST-408] 同一测试和 docs/evaluations/phase-7.86-catalog-session.md。双频八题单轮多轮比较、证据回源、重新检索、错误及失效保护。
- [x] 1.5 TASK-457 [SC-405 / TEST-405, SC-406 / TEST-406, SC-407 / TEST-407, SC-408 / TEST-408] docs/README.md、docs/STATUS.md、受托验收及本机归档核验。
