## 1. 实施及验证

- [x] 1.1 TASK-364 [SC-338 / TEST-338] knowledge/test/query/bge_modes.py、test_bge_modes.py、bge_terminal.py。锁定新增四题条件、逐题引文和两种传输的精确核验，不动原语料与金标。
- [x] 1.2 TASK-365 [SC-339 / TEST-339] 同目录 bge_probe.py、bge_live_index.py、bge_milvus_index.py、test_bge_mode_index.py。按显式模式支持 17 个预编码目标与混合查询，既有十个查询保持不变。
- [x] 1.3 TASK-366 [SC-340 / TEST-340] 同目录 bge_live_runtime.py、bge_live_preview.py、test_bge_mode_runtime.py。隔离九题宿主和完整条件的重排核对，禁止条件串用和越界查询。
- [x] 1.4 TASK-367 [SC-341 / TEST-341] 同目录 bge_milvus_probe.py、test_bge_mode_delivery.py。命令和两种传输九题核对、故障、交替复验与真实 Lite 实测。
- [x] 1.5 TASK-368 [SC-338 / TEST-338, SC-339 / TEST-339, SC-340 / TEST-340, SC-341 / TEST-341] 双目录验收，更新 docs/README.md、docs/STATUS.md、docs/engineering/agent-checks.md、docs/evaluations/phase-7.64-modes.md、审查与规格。
