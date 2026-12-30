## 1. 实施及验证

- [x] 1.1 TASK-463 [SC-413 / TEST-413] knowledge/api/query_access.py、knowledge/api/session_workbench.py、knowledge/test/query/test_catalog_session_expiry.py。剩余期限、非续期读取和授权失效边界。
- [x] 1.2 TASK-464 [SC-414 / TEST-414] 同三文件。惰性到期、作用域回收、活跃会话和旧队列隔离。
- [x] 1.3 TASK-465 [SC-415 / TEST-415] 同三文件、docs/evaluations/phase-7.88-session-expiry.md。回收失败与重试、并发锁、标识重用、容量和旧工作台回归。
- [x] 1.4 TASK-466 [SC-413 / TEST-413, SC-414 / TEST-414, SC-415 / TEST-415] docs/README.md、docs/STATUS.md、受托验收及本机空仓复核。
