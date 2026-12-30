## 1. 实施及验证

- [x] 1.1 TASK-524 [SC-459 / TEST-459] knowledge/test/query/test_manual_context_sessions.py。复用真实分块器，核对指纹、型号、正文与精确原片号。提供只在专项生效的合成检索回执。
- [x] 1.2 TASK-525 [SC-460 / TEST-460] 同专项。用独立期望核对同步和 SSE、正反召回、逐项原文、来源与重查。验证能识别两版历史误判。
- [x] 1.3 TASK-526 [SC-461 / TEST-461] 同专项。对实际 SSE 终态和设备快照执行现有页面脚本，核对连续换频、切换目标、重问和撤回。
- [x] 1.4 TASK-527 [SC-459 / TEST-459, SC-460 / TEST-460, SC-461 / TEST-461] docs/README.md、docs/STATUS.md、docs/evaluations/README.md、docs/evaluations/phase-7.103-context-sessions.md、验收和空仓复验。
