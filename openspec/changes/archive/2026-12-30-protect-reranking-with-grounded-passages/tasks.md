## 1. Phase 21 分项实施与验收

按 [启动单](../../../../docs/reviews/phase-21-start.md) 分项执行 RED、GREEN、复验。业务路径以 knowledge/ 为根。

- [x] 1.1 TASK-654 [SC-584 / TEST-584] services/passage_rank.py、test/query/test_passage_lines.py。检验长前缀、尾部、相似型号、风险行和稳定顺序。
- [x] 1.2 TASK-655 [SC-585 / TEST-585] services/passage_rank.py、test/query/test_passage_rank.py。原片身份、命中、评分失败、时间和容量边界。
- [x] 1.3 TASK-656 [SC-586 / TEST-586] services/passage_agent.py、test/query/test_passage_agent.py。真实 LangGraph、替身客户端、反证、超时、拒绝与正常引用。
- [x] 1.4 TASK-657 [SC-587 / TEST-587] evaluation/passage_tokens.py、test/query/test_passage_tokens.py。字符与 token 边界、短语截断、重复和版本校验。
- [x] 1.5 TASK-658 [SC-588 / TEST-588] evaluation/passage_benchmark.py、test/query/test_passage_metrics.py。防重放、对照漂移、统计真值、时间与可见性门槛。
- [x] 1.6 TASK-659 [SC-589 / TEST-589] test/live_phase21_probe.py、test/query/test_passage_run.py、evaluation/reports/phase21/。真实隔离、同表分层投影、故障注入和独立复算。
- [x] 1.7 TASK-660 [SC-590 / TEST-590] evaluation/passage_report.py、evaluation/passage_view.js、evaluation/reports/phase21/index.html、test/query/test_passage_delivery.py、验收与评测文档。页面、回归和归档。
