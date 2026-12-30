# structured-model-dispatch Specification

## Purpose

让按运行作用域注入的同步 ChatOpenAI 结构化请求使用剩余时限并禁用 SDK 隐式重试，拒绝无效调用配置，保持共享客户端不变，让初始计划约束与准入校验一致。

## Requirements

### Requirement: SPEC-055 结构化模型的单次请求与剩余时限

候选系统 MUST 让按运行作用域注入的同步 ChatOpenAI 结构化请求使用剩余时限并禁用 SDK 隐式重试，拒绝无效调用配置，保持共享客户端不变，让初始计划约束与准入校验一致。

关联 PRD-001、ADR-003、ADR-004、ADR-005、ADR-007、ADR-009、ADR-010、ADR-012。

#### Scenario: SC-173 单次传输与异常

- **WHEN** 真实 ChatOpenAI 对接 MockTransport，遇 429、503、读取超时、消息无效和合法回包
- **THEN** 单次预留至多一次 SDK 请求尝试，失败无隐式重试，合法 D2 和 A1 输出与原片正确，共享客户端保持原样
- **验证** TEST-173，Invoke-AgentCheck knowledge/test/query/test_sdk_dispatch.py test_sdk_dispatch。

#### Scenario: SC-174 运行隔离及截止

- **WHEN** 同一 SDK 在多个运行复用，排队、预算预留或复制时失效，超时选项、流式或多答案配置
- **THEN** 每次在工作线程计算有限剩余时限，保留更短超时，过期或撤权后不继续派发，错误配置保守拒绝，旧离线替身兼容
- **验证** TEST-174，Invoke-AgentCheck knowledge/test/query/test_sdk_scope.py test_sdk_scope。

#### Scenario: SC-175 首轮计划契约

- **WHEN** 检查实际发给 planner 的消息、合法计划和越界计划
- **THEN** 初始 Schema 和指令表达版本 1 与任务界限，目标全覆盖、任务键唯一、同目标同工具禁止重复，严格拒绝布尔版号和坏图，保持原数据字段
- **验证** TEST-175，Invoke-AgentCheck knowledge/test/query/test_planner_protocol.py test_planner_protocol。
