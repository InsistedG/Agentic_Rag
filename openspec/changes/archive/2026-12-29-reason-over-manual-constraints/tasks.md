## 1. 实施、核验和交付

以下路径以 knowledge/ 为根。逐项记录 RED、GREEN 和回归。验收前不勾选。

- [x] 1.1 TASK-597 [SC-527 / TEST-527] services/constraint_values.py。test/query/test_constraint_values.py 验证量值、单位换算、区间、上下界及无效输入。
- [x] 1.2 TASK-598 [SC-528 / TEST-528] services/constraint_values.py。test/query/test_constraint_values.py 验证条件一致性、量程、缺失限定、端点与反例。
- [x] 1.3 TASK-599 [SC-529 / TEST-529] services/constraint_rules.py。test/query/test_constraint_rules.py 验证动作绑定、直接禁止、否定反问与无须前提。
- [x] 1.4 TASK-600 [SC-530 / TEST-530] services/constraint_rules.py。test/query/test_constraint_rules.py 验证限定范围、互斥模式、例外、双商品顺序。
- [x] 1.5 TASK-601 [SC-531 / TEST-531] services/constraint_review.py。test/query/test_constraint_review.py 验证非法标签、错位、冲突、缺证、拒绝和降级。
- [x] 1.6 TASK-602 [SC-532 / TEST-532] services/constraint_review.py。test/query/test_constraint_agent.py 验证真实图替身、双商品、预算、原接口和指纹不变。
- [x] 1.7 TASK-603 [SC-533 / TEST-533] evaluation/bound_cases.py、evaluation/data/live_manual_v5.json、evaluation/data/bound_pairs_v1.json。test/query/test_constraint_cases.py 验证去重、归属、计分、对照和时序。
- [x] 1.8 TASK-604 [SC-534 / TEST-534] test/live_phase14_probe.py、evaluation/bound_pins.py、evaluation/reports/phase14/。test/query/test_constraint_runner.py 验证负载、熔断、配额、指纹、尾部检查。
- [x] 1.9 TASK-605 [SC-535 / TEST-535] evaluation/bound_metrics.py。test/query/test_constraint_gate14.py 验证错序、替换、缺行、回执、指标和拒用。
- [x] 1.10 TASK-606 [SC-536 / TEST-536] evaluation/bound_report.py、evaluation/bound_view.html、evaluation/bound_view.js。test/query/test_constraint_page14.py 验证页面、原始记录一致性、安全、回归与归档。同步根 README、docs/、OpenSpec 与交接记录。
