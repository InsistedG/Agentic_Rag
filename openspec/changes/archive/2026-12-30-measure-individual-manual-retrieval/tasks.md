## 1. Phase 20 分项实施与验收

按 [启动单](../../../../docs/reviews/phase-20-start.md) 分项执行 RED、GREEN、复验。业务路径以 knowledge/ 为根。

- [x] 1.1 TASK-646 [SC-576 / TEST-576] services/individual_query.py、test/query/test_individual_parts.py。验证全角、逆序、依赖及保护条件。
- [x] 1.2 TASK-647 [SC-577 / TEST-577] services/individual_query.py、test/query/test_individual_graph.py。验证实际 LangGraph 计划、派发和发布。
- [x] 1.3 TASK-648 [SC-578 / TEST-578] evaluation/individual_benchmark.py、test/query/test_individual_schedule.py。验证反序和编号置换、输入签名、摘要及独占。
- [x] 1.4 TASK-649 [SC-579 / TEST-579] test/live_phase20_probe.py、test/query/test_individual_probe.py。真图本地替身与故障注入。
- [x] 1.5 TASK-650 [SC-580 / TEST-580] evaluation/individual_benchmark.py、test/query/test_individual_metrics.py。独立算术真值、输入变异和异常批次。
- [x] 1.6 TASK-651 [SC-581 / TEST-581] test/live_phase20_probe.py、test/query/test_individual_run.py、evaluation/reports/phase20/。只读隔离、停派、环境恢复和独立复算。
- [x] 1.7 TASK-652 [SC-582 / TEST-582] evaluation/individual_report.py、evaluation/individual_view.js、evaluation/reports/phase20/、test/query/test_individual_delivery.py、相关文档。回归、页面和归档。
- [x] 1.8 TASK-653 [SC-583 / TEST-583] services/independent_manual.py、test/query/test_individual_guard.py。先于验收执行。验证指代回退、原图调用、权限和 48 个冻结输入的一致性。
