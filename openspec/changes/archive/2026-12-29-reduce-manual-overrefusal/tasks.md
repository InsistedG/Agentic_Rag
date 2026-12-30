## 1. 复核与对照

下列路径以 knowledge/ 为根。测试先行，按依赖顺序实施，验收后勾选。

- [x] 1.1 TASK-607 [SC-537 / TEST-537] services/clause_policy.py。test/query/test_clause_policy.py 验证意图和资料可信性。
- [x] 1.2 TASK-608 [SC-538 / TEST-538] services/clause_limits.py。test/query/test_clause_limits.py 验证角色与单位边界。
- [x] 1.3 TASK-609 [SC-539 / TEST-539] services/clause_policy.py。test/query/test_clause_policy.py 验证量词、例外、否定、互斥和误绑定。
- [x] 1.4 TASK-610 [SC-540 / TEST-540] services/clause_review.py。test/query/test_clause_review.py 验证规则与标签交叉矩阵、控制指令和冲突。
- [x] 1.5 TASK-611 [SC-541 / TEST-541] services/clause_review.py。test/query/test_clause_agent.py 验证图替身、双商品、失败、取消、原契约。
- [x] 1.6 TASK-612 [SC-542 / TEST-542] evaluation/clause_benchmark.py、evaluation/data/clause_pairs_v1.json。test/query/test_clause_cases.py 验证样本、顺序、原文、盲测与指纹。
- [x] 1.7 TASK-613 [SC-543 / TEST-543] test/live_phase15_probe.py、evaluation/clause_pins.py、evaluation/reports/phase15/。test/query/test_clause_runner.py 验证派发和预检保护。
- [x] 1.8 TASK-614 [SC-544 / TEST-544] evaluation/clause_metrics.py。test/query/test_clause_metrics.py 验证配对、成本、准入和不完整批次。
- [x] 1.9 TASK-615 [SC-545 / TEST-545] evaluation/clause_report.py、evaluation/clause_view.html、evaluation/clause_view.js，根目录及 docs/ 导航和本期文档。test/query/test_clause_report.py 验证报告内容、安全、浏览器、回归、归档与交接。
