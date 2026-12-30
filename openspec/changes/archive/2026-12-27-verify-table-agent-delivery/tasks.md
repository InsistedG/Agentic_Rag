## 1. 实施

- [x] 1.1 TASK-311 [SC-297 / TEST-297] 在 knowledge/test/query 的 test_table_bindings.py 先复现并发和错配，再扩展 bge_bindings.py。
- [x] 1.2 TASK-312 [SC-298 / TEST-298] 先写 test_table_terminal.py 对照同步和事件，再扩展 bge_terminal.py。
- [x] 1.3 TASK-313 [SC-299 / TEST-299] 先写 test_table_delivery.py 验证零引用、回执及各轮截断，再扩展 bge_delivery.py。
- [x] 1.4 TASK-314 [SC-300 / TEST-300] 先写 test_table_delivery_probe.py，再扩展 bge_probe.py。验证命令互斥、离线和实际模型。

## 2. 验收

- [x] 2.1 TASK-315 [SC-297 / TEST-297、SC-298 / TEST-298、SC-299 / TEST-299、SC-300 / TEST-300] 复核真实权重、原基线、双目录隔离回归和 OpenSpec。记录 docs/evaluations/phase-7.50-delivery.md、docs/reviews/phase-7.50-end.md、docs/README.md 和 docs/STATUS.md。
