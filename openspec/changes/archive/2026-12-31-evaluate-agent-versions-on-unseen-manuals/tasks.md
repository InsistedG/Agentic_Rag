## 1. Phase 23 分项实施与验收

按 [启动单](../../../../docs/reviews/phase-23-start.md) 逐项执行 RED、GREEN、复验。业务路径以 knowledge/ 为根。

- [x] 1.1 TASK-668 [SC-598 / TEST-598] evaluation/blind_corpus.py、data/blind_sources_v1.json、test/query/test_blind_corpus.py。来源、跨行、伪造、独立性。
- [x] 1.2 TASK-669 [SC-599 / TEST-599] evaluation/blind_cases.py、data/blind_cases_v1.json、test/query/test_blind_cases.py。身份、对照、近重复、隔离。
- [x] 1.3 TASK-670 [SC-600 / TEST-600] evaluation/blind_index.py、test/query/test_blind_index.py。真实适配、先查空、所有权、回滚和核对。
- [x] 1.4 TASK-671 [SC-601 / TEST-601] evaluation/blind_agent.py、test/query/test_blind_agent.py。图、工具、并发、权限及记忆。
- [x] 1.5 TASK-672 [SC-602 / TEST-602] evaluation/blind_score.py、test/query/test_blind_score.py。不可见引文、错向、分母和指标真值。
- [x] 1.6 TASK-673 [SC-603 / TEST-603] evaluation/blind_run.py、test/query/test_blind_run.py。传输、请求、独占、预算、故障与恢复。
- [x] 1.7 TASK-674 [SC-604 / TEST-604] evaluation/blind_metrics.py、test/query/test_blind_metrics.py。聚合、成对统计、门槛、差异与费用。
- [x] 1.8 TASK-675 [SC-605 / TEST-605] test/live_phase23_probe.py、test/query/test_blind_trial.py、evaluation/reports/phase23/。全批模拟、隔离演练和实测。
- [x] 1.9 TASK-676 [SC-606 / TEST-606] evaluation/blind_report.py、evaluation/blind_view.js、evaluation/reports/phase23/index.html、test/query/test_blind_delivery.py、回归与文档归档。

- [x] 1.10 TASK-677 [SC-607 / TEST-607] test/live_phase23_tail.py、test/query/test_blind_tail.py、evaluation/reports/phase23/continuation/。先于交付执行。仅续未发位置，冷却隔离、原件与账目合并。
