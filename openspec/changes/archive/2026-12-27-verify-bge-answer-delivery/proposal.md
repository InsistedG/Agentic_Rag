# Phase 7.44 · 检查真实排序与最终回答

## Why

Phase 7.42 的排序实验止于 grade 和 verdict。候选服务还包含补查、核验、引用投影和两种传输。未知结论有可能掩盖一次补查失败。

## What Changes

- 在显式本机实验中增加五道冻结问题到工作台同步及 SSE 的进程内核验。
- 拦截越界请求、模型降级、错误引用和提前公开。保留现有无参数实验口径和默认图。

## Capabilities

### New Capabilities

- `bge-answer-delivery`：真实 BGE 结果经候选闭环到达唯一终态。

## Impact

仅限测试工具和工程记录。沿用 PRD-001、ADR-005、ADR-006、ADR-007、ADR-010、ADR-012。
