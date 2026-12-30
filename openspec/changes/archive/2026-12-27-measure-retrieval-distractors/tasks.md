## 1. 实施及验证

- [x] 1.1 TASK-373 [SC-345 / TEST-345] knowledge/test/query/bge_distractors.py、bge_probe.py、test_bge_distractors.py。固定 135 片、16 个唯一首轮目标和隔离编码。
- [x] 1.2 TASK-374 [SC-346 / TEST-346] 同目录 bge_milvus_store.py、bge_milvus_index.py、bge_replay.py、bge_distractors.py、test_bge_distractors.py。新库读回、真实 SDK 前十、原图排序和错误拒绝。
- [x] 1.3 TASK-375 [SC-347 / TEST-347] 同目录 bge_distractors.py、bge_milvus_probe.py、test_bge_distractors.py。两组配对、按阶段漏证、实际执行与故障。
- [x] 1.4 TASK-376 [SC-345 / TEST-345, SC-346 / TEST-346, SC-347 / TEST-347] docs/evaluations/phase-7.66-distractors.md、docs/engineering/agent-checks.md、docs/STATUS.md、docs/README.md、审查和规格。双目录回归与独立恢复。
