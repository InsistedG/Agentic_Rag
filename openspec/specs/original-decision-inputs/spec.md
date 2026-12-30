# original-decision-inputs Specification

## Purpose

限制受控同步 SDK 到一次不跟随重定向的模型请求，先检验原始响应再允许转换，并拦住同一条件下带明确提示语或端口别称的相反证据。

## Requirements

### Requirement: SPEC-056 候选链路原始响应与同条件反证核查

候选系统 MUST 限制受控同步 SDK 到一次不跟随重定向的模型请求，先检验原始响应再允许转换，并拦住同一条件下带明确提示语或端口别称的相反证据。

关联 PRD-001、ADR-004、ADR-005、ADR-006、ADR-007、ADR-008、ADR-010、ADR-012。

#### Scenario: SC-176 单次传输

- **WHEN** 同步 ChatOpenAI 返回重定向或正常单条回复，覆盖规划、写作、HyDE、图谱及取消
- **THEN** 四路均不自动跳转，单次预留至多一次 HTTP 请求，成功对照可用，共享连接保持原行为
- **验证** TEST-176，Invoke-AgentCheck knowledge/test/query/test_sdk_redirect.py test_sdk_redirect。

#### Scenario: SC-177 原始回包核对

- **WHEN** SDK 原始候选数量、索引、角色、冲突信号或 JSON 结构异常
- **THEN** 原始回包须为唯一索引 0 的完整助手消息，不丢弃拒绝信号，失败不能进入后续检索、引文或交付，保留旧替身
- **验证** TEST-177，Invoke-AgentCheck knowledge/test/query/test_sdk_envelope.py test_sdk_envelope。

#### Scenario: SC-178 同条件异议

- **WHEN** 合成手册含带明确提示的反向说明、端口别称、模式或互斥表达，以及示例、撤回、疑问、异范围对照
- **THEN** 同条件异议只阻断原结论，不产生引用或记忆，不向模型泄漏未选片。异条件、示例和已撤回信息不干扰
- **验证** TEST-178，Invoke-AgentCheck knowledge/test/query/test_manual_dissent.py test_manual_dissent。

#### Scenario: SC-179 作用域时钟与缓存

- **WHEN** HyDE 或图谱设较短超时、注入动作时钟、预留耗时、共享 SDK 缓存已有回复
- **THEN** 不延长工具超时，保留动作和总截止，逐次读取新响应，缓存与共享客户端行为原样保留
- **验证** TEST-179，Invoke-AgentCheck knowledge/test/query/test_sdk_tool_scope.py test_sdk_tool_scope。

#### Scenario: SC-180 下游截止与作用域

- **WHEN** 工作池注入时钟，执行后复用或清理上下文，或 SDK 完成请求组装前撤权
- **THEN** 下游读取同源时钟与剩余时长，不遗留线程状态，SDK 在 HTTP 发送前复查权限
- **验证** TEST-180，Invoke-AgentCheck knowledge/test/query/test_sdk_scope_clock.py test_sdk_scope_clock。
