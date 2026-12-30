# agent-tool-limits Specification

## Purpose

让候选工具每个新的客户端动作服从当前作用域、取消状态和原截止时间，决策服务将结构化和工具内模型调用纳入同一总额度。

## Requirements

### Requirement: SPEC-048 候选工具中止与模型总预算

候选系统 MUST 让候选工具每个新的客户端动作服从当前作用域、取消状态和原截止时间，决策服务将结构化和工具内模型调用纳入同一总额度。

关联 PRD-001、ADR-005、ADR-007、ADR-009、ADR-012。

#### Scenario: SC-147 子调用中止保护

- **WHEN** 模型返回、编码完成、占槽超时或客户端切换前撤销、过期或失权
- **THEN** 候选副本停止继续发起编码和混搜，超时结算后工作线程也停止后继请求。只结算一次，旧图不额外读取会话
- **验证** TEST-147，Invoke-AgentCheck knowledge/test/query/test_agent_tools.py test_client_boundary。

#### Scenario: SC-148 图谱中止传播

- **WHEN** 在抽取、实体向量化、逐项对齐、找种子、回退查询、扩展、原片索引与回填之间撤销或截止
- **THEN** 每次新客户端调用须复核，不能因循环、事务回调、重试或异常吞掉撤销而继续检索，正常路径保持
- **验证** TEST-148，Invoke-AgentCheck knowledge/test/query/test_agent_kg_limits.py test_kg_boundary。

#### Scenario: SC-149 额度原子性

- **WHEN** 结构化与工具内模型交错竞争、调用数或输入输出边界、额度已耗或超限
- **THEN** 保留原有结构化计数，提供工具内和总量计数，统一限制单次窗口、累计单位和次数。失败预留不返还，所有剩余额度按合计计算
- **验证** TEST-149，Invoke-AgentCheck knowledge/test/query/test_agent_context.py test_model_ledger。

#### Scenario: SC-150 工具内模型治理

- **WHEN** D4 用尽次数、第二轮 KG 已无余额、回复截断、异常或过长、多个动作并发以及正常路径
- **THEN** 调用前按实际内容预留，拒绝未获配额的模型，坏回复禁止进入编码和查询，旧节点保持兼容。正常配对及额外模型计数可核对
- **验证** TEST-150，Invoke-AgentCheck knowledge/test/query/test_agent_model_limits.py test_tool_model。

#### Scenario: SC-151 字段探测后的中止

- **WHEN** 集合字段探测完成后撤销或超时，以及旧集合不包含 title
- **THEN** 在发起第二次混搜或取片前再检查，不能复用探测前的剩余额度，原有无回调调用仍兼容
- **验证** TEST-151，Invoke-AgentCheck knowledge/test/query/test_agent_tools.py test_schema_boundary。
