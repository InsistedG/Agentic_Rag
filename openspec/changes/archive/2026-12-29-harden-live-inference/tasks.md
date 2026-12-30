## 1. PRD-001 B1 · ADR-003 至 012 · SPEC-153

相对路径以 knowledge/ 为根，文档与 OpenSpec 相对仓库。按步骤依赖，每项先在 test/query/test_对应名.py 复现失败，再最小实现和回归。现场预检可独立于语义开发执行。

- [x] 1.1 TASK-586 [SC-516 / TEST-516] 全程截止与边界。services/live_transport.py、api/live_manual.py、processor/query_process/agent/model.py。test/query/test_live_transport.py 验证模拟心跳、超长、异步关流、取消、真实 SDK 和并发。
- [x] 1.2 TASK-587 [SC-517 / TEST-517] 逐次诊断和计量。services/live_transport.py。test/query/test_live_transport.py 验证多种错误、缺账和部分可计量。
- [x] 1.3 TASK-588 [SC-518 / TEST-518] 熔断和恢复。services/live_transport.py、api/live_manual.py。test/query/test_live_transport.py 验证可控时钟、并发、迟到、故障恢复、生命周期。
- [x] 1.4 TASK-589 [SC-519 / TEST-519] 能力判断与背景。services/live_scope.py。test/query/test_live_scope.py 验证否定、例外、冲突、混合方向、非法槽位和截断。
- [x] 1.5 TASK-590 [SC-520 / TEST-520] 候选隔离。services/live_agent.py、services/live_scope.py。test/query/test_live_scope.py 验证执行真实图、拒绝混搭、HTTP、旧路径回归。
- [x] 1.6 TASK-591 [SC-521 / TEST-521] 现场预检与保护。test/live_phase13_probe.py、evaluation/inference_run.py、evaluation/inference_pins.py。test/query/test_inference_run.py 验证无网替身、预算、过期、抢占、暂停和安全目录。
- [x] 1.7 TASK-592 [SC-522 / TEST-522] 反事实和裁判校准。evaluation/inference_judge.py、test/live_phase13_probe.py、evaluation/data/live_controls_v1.json。test/query/test_inference_judge.py 验证反转方向、RAGAS 正负控、缺证和裁判隔离。
- [x] 1.8 TASK-593 [SC-523 / TEST-523] 新事实与配对。evaluation/inference_cases.py、evaluation/data/live_manual_v4.json、test/live_phase13_probe.py。test/query/test_inference_cases.py 验证指纹、暴露、回查、轮换及旧题诊断。
- [x] 1.9 TASK-594 [SC-524 / TEST-524] 独立核验与决策。evaluation/inference_metrics.py、evaluation/reports/phase13/。test/query/test_inference_metrics.py 验证篡改、缺行、分母、用量与费用复算。
- [x] 1.10 TASK-595 [SC-525 / TEST-525] 交付和复核。evaluation/inference_report.py、evaluation/inference_view.html、evaluation/inference_view.js、evaluation/reports/phase13/index.html、docs/、README.md、openspec/。test/query/test_inference_report.py 验证离线复算、页面操作、回归、验收与归档。

- [x] 1.11 TASK-596 [SC-526 / TEST-526] knowledge/api/live_manual.py 与 knowledge/test/live_phase13_retrieval.py 提供无模型只读取证，knowledge/test/query/test_inference_retrieval.py 验证隔离、片号、证据与故障。保留原始业务分母。

2026-12-29，Codex 受托验收工程和页面。任务勾选仅对应上述实现、独立验证和交付。正式模型预检首次即遭 402，保留原件和业务验证缺口。真实决策采用未通过，生产关闭。

**2026-12-29 · 归档后补记**　额度恢复后已按冻结版本完成原先未执行的五批评测，保留首次 402 和后续异常。问答 120/120 个位置齐全，Phase 13 两轮各通过 18/20。限制漏判、相对 Phase 12 退步、条件对照、裁判校准及新商品外验仍阻断采用。场景、任务及门槛保持原样。见[最终受托验收](../../../../docs/reviews/phase-13-end.md)和[逐批实测记录](../../../../docs/evaluations/phase-13-live.md)。
