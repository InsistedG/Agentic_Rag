## 1. 实施及验证

- [x] 1.1 TASK-347 [SC-325 / TEST-325] 在 knowledge/test/query/bge_milvus_store.py、test_bge_milvus_store.py 验证隔离生命周期、建表、写回执及读回清单。
- [x] 1.2 TASK-348 [SC-326 / TEST-326] 同目录 bge_milvus_index.py、test_bge_milvus_index.py 实现真实 SDK 请求与回包边界。可在 bge_replay.py 提取已有请求校验，保持原评分方式。
- [x] 1.3 TASK-349 [SC-327 / TEST-327] 同目录 bge_milvus_probe.py、test_bge_milvus_probe.py 验证五题、两种传输与异常处理，运行真实权重和真实 Lite。
- [x] 1.4 TASK-350 [SC-325 / TEST-325, SC-326 / TEST-326, SC-327 / TEST-327] 双目录回归，更新 docs/README.md、docs/STATUS.md、docs/architecture/local-agent-runtime.md、docs/engineering/agent-checks.md、两份阶段记录和正式规格。归档后独立还原 7.59 与 7.60 本机版本。
