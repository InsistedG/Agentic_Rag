## 1. PRD-001 B1 / SPEC-149

路径相对 knowledge。每项先在 test/recovery/test_live_runs.py 及对应检查复现，最后联跑。既有原文与普通路径保持。

- [x] 1.1 TASK-553 [SC-483 / TEST-483] processor/query_process/recovery/live_store.py，独立任务库与版本快照。
- [x] 1.2 TASK-554 [SC-484 / TEST-484] processor/query_process/recovery/live_graph.py，接入受控 LangGraph SQLite Saver 与密文状态。
- [x] 1.3 TASK-555 [SC-485 / TEST-485] services/live_agent.py、services/live_steps.py，复用 Phase 8 规划和并行调度。
- [x] 1.4 TASK-556 [SC-486 / TEST-486] processor/query_process/agent/controller.py、services/live_steps.py，接续分级补查与发布。
- [x] 1.5 TASK-557 [SC-487 / TEST-487] services/live_runs.py、processor/query_process/memory/profile_memory.py，完成待办及版本收据。
- [x] 1.6 TASK-558 [SC-488 / TEST-488] api/live_runs.py、api/live_manual.py，独立任务接口及共用宿主锁。
- [x] 1.7 TASK-559 [SC-489 / TEST-489] services/live_runs.py、services/live_health.py、api/live_runs.py、api/live_manual.py、../start-deepseek-preview.ps1，诊断与启动回退。
- [x] 1.8 TASK-560 [SC-490 / TEST-490] front/live_manual.html，页面与浏览器走查。
- [x] 1.9 TASK-561 [SC-491 / TEST-491] test/recovery/test_live_runs.py、test/recovery/requirements-live.txt、test/live_phase9_probe.py、../docs/evaluations/phase-9-recovery.md、../docs/reviews/phase-9-end.md、../docs/STATUS.md，插件与全量回归。
