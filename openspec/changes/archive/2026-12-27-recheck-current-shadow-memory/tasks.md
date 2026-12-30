## 1. 实施及验证

- [x] 1.1 TASK-437 [SC-393 / TEST-393] knowledge/processor/query_process/memory/shadow.py 和 knowledge/test/query/test_current_shadow.py。受信会话范围、前后本地快照、稳定与变更状态。
- [x] 1.2 TASK-438 [SC-394 / TEST-394] knowledge/test/query/test_current_shadow.py，必要时修正 shadow.py。跨线程并发、时间边界、代次失效、非法输入、失败与信息最小化。
- [x] 1.3 TASK-439 [SC-395 / TEST-395] knowledge/test/query/test_current_shadow_dialog.py。用真实 Dialog 和 MemoryManager 对更正、复查、忘记和切题做影子对照。独立于旧基准，保留固定快照接口。
- [x] 1.4 TASK-440 [SC-393 / TEST-393, SC-394 / TEST-394, SC-395 / TEST-395] docs/evaluations/phase-7.82-current-shadow.md、docs/README.md、docs/STATUS.md、受托记录及归档。
