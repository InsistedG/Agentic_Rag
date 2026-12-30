## 1. 实施及验证

- [x] 1.1 TASK-425 [SC-384 / TEST-384] knowledge/processor/query_process/agent/context.py 与 knowledge/test/query/test_context_byte_coverage.py。比较 128 组精确预算前后，固定全文和旧充足清单。
- [x] 1.2 TASK-426 [SC-385 / TEST-385] knowledge/test/query/test_context_byte_coverage.py。冲突两侧、独立反证、缺一字节、重复位置、卸载、有效期和顺序扰动。
- [x] 1.3 TASK-427 [SC-386 / TEST-386] knowledge/test/query/test_context_byte_delivery.py。候选图四目标交付与模拟写作，核对引文、实际消息与预算。
- [x] 1.4 TASK-428 [SC-384 / TEST-384, SC-385 / TEST-385, SC-386 / TEST-386] docs/evaluations/phase-7.79-context.md、docs/evaluations/README.md、docs/STATUS.md、验收与归档。双侧对照、回归与本机包恢复。
