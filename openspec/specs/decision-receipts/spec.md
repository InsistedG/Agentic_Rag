# decision-receipts Specification

## Purpose

使用多轮宿主真实终态中的已完成阶段，在核验过的答案旁保留可展开的补查、核验和原片条数。提供可编辑的 D4、D3、D5 双屏示例，发送由用户主动触发。

## Requirements

### Requirement: SPEC-051 在多轮页查看补查与核验过程

候选系统 MUST 使用多轮宿主真实终态中的已完成阶段，在核验过的答案旁保留可展开的补查、核验和原片条数。提供可编辑的 D4、D3、D5 双屏示例，发送由用户主动触发。

关联 PRD-001、ADR-007、ADR-009、ADR-010、ADR-012。

#### Scenario: SC-159 终态与核验明细

- **WHEN** D2 首轮可行、D4 补查后否决、D3 缺证、D5 冲突、失败及畸形进度
- **THEN** 仅核验终态展示明细，白名单投影并限制轮次，核对真实同步与 SSE 结果。缺字段、错序、异常和非事实路径无错误标注
- **验证** TEST-159，Invoke-AgentCheck knowledge/test/query/test_decision_receipt.py test_receipt。

#### Scenario: SC-160 可编辑示例

- **WHEN** 点击 D4、D3 或 D5，存在用户草稿、忙碌、身份过期或重置会话
- **THEN** 三种接法可编辑，不直接派发、不改设备。保留已有草稿和既有禁用条件，初始页面和手机布局可见
- **验证** TEST-160，Invoke-AgentCheck knowledge/test/query/test_decision_examples.py test_example。
