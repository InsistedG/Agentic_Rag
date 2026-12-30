## 1. 实施及验证

- [x] 1.1 TASK-458 [SC-409 / TEST-409] knowledge/api/session_workbench.py、knowledge/test/query/test_catalog_session_http.py。显式独立工厂、同源身份、设备版本与焦点、同步问答、生命周期及禁用路径。
- [x] 1.2 TASK-459 [SC-410 / TEST-410] knowledge/services/session_query_service.py、knowledge/services/agent_query_service.py、knowledge/api/session_workbench.py、knowledge/api/query_router.py、同一测试。受信实例登记、复用安全进度、来源双开关与 SSE 回执，原同步调用不允许开启流式。
- [x] 1.3 TASK-460 [SC-411 / TEST-411] 同一宿主和测试。延后订阅时复核设备版本、期限、授权和队列，拒绝迟到结果，隔离应用故障。
- [x] 1.4 TASK-461 [SC-412 / TEST-412] 同一测试、docs/evaluations/phase-7.87-session-http.md。八题同步和流式配对、口语更正及撤回、旧工作台和原查询回归。
- [x] 1.5 TASK-462 [SC-409 / TEST-409, SC-410 / TEST-410, SC-411 / TEST-411, SC-412 / TEST-412] docs/README.md、docs/STATUS.md、受托验收和本机恢复复核。
