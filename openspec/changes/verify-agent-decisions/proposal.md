# Proposal

## Why

[PRD-001](../../../docs/prd/PRD-001-agentic-rag-product-assistant.md) · 在影子路径中，4 份不同来源只能证明发生过检索，不能证明扩展坞能同时输出。原固定路径的增量还可能早于核验到达。

## What Changes

将多商品判断拆成必要事实，只让用户看到可追溯的核验结果或保守说明，并对候选的取证与修正次数设置运行上限。

默认 query_app、已有 API、正式历史与真实模型均不切换。独立回环页仅使用合成资料及内存。长期记忆、持久恢复、真实质量和费用评测分别留待后续。禁止外发、导入、修改既有题集、发布和提交。

## Capabilities

### New Capabilities

- `verified-decisions` — 证据闭环、补查与核验后发布。

### Modified Capabilities

无。独立候选。

## Impact

ADR-001、ADR-002、ADR-004、ADR-005、ADR-006、ADR-007、ADR-009、ADR-010、ADR-012。见[设计](design.md)与[启动单](../../../docs/reviews/phase-4-start.md)。
