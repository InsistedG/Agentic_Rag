# Proposal

## Why

[PRD-001](../../../../docs/prd/PRD-001-agentic-rag-product-assistant.md) 主场景中，单轮判断无法把缺失型号与下一轮补充绑定。旧摘要和语义片段缺少可核对的逐字段撤回和授权版本，直接启用用户画像有跨会话风险。

## What Changes

为 B1 提供限域的多轮记忆。保留当前配置、补充、更正和撤回。每轮重新检索商品事实，模型假设与旧答案永远不能替代原片。

不改变旧查询路由、正式默认图和长期画像设置。不得调用付费服务、启用外部遥测、迁移、写入真实 MongoDB 或 Milvus、提交或发布。Mem0 版本与许可单列评估，依赖限临时目录。

## Capabilities

### New Capabilities

- `layered-memory` — 对话延续、纠错与受控遗忘。

### Modified Capabilities

无，独立候选。

## Impact

ADR-002、ADR-008、ADR-009、ADR-010、ADR-012。见[设计](design.md)与[启动单](../../../../docs/reviews/phase-5-start.md)。
