# Tasks

## 1. 严格 TDD

- [x] 1.1 TASK-151 [SC-173 / TEST-173] 单次传输与异常。Invoke-AgentCheck knowledge/test/query/test_sdk_dispatch.py test_sdk_dispatch。单次预留至多一次 SDK 请求尝试，失败无隐式重试，合法 D2 和 A1 输出与原片正确，共享客户端保持原样。

- [x] 1.2 TASK-152 [SC-174 / TEST-174] 运行隔离及截止。Invoke-AgentCheck knowledge/test/query/test_sdk_scope.py test_sdk_scope。每次在工作线程计算有限剩余时限，保留更短超时，过期或撤权后不继续派发，错误配置保守拒绝，旧离线替身兼容。

- [x] 1.3 TASK-153 [SC-175 / TEST-175] 首轮计划契约。Invoke-AgentCheck knowledge/test/query/test_planner_protocol.py test_planner_protocol。初始 Schema 和指令表达版本 1 与任务界限，目标全覆盖、任务键唯一、同目标同工具禁止重复，严格拒绝布尔版号和坏图，保持原数据字段。

## 2. 验收

- [x] 2.1 TASK-154 [SC-173 / TEST-173、SC-174 / TEST-174、SC-175 / TEST-175] 逐组 TDD，记录 SDK 实际尝试数、错误和权限边界。回放基础、插件、三档业务及记忆，明确提示词变化与未验证的模型效果。检查启动器、Git、规格和归档。
