## 1. 实施及验证

- [x] 1.1 TASK-516 [SC-453 / TEST-453] knowledge/test/query/test_universal_manual_heading.py、knowledge/processor/query_process/agent/grading.py。先复现四角色及截断异议，再按受信标题核对全称说明。
- [x] 1.2 TASK-517 [SC-454 / TEST-454] 同专项与评分器。校验来源、标题、例外、相邻段落与完整引用边界，覆盖两档开关和原片坐标。
- [x] 1.3 TASK-518 [SC-455 / TEST-455] knowledge/test/query/test_universal_manual_delivery.py。实际切片、目录取证、同步与 SSE、当前设备及重问。独立反证与对照组。
- [x] 1.4 TASK-519 [SC-453 / TEST-453, SC-454 / TEST-454, SC-455 / TEST-455] docs/README.md、docs/STATUS.md、docs/evaluations/README.md、docs/evaluations/phase-7.101-manual-scope.md、阶段验收和空仓重放。
