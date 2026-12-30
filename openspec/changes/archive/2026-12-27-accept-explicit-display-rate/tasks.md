## 1. 问法与验收

- [x] 1.1 TASK-340 [SC-320 / TEST-320] 在 knowledge/test/query/test_explicit_display_rate.py 锁定问法及严格边界。仅改 knowledge/processor/query_process/agent/routing.py 中双屏解析。
- [x] 1.2 TASK-341 [SC-321 / TEST-321] 在 knowledge/test/query/test_explicit_rate_memory.py 核对多轮、试探、补齐、更正与传输，保留原有记忆代码。
- [x] 1.3 TASK-342 [SC-322 / TEST-322] 在 knowledge/test/query/test_explicit_rate_delivery.py 对照两种单轮工作台和两种传输，验证目录限制和来源。
- [x] 1.4 TASK-343 [SC-320 / TEST-320, SC-321 / TEST-321, SC-322 / TEST-322] 两套回归和规格校验，真实 BGE 与页面核对，更新两份 README、docs/STATUS.md、docs/engineering/agent-checks.md、阶段记录和正式规格。
