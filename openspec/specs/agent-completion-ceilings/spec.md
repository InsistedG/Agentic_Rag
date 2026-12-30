# agent-completion-ceilings Specification

## Purpose

结构化模型和受控检索工具发起同步生成时，独立设置一次请求的输出 token 上限，保留原有更小值，拒绝透传覆盖。字节预算、截止与回复完整性另行校验，不能推导账单和真实模型表现。

## Requirements

### Requirement: SPEC-080 限制候选 Agent 发给模型的单次生成上限

系统 MUST 在受控的同步 Chat Completions 中给每次请求单独指定正整数输出 token 上限。结构化模型以本次 reply 数值为上限，HyDE 与图谱抽取为 2048，同时保留更小的已配置限制。拒绝可能覆盖上限的透传参数。保留后验字节和完整性校验，不能把 token 上限当成字节数、实际用量或费用。

关联 PRD-001、ADR-005、ADR-009、ADR-010、ADR-012。

#### Scenario: SC-260 结构化生成上限

- **WHEN** 真实同步 SDK、普通和 JSON 模式、并发复用、已有较小或非法上限及额外覆盖参数
- **THEN** 最终请求仅有一个与本次上限相符的参数，异常限制在网络前拒绝。无共享实例污染，原有超时、取消、单次尝试与完整答案要求继续成立。
- **验证** TEST-260，test_sdk_generation_cap。

#### Scenario: SC-261 检索工具生成上限

- **WHEN** 受控 HyDE 和知识图谱工具使用真实 SDK 发起模拟 HTTP 请求，含更小上限和额外覆盖参数，收到截断或超长回复
- **THEN** 两种工具的实际请求都受限，保留图谱 JSON 要求和当前调用记账。禁止无效回复进入后续检索。
- **验证** TEST-261，test_tool_generation_cap。
