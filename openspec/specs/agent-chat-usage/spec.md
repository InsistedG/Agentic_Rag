# agent-chat-usage Specification

## Purpose

按受控模型预算的预留次数核对同步 Chat Completions 的用量回报。全部覆盖后显示三项 Token 合计，费用与缺项保持未知。仅保留本轮数字，不因观测故障影响业务或发布。

## Requirements

### Requirement: SPEC-082 核对候选查询每轮模型回报的 Token 用量

系统 MUST 在单轮 Budget 中提供独立的 chat_usage() 快照，仅核对本轮受控同步 Chat Completions 原始回包的三项用量。保留预留与有效回报次数，全部预留都有合法回报且至少一次才展示合计，缺项保持未知。HTTP 失败、截断、无用量和未知价格不猜数。不改变模型行为、原始预算、对外字段和上线门槛。

关联 PRD-001、ADR-005、ADR-009、ADR-010、ADR-012。

#### Scenario: SC-264 完整回报与未知用量

- **WHEN** 受控结构化调用实际生成了 HTTP 回包，含正常、空、非整数、负数、合计不符、响应缺失与并发
- **THEN** 仅统计协议中完整且可验证的 prompt_tokens、completion_tokens、total_tokens。无数据或覆盖不全时三项合计均为 None。费用恒为 None。原有保守退出不变。
- **验证** TEST-264，test_chat_usage。

#### Scenario: SC-265 多轮规划与工具共用统计

- **WHEN** 同一候选运行经过规划、HyDE、增量规划及图谱抽取，使用 SDK 和内存传输，分别提供或移除一份用量回报
- **THEN** 正确流程得到四条原片。验收核对独立捕获的请求数与合计。缺一份回报保持未知，不能改变答案。并发运行隔离，不纳入向量、重排和成本。
- **验证** TEST-265，test_chat_usage_workflow。
