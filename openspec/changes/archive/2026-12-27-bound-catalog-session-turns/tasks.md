## 1. 实施及验证

- [x] 1.1 TASK-480 [SC-426 / TEST-426] knowledge/api/query_access.py、session_workbench.py、knowledge/test/query/test_catalog_turn_budget.py。登记后计数和失效，精确上界、拒绝条件、单轮兼容。
- [x] 1.2 TASK-481 [SC-427 / TEST-427] 同一专项与上述目录。核验同步与 SSE、并发冲突、延迟取流、故障重试、不同会话和同号隔离。复用已有请求生命周期和到期回收。
- [x] 1.3 TASK-482 [SC-428 / TEST-428] 同一专项、现有页面脚本和模拟工具。用真实第 129 次响应检查页面失效、草稿保留和新会话重提。量化 129 次同频目录提问的回执变化。
- [x] 1.4 TASK-483 [SC-426 / TEST-426, SC-427 / TEST-427, SC-428 / TEST-428] docs/engineering/agent-checks.md、docs/README.md、docs/STATUS.md、docs/evaluations/phase-7.92-turn-budget.md、验收单、空仓恢复和本机分支。
