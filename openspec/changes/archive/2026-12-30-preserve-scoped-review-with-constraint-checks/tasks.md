## 1. Phase 19 分项实施与验收

按 [启动单](../../../../docs/reviews/phase-19-start.md) 分项执行 RED、GREEN、复验。业务路径以 knowledge/ 为根。

- [x] 1.1 TASK-638 [SC-568 / TEST-568] services/precision_time.py、test/query/test_precision_time.py。独立有理数对照和不适用边界。
- [x] 1.2 TASK-639 [SC-569 / TEST-569] services/precision_scope.py、test/query/test_precision_scope.py。局部与整体、必要与充分、建议与风险的成对反例。
- [x] 1.3 TASK-640 [SC-570 / TEST-570] services/precision_scope.py、test/query/test_precision_motion.py。动作和方向反例、旁证与并列动作。
- [x] 1.4 TASK-641 [SC-571 / TEST-571] services/precision_review.py、test/query/test_precision_review.py。复用现有结构和 _apply，保留来源、审计及冲突。
- [x] 1.5 TASK-642 [SC-572 / TEST-572] services/precision_review.py、test/query/test_precision_graph.py。入口、直答、反向双款、原片、预算、取消和失败回归。
- [x] 1.6 TASK-643 [SC-573 / TEST-573] evaluation/precision_replay.py、test/query/test_precision_replay.py。双批只读、同票复演、盲判和逐组门槛。
- [x] 1.7 TASK-644 [SC-574 / TEST-574] test/query/test_precision_matrix.py、evaluation/precision_replay.py、evaluation/reports/phase19/。独立组合、冻结和消融复算。
- [x] 1.8 TASK-645 [SC-575 / TEST-575] evaluation/precision_report.py、evaluation/precision_view.js、evaluation/reports/phase19/、test/query/test_precision_delivery.py、阶段文档。只读离线报告、浏览器、回归及归档。
