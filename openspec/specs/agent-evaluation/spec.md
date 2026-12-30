# agent-evaluation Specification

## Purpose

为候选决策图增加默认关闭的安全观测。以冻结合成目录对照补查预算，核对每题动作、证据、调用和耗时，合并记忆、故障与系统验证。独立判定本地回归与真实质量门槛。

## Requirements

### Requirement: SPEC-042 安全观测

系统 MUST 按受控字段采集运行、阶段、子任务与工具尝试，导出失败不能改变业务。

关联 PRD-001 与 ADR-001、ADR-005、ADR-007、ADR-008、ADR-010、ADR-011、ADR-012。

#### Scenario: SC-122 白名单与隔离

- **WHEN** 启用、关闭、无效字段、伪造标签及异常
- **THEN** 仅采集受限结构化字段且故障隔离，无全局配置改动
- **验证** TEST-122，Invoke-AgentCheck knowledge/test/query/test_agent_telemetry.py test_telemetry_policy。

#### Scenario: SC-123 跨节点追踪

- **WHEN** 并行工具、追问、失败或补查
- **THEN** 同运行父子关系可核对，开启和关闭的结论、原片和调用相同
- **验证** TEST-123，Invoke-AgentCheck knowledge/test/query/test_agent_telemetry.py test_telemetry_flow。

#### Scenario: SC-124 独立导出

- **WHEN** 慢或失败的导出器、无插件、采样关闭、异常正文
- **THEN** 独立 Provider 只导出安全字段，无后端依赖，异常不外传
- **验证** TEST-124，Invoke-AgentCheck knowledge/test/query/test_agent_telemetry.py test_telemetry_export。

### Requirement: SPEC-043 分组评测

系统 MUST 保持原始题集、映射、输入总数和可比条件，区分模型与替身。

关联 PRD-001 与 ADR-001、ADR-005、ADR-007、ADR-008、ADR-010、ADR-011、ADR-012。

#### Scenario: SC-125 开发集冻结

- **WHEN** 变更标识、指纹、重复输入和保留集标识
- **THEN** 去重口径透明，原始样本不变，开发集不能冒充保留集
- **验证** TEST-125，Invoke-AgentCheck knowledge/test/query/test_agent_benchmark.py test_benchmark_freeze。

#### Scenario: SC-126 逐题配对

- **WHEN** 相同合成目录三档补查
- **THEN** 逐题保留分组、动作、出处、调用、补查和延迟，失败不得剔除
- **验证** TEST-126，Invoke-AgentCheck knowledge/test/query/test_agent_benchmark.py test_benchmark_pairs。

#### Scenario: SC-127 ID 评测

- **WHEN** 重复、超大 ID、空召回、无效映射、异常和空金标
- **THEN** 无损字符串，固定分母和空值分列，真实 RAGAS ID 评分与语义验证分开
- **验证** TEST-127，Invoke-AgentCheck knowledge/test/query/test_agent_id_metrics.py test_agent_id_metrics。

### Requirement: SPEC-044 验收门槛

系统 MUST 分开核对本地指标、真实证据和发布权限，不以缺失值代表通过。

关联 PRD-001 与 ADR-001、ADR-005、ADR-007、ADR-008、ADR-010、ADR-011、ADR-012。

#### Scenario: SC-128 本地系统负载

- **WHEN** 并行与串行、正常和故障、启停观测
- **THEN** 同一负载下统计终态、进度、正文分位、吞吐、调用和失败量
- **验证** TEST-128，Invoke-AgentCheck knowledge/test/query/test_agent_load.py test_agent_load。

#### Scenario: SC-129 质量判据

- **WHEN** 缺失、重复、错分、错误肯定、越界或无法核验
- **THEN** 不漏失败，按硬条件拒绝，真实证据缺失时不得放量
- **验证** TEST-129，Invoke-AgentCheck knowledge/test/query/test_quality_gates.py test_quality_gate。

#### Scenario: SC-130 综合复核

- **WHEN** 路由、业务、记忆、恢复、系统与观测汇总
- **THEN** 分组复验和限制可追溯，默认入口兼容，未验证指标保持缺失
- **验证** TEST-130，Invoke-AgentCheck knowledge/test/query/test_quality_gates.py test_quality_combined。

### Requirement: SPEC-045 候选组合的保守判定与页面复原

候选 MUST 在意图、证据、会话与任务跨层传递中保护原始条件、身份和可恢复性。

关联 PRD-001 与 ADR-003、ADR-007、ADR-008、ADR-010、ADR-011、ADR-012。

#### Scenario: SC-131 适用反证保护

- **WHEN** 同型号、同条件的反向材料含空白变体、缺句号或同片多句，另有异条件、无关型号及撤销说明
- **THEN** 可疑异议不得被忽略后给出确定结论或写入，不把未经核验的片段当引文。仍按适用范围排除确实无关的材料
- **验证** TEST-131，Invoke-AgentCheck knowledge/test/query/test_grading.py test_grade_dissent。

#### Scenario: SC-132 意图、条件和显示字段

- **WHEN** 双屏或复合问题被建议降级，已解析目标与显式模式不一致，或缺口字段含伪造引文和换行
- **THEN** 不得因降级或错配条件发布单项确定答案。伪造的显示字段不能成为可见引文，已知不一致时派发为零。独立语义否决、错引或超时不得通过重送同一草稿取得肯定或写入资格
- **验证** TEST-132，Invoke-AgentCheck knowledge/test/query/test_decision_service.py test_decision_service_constraints。

#### Scenario: SC-133 多轮页面的版本保护

- **WHEN** 补充 120Hz 的设备条件、刷新、从旧页面提交更早代次的同步或流式查询
- **THEN** 页面能恢复有效目标，旧代次不得向新会话发起查询、覆盖记忆或读取新答案。默认入口及原调用者保持兼容
- **验证** TEST-133，Invoke-AgentCheck knowledge/test/query/test_memory_preview.py test_memory_preview_generation。

#### Scenario: SC-134 中断中的运行重连

- **WHEN** 恢复者持有进行中租约时断开，随后尝试接管，或终态已更新
- **THEN** 页面提供受控恢复操作。原租约有效时不得抢占，冲突时重读快照。过期后可完成且工具和副作用不重复
- **验证** TEST-134，Invoke-AgentCheck knowledge/test/query/test_recovery_preview.py test_recovery_page_running。
