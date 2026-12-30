## 1. 实施及验证

- [x] 1.1 TASK-377 [SC-348 / TEST-348] knowledge/processor/query_process/agent/grading.py、graph.py 与 knowledge/test/query/test_display_scope.py。严格识别单模式陈述，过滤前复核手册归属。
- [x] 1.2 TASK-378 [SC-349 / TEST-349] graph.py、test_display_scope.py。按命中在 RRF 前筛查，核对原池、跨任务、跨轮、冲突、空集与默认行为。
- [x] 1.3 TASK-379 [SC-350 / TEST-350] knowledge/test/query/bge_replay.py、bge_distractors.py、bge_milvus_probe.py、test_scoped_distractors.py。独立对照，核实 SDK 到融合、重排与评分的数量、顺序和内容。
- [x] 1.4 TASK-380 [SC-348 / TEST-348, SC-349 / TEST-349, SC-350 / TEST-350] 实机复测、双目录回归、独立恢复，更新 docs/evaluations/phase-7.67-display-scope.md、docs/engineering/agent-checks.md、docs/README.md、docs/STATUS.md、审批和正式规格。
