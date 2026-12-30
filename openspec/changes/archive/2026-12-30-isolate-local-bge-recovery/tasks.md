## 1. Phase 18 分项实施与验收

按顺序先观察失败再最小实现，业务路径以 knowledge/ 为根。

- [x] 1.1 TASK-631 [SC-561 / TEST-561] tools/bge_protocol.py、test/query/test_bge_protocol.py。约束管道输入输出，覆盖畸形数据和最大边界。
- [x] 1.2 TASK-632 [SC-562 / TEST-562] tools/bge_worker.py、test/query/test_bge_worker.py。固定初始化、模型热身、最小环境和管道工作循环。
- [x] 1.3 TASK-633 [SC-563 / TEST-563] tools/bge_process.py、test/query/test_bge_process.py。真实本机管道、超时、退出、隔离与资源回收。
- [x] 1.4 TASK-634 [SC-564 / TEST-564] tools/bge_runtime.py、test/query/test_bge_recovery.py。有限恢复状态、并发和失败模拟。
- [x] 1.5 TASK-635 [SC-565 / TEST-565] tools/embedding_utils.py、tools/reranker_utils.py、api/isolated_manual.py、根启动器 start-deepseek-preview.ps1、test/query/test_bge_integration.py。仅在显式上下文应用推理代理，验证原链路与旧入口。
- [x] 1.6 TASK-636 [SC-566 / TEST-566] test/live_phase18_probe.py、test/query/test_bge_health.py。真实图只读综合预检，按槽覆盖故障和预算，不泄露内容。
- [x] 1.7 TASK-637 [SC-567 / TEST-567] evaluation/bge_reliability.py、evaluation/reports/phase18/、test/query/test_bge_reliability.py、评测与阶段文档。先模型替身与账本篡改测试，冻结后实测、复算、核对原页面就绪与回退、全套回归及归档。
