# agent-query-host Specification

## Purpose

允许服务端在构造 FastAPI 查询应用时显式选择候选运行器。将受信的商品目录与资料快照、每轮工具权限、动态计划和核验后交付串起来，默认入口和客户端契约保持原样。

## Requirements

### Requirement: SPEC-064 按应用实例接入单轮 Agent 查询

候选系统 MUST 允许服务端在构造 FastAPI 查询应用时显式选择候选运行器。将受信的商品目录与资料快照、每轮工具权限、动态计划和核验后交付串起来，默认入口和客户端契约保持原样。

关联 PRD-001、ADR-001、ADR-002、ADR-003、ADR-004、ADR-005、ADR-007、ADR-010、ADR-012。

#### Scenario: SC-209 实例调度与订阅归属

- **WHEN** 默认和两个显式应用同时处理同步和 SSE，同一主体交叉订阅、重复订阅或撤销
- **THEN** 按构造时的实例派发，不经请求改写。其他实例不能订阅或消耗原队列，旧图原调用方式兼容，失败不回落
- **验证** TEST-209，Invoke-AgentCheck knowledge/test/query/test_query_runner_scope.py test_query_runner_scope。

#### Scenario: SC-210 可信目录解析

- **WHEN** 单品接口、两个型号比较、缺项和指定接法、错位及混合条件
- **THEN** 严格按目录、原问及角色生成可校验的目标，不填入默认值。拒绝拆分、跨角色、未知型号及附加条件，澄清不带回任意输入
- **验证** TEST-210，Invoke-AgentCheck knowledge/test/query/test_agent_catalog.py test_agent_catalog。

#### Scenario: SC-211 受限单轮服务

- **WHEN** 会话或任务错误、坏快照、已完成、撤销和超时，以及受信目录查询
- **THEN** 按服务端登记重新授权，执行独立工具预算与截止时间，核对意图与原问，不泄漏内部状态，无历史副作用
- **验证** TEST-211，Invoke-AgentCheck knowledge/test/query/test_agent_query_service.py test_agent_query_service。

#### Scenario: SC-212 真实 HTTP 与图联测

- **WHEN** 候选在同步和 SSE 中执行问候、缺项、快查、对比、双屏、补查和故障
- **THEN** 经过真实 DecisionService、图、检索执行器和终态核验，断言调用、无未核正文、无额外写入、无网页调用，默认实例仍独立
- **验证** TEST-212，Invoke-AgentCheck knowledge/test/query/test_agent_query_host.py test_agent_query_host。
