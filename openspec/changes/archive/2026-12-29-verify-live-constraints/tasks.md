## 1. PRD-001 B1 / SPEC-152

路径相对 knowledge，docs 相对仓库。按场景先红后绿，旧组保持原样。

- [x] 1.1 TASK-576 [SC-506 / TEST-506] services/live_constraints.py、test/query/test_live_constraints.py。严格类型、引用分组、作用域、否定及中性事实。
- [x] 1.2 TASK-577 [SC-507 / TEST-507] services/live_agent.py、services/live_evidence.py、services/live_constraints.py、test/query/test_live_constraints.py。真实执行图加替身，核对输入、调用及方向修正。
- [x] 1.3 TASK-578 [SC-508 / TEST-508] 上述服务与专项。部分、同槽冲突、跨商品、无资料、故障和取消，反查引文身份。
- [x] 1.4 TASK-579 [SC-509 / TEST-509] services/live_agent.py、test/query/test_live_constraints.py。隔离、计划、回退、旧链路和预算。
- [x] 1.5 TASK-580 [SC-510 / TEST-510] evaluation/constraint_judge.py、test/live_phase12_judge.py、test/query/test_constraint_judge.py。原断言校准、额外条件对照、证据及错误控制。
- [x] 1.6 TASK-581 [SC-511 / TEST-511] evaluation/data/live_manual_v3.json、evaluation/constraint_benchmark.py、test/query/test_constraint_benchmark.py。题集与快照、动作及逐槽出处。
- [x] 1.7 TASK-582 [SC-512 / TEST-512] test/live_phase12_probe.py、test/query/test_constraint_benchmark.py。完整性、故障保留、计量、回查。
- [x] 1.8 TASK-583 [SC-513 / TEST-513] evaluation/constraint_metrics.py、test/query/test_constraint_metrics.py、test/live_phase12_judge.py。缺失、错序、边界、故障、费用及重复计算。
- [x] 1.9 TASK-584 [SC-514 / TEST-514] evaluation/reports/phase12、evaluation/constraint_report.py、test/query/test_constraint_report.py。页面投影、脱敏、浏览器、回归与归档。同步 docs/evaluations/phase-12-live.md、docs/reviews/phase-12-end.md、导航与交接。按启动单受托复审核对 test/query/test_bge_launcher.py 共享时钟隔离，保留 TEST-318、TEST-337 断言。

- [x] 1.10 TASK-585 [SC-515 / TEST-515] test/live_phase12_health.py、test/live_phase12_probe.py、test/live_phase12_judge.py、test/query/test_constraint_health.py、evaluation/reports/phase12。复核实机故障、预检、累计预算、保留失败与单独复验，禁止错误通过。
