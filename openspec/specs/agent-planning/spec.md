# agent-planning Specification

## Purpose

简单事实缩短检索路径，多商品问题按必要条件拆分，只有通过校验且前置满足的动作才能调用底层工具。独立影子入口仅向用户展示路径、状态与已执行的任务数量。

## Requirements

### Requirement: SPEC-026 实体与四类路径

候选系统 MUST 独立保留已确认对象、未决项和条件，只有明确非商品交互才能直接回复。

关联 PRD-001 与 ADR-001、ADR-002、ADR-003、ADR-004、ADR-005、ADR-006、ADR-012。

#### Scenario: SC-076 冻结入口与基线

- **WHEN** 在手工标注集上调用现有条件边，并对照原评测集
- **THEN** 原图仍走有答案或固定四路，标注包含全部四类、单独故障与必要条件。原题字节不变
- **验证** TEST-076，Invoke-AgentCheck knowledge/test/query/test_agent_routes.py test_route_baseline。

#### Scenario: SC-077 缺项和技术失败优先

- **WHEN** 多对象含未确认配件、依赖失败或纯问候
- **THEN** 只追问缺项，技术失败单列，纯问候无需模型。混合商品问题不直答，确认项与目标约束保留
- **验证** TEST-077，Invoke-AgentCheck knowledge/test/query/test_agent_routes.py test_route_rules。

#### Scenario: SC-078 Fast 与结构化建议

- **WHEN** 单品查参、并用、条件复杂或意图置信不足，建议无效或试图直接回答
- **THEN** 单品可走 Fast，复杂查询必须走 Agentic。按需解析建议，坏输出保守分流。结构化模型消息仅含必要字段，四路矩阵逐题可复核
- **验证** TEST-078，Invoke-AgentCheck knowledge/test/query/test_agent_routes.py test_route_hybrid。

### Requirement: SPEC-027 受限计划

候选系统 MUST 在首次工具派发前按服务端策略校验完整任务图，禁止由模型决定端点、SQL、配额和身份。

关联 PRD-001 与 ADR-001、ADR-002、ADR-003、ADR-004、ADR-005、ADR-006、ADR-012。

#### Scenario: SC-079 约束、版本及任务参数

- **WHEN** 模型提出错误版本、未知字段、重复 ID、漏目标、工具越权或超额
- **THEN** 拒绝整批且客户端零调用，单品走预设最小计划。模型仅引用已有条件，不拼接任意调用参数
- **验证** TEST-079，Invoke-AgentCheck knowledge/test/query/test_agent_plan.py test_plan_contract。

#### Scenario: SC-080 有向无环与前置失败

- **WHEN** 存在悬空、自环、环路、菱形，或执行中局部前置失败
- **THEN** 拒绝坏图，按确定顺序调度就绪任务，依赖失败逐级阻塞，独立分支保留，重放并发补丁冲突可检测
- **验证** TEST-080，Invoke-AgentCheck knowledge/test/query/test_agent_plan.py test_plan_dag。

#### Scenario: SC-081 模型与时限边界

- **WHEN** 有效动态提案与截断、重复 JSON 键、拒绝、异常并存
- **THEN** 严格检查结构化结果，未通过时拒绝，记录受控原因，禁止自动重试。截止与取消先于分配
- **验证** TEST-081，Invoke-AgentCheck knowledge/test/query/test_agent_plan.py test_plan_model。

### Requirement: SPEC-028 受控动态执行

候选系统 MUST 以运行级预算和唯一派发记录调度真实 LangGraph 任务，复用已验收检索边界。

关联 PRD-001 与 ADR-001、ADR-002、ADR-003、ADR-004、ADR-005、ADR-006、ADR-012。

#### Scenario: SC-082 单任务授权和归属

- **WHEN** 一次受控调用指定运行、子任务、轮次和渠道，随后换参、重放、撤销或超额
- **THEN** 只准指定任务使用分配的渠道。保留快照和时限，重复调用不再派发，旧四路行为不变
- **验证** TEST-082，Invoke-AgentCheck knowledge/test/query/test_agent_tools.py test_tool_grant。

#### Scenario: SC-083 真实并行与证据汇合

- **WHEN** 独立任务并发、菱形汇合、交换完成次序、跨商品同号或故障
- **THEN** Send 只发就绪任务，独立分支实际重叠且不超过上限。按事实检索，证据池统一，保留任务局部排序、精确 ID 与失败状态
- **验证** TEST-083，Invoke-AgentCheck knowledge/test/query/test_agent_graph.py test_graph_dispatch。

#### Scenario: SC-084 取消、无授权和非法计划

- **WHEN** 收到越权计划、无效型号、取消或截止
- **THEN** 非法计划和已知撤销都不派发工具。迟到结果不参与取证，Fast 只调所需工具，影子图不写历史
- **验证** TEST-084，Invoke-AgentCheck knowledge/test/query/test_agent_graph.py test_graph_guard。

### Requirement: SPEC-029 隔离影子体验

候选系统 MUST 通过独立回环入口提供可观察的路由和计划，普通服务保持原图。

关联 PRD-001 与 ADR-001、ADR-002、ADR-003、ADR-004、ADR-005、ADR-006、ADR-012。

#### Scenario: SC-085 页面与关闭候选

- **WHEN** 在独立模拟页进行查参、双屏并用、缺型号、无效计划，随后关闭候选
- **THEN** 展示路径、任务和拒绝原因。不得返回未经核验的商品结论、原始错误或模型思维过程。关闭后原服务不受影响
- **验证** TEST-085，Invoke-AgentCheck knowledge/test/query/test_agent_preview.py test_shadow。
