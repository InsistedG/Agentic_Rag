## 1. 实施及验证

- [x] 1.1 TASK-381 [SC-351 / TEST-351] knowledge/services/agent_query_service.py、knowledge/processor/query_process/agent/service.py、knowledge/test/query/test_display_scope_service.py。显式装配、默认行为和越权参数。
- [x] 1.2 TASK-382 [SC-352 / TEST-352] knowledge/test/query 下 bge_probe.py、bge_live_index.py、bge_milvus_index.py、bge_distractors.py、test_scoped_delivery.py。独立预编码、临时库与检索绑定。
- [x] 1.3 TASK-383 [SC-353 / TEST-353] 同目录 bge_live_preview.py、bge_live_runtime.py、bge_milvus_probe.py、test_scoped_delivery.py。宿主和命令，跨轮重排审计、异常、同步、SSE、同会话交替及实机。
- [x] 1.4 TASK-384 [SC-351 / TEST-351, SC-352 / TEST-352, SC-353 / TEST-353] 更新 docs/evaluations/phase-7.68-scoped-delivery.md、docs/engineering/agent-checks.md、docs/README.md、docs/STATUS.md、审批和正式规格。双目录验收与独立恢复。
