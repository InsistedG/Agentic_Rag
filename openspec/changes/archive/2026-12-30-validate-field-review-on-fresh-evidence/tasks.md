## 1. Phase 17 分项实施和核验

下列路径以 knowledge/ 为根。按依赖顺序执行，先观察失败再最小实现，受托验收后勾选。

- [x] 1.1 TASK-623 [SC-553 / TEST-553] evaluation/trial_cases.py、evaluation/data/trial_pairs_v1.json 和 test/query/test_trial_cases.py。固定配对题和反例，验证来源与分布。
- [x] 1.2 TASK-624 [SC-554 / TEST-554] evaluation/trial_cases.py、evaluation/data/live_manual_v6.json 和 test/query/test_trial_cases.py。核实历史暴露、锚点、双款及排程。
- [x] 1.3 TASK-625 [SC-555 / TEST-555] evaluation/trial_review.py 及 test/query/test_trial_review.py。实际调用前校验请求，复验评测与真实候选一致。
- [x] 1.4 TASK-626 [SC-556 / TEST-556] test/live_phase17_probe.py、evaluation/trial_review.py 和 test/query/test_trial_graph.py。模拟全图输入与发布、计量、方向和异常。
- [x] 1.5 TASK-627 [SC-557 / TEST-557] test/live_phase17_probe.py、evaluation/trial_pins.py 和 test/query/test_trial_runner.py。模拟熔断、回执、超限、重入、目录和协议变化。
- [x] 1.6 TASK-628 [SC-558 / TEST-558] evaluation/trial_metrics.py、test/query/test_trial_metrics.py。独立复算基础、异常、逐槽状态、费用和质量判据。
- [x] 1.7 TASK-629 [SC-559 / TEST-559] evaluation/trial_pins.py、evaluation/reports/phase17/、test/query/test_trial_proof.py 和本期审批单。先用隔离伪造行验证防错，再封存和运行，核对每条引文。
- [x] 1.8 TASK-630 [SC-560 / TEST-560] evaluation/trial_report.py、trial_view.html、trial_view.js、reports/phase17/index.html、test/query/test_trial_delivery.py、评测与验收材料和导航。核对页面、回归和归档。原拟 test_trial_report.py 属于 TEST-252，保留原文件，单独命名。
