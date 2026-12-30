## 1. PRD-001 B1 / SPEC-151

代码路径相对 knowledge，docs 路径相对仓库。按测试先行、最小实现、回归执行。

- [x] 1.1 TASK-568 [SC-498 / TEST-498] evaluation/data/live_manual_v2.json、evaluation/decision_benchmark.py、test/query/test_decision_benchmark.py。冻结题集与校验。
- [x] 1.2 TASK-569 [SC-499 / TEST-499] services/live_manual_service.py、test/query/test_live_focus.py。重放长手册、边界与泄漏。
- [x] 1.3 TASK-570 [SC-500 / TEST-500] services/live_decisions.py、services/live_evidence.py、services/live_agent.py、test/query/test_live_decisions.py。调用数、隔离和失败。
- [x] 1.4 TASK-571 [SC-501 / TEST-501] services/live_manual_service.py、services/live_decisions.py、services/live_evidence.py、services/live_agent.py、test/query/test_live_decisions.py。复核、停止和偏好路径隔离。
- [x] 1.5 TASK-572 [SC-502 / TEST-502] test/live_phase10_probe.py（抽取只读语料查询）、services/live_evidence.py、test/live_phase11_probe.py、test/query/test_live_decisions.py。增加脱敏诊断。
- [x] 1.6 TASK-573 [SC-503 / TEST-503] evaluation/live_calibration.py、test/live_phase11_judge.py、test/query/test_decision_benchmark.py、test/query/test_live_calibration.py、test/live_phase11_probe.py。RAGAS NLI 正负控。
- [x] 1.7 TASK-574 [SC-504 / TEST-504] evaluation/decision_metrics.py、test/query/test_decision_metrics.py、evaluation/decision_benchmark.py、test/live_phase11_probe.py、test/query/test_decision_benchmark.py。实测对照、计费和回退。
- [x] 1.8 TASK-575 [SC-505 / TEST-505] evaluation/reports/phase11、test/query/test_decision_benchmark.py、docs/evaluations/phase-11-live.md、docs/reviews/phase-11-end.md、导航、交接和验收。浏览器复验。
