## 1. 实施及验证

- [x] 1.1 TASK-441 [SC-396 / TEST-396] knowledge/test/query/mem0_history_probe.py 和 test_mem0_history_probe.py。隔离入口、版本校验和外联禁用，不在基础套件中导入 SDK。
- [x] 1.2 TASK-442 [SC-397 / TEST-397] 同两份文件。两组受控写入、更新、单条删除和重开。精确检查目标和两个隔离对照，覆盖异常与不可比较的运行。
- [x] 1.3 TASK-443 [SC-398 / TEST-398] 同两份文件。合成标记的临时文件检查、报告完整性与保守准入。实测两次。
- [x] 1.4 TASK-444 [SC-396 / TEST-396, SC-397 / TEST-397, SC-398 / TEST-398] docs/evaluations/phase-7.83-mem0-history.md、docs/README.md、docs/STATUS.md、启动验收及归档。
