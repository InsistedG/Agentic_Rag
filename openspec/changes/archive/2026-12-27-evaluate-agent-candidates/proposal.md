# 安全观测与候选组合评测

## Why

[PRD-001](../../../../docs/prd/PRD-001-agentic-rag-product-assistant.md) 的 B1 场景中，固定路径与候选没有统一的观测与回归门槛。已有决策、路由和记忆题存在重叠，超时和采样也会扭曲分母。需要区分开发验证与准入结论。

## What Changes

为候选决策图增加默认关闭的安全观测。以冻结合成目录对照补查预算，核对每题动作、证据、调用和耗时，合并记忆、故障与系统验证。独立判定本地回归与真实质量门槛。

不得修改已冻结输入、路由、召回与排序算法或业务默认图，不采集问题、正文、原始标识、凭据、模型输入与异常明细。不发送请求到模型、遥测后端或生产服务。未批准部署、推送、数据迁移和默认启用。

## Capabilities

### New Capabilities

- `agent-evaluation` — 安全观测与候选组合评测。

### Modified Capabilities

无。仅限隔离候选。

## Impact

ADR-001、ADR-005、ADR-007、ADR-008、ADR-010、ADR-011、ADR-012。见[启动单](../../../../docs/reviews/phase-7-start.md)与[技术设计](design.md)。

受托复核补入四项已复现的硬门槛回归，限候选判断与隔离体验。详见[启动单 v1.4](../../../../docs/reviews/phase-7-start.md)。
