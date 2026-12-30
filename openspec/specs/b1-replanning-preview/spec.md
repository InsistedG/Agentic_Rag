# b1-replanning-preview Specification

## Purpose

在多轮页提供一组可编辑的跨渠道双屏问句，实际运行现有控制器的两轮补查，保留当前完整判据和设备范围。用户能对照原片核验不同型号下补查范围的变化。

## Requirements

### Requirement: SPEC-058 多轮页的跨渠道取证与二次补查

候选系统 MUST 在多轮页提供一组可编辑的跨渠道双屏问句，实际运行现有控制器的两轮补查，保留当前完整判据和设备范围。

关联 PRD-001、ADR-003、ADR-004、ADR-005、ADR-006、ADR-007、ADR-008、ADR-010、ADR-012。

#### Scenario: SC-187 新屏幕与原片

- **WHEN** 双屏问句使用 S5 和 S6，含待补、混搭、顺序交换和不适用模式
- **THEN** 仅多轮会话的完整屏幕对生效，S5 仅 HyDE、S6 仅 KG 能返回对应手册，原目录与其他入口不变
- **验证** TEST-187，Invoke-AgentCheck knowledge/test/query/test_replan_catalog.py test_replan_catalog。

#### Scenario: SC-188 真实增量执行

- **WHEN** 合成目录在各轮各自返回独立资料，或故障、撤销和预算不足
- **THEN** D2 按 4、2、1 次工具逐轮补齐并只重规划 S6，不新增目标。禁用或缺少原片时不肯定，不写错误配置，确认新条件可提前终止
- **验证** TEST-188，Invoke-AgentCheck knowledge/test/query/test_replan_execution.py test_replan_execution。

#### Scenario: SC-189 试填与显示

- **WHEN** 多轮页显示可编辑样例，补充型号、刷新率或分辨率
- **THEN** 以独立试填入口呈现新组合，旧草稿与按钮保持，试填无自动提交，待补仅放行完整屏幕对，核验过程只根据实际事件呈现
- **验证** TEST-189，Invoke-AgentCheck knowledge/test/query/test_replan_page.py test_replan_page。

#### Scenario: SC-190 多轮交付

- **WHEN** 经同步与 SSE 提问、补充、再次查询或更正，存在迟到订阅、资料撤回或会话变化
- **THEN** 核对工具调用、引用归属、重规划事件和可写范围，旧结果不得跨会话或在状态变化后交付
- **验证** TEST-190，Invoke-AgentCheck knowledge/test/query/test_replan_delivery.py test_replan_delivery。
