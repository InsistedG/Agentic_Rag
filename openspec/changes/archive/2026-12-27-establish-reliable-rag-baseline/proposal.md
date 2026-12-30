# Proposal

## Why

[PRD-001](../../../../docs/prd/PRD-001-agentic-rag-product-assistant.md) 以多商品对比与兼容性推理为首要场景。当前查询可能漏掉第二个型号、把重复网页加回重排、把失败当完成，并用截断前的文档评分。直接在这样的对照上引入规划难以解释收益。[源码审计](../../../../docs/SHOPKEEPER_BRAIN_2.0_IMPLEMENTATION_PLAN.md) 的 R1–R12 与 R15 查询诊断部分为本次依据。

## What Changes

**Phase 1 · v1.1 · 2026-12-26 用户已批准本地实施。** 首先冻结基线与替身，再修复原图。保持既有四路拓扑、导入能力和主要响应字段。

- 建立实际 K、无损 ID、可见输入、逐题评分、缺失原因与实验隔离。
- 规范单路计分和重排消费，保留未决对象，限制分支时限和 Web 外发。
- **BREAKING** 凭证与会话绑定，旧会话不能凭号码访问。同会话在途冲突返回 409。现有客户端需要保留服务端凭证。清空重试绑定 Idempotency-Key 与 If-Match，订阅使用独立 task_id，拒绝过期请求跨轮读取。
- 统一同步与 SSE 终态，清空当前会话时撤销会话摘要和片段，限制诊断信息。
- 不做新 Planner、动态选路、ReAct、Mem0、持久化检查点、完整答案核验、外部观测部署、数据迁移或重建索引。

## Capabilities

### New Capabilities

- `evaluation-baseline` — 隔离评测、证据精度与可复核逐题报告。
- `retrieval-baseline` — 既有四路的输入、来源、融合、澄清及失败语义。
- `session-isolation` — 主体归属、消息窗口、摘要更新与清空范围。
- `query-delivery` — 任务互斥、同步和流式终态、诊断与兼容性。

### Modified Capabilities

无。当前仅有 [phase-governance](../../../specs/phase-governance/spec.md) 正式生效。既有业务行为首次纳入规格，使用 ADDED 表达。

## Impact

- 用户可以识别资料不足和系统故障，避免把漏掉的对象当完整对比。新凭证、同源写和会话清除扩大了兼容测试范围。
- 涉及查询节点、FastAPI、共用任务状态、前端、历史与记忆工具、评测和测试。拟沿用现有依赖，使用隔离测试存储。既有索引、原题集、历史报告和原有数据均保留。
- 相关 [架构决定](../../../../docs/adr/README.md) 为 ADR-001 至 ADR-003、ADR-005 至 ADR-012。ADR-004 的动态规划留待后续。
- [启动单](../../../../docs/reviews/phase-1-start.md) 集中列出待批的兼容变化、评测与权限。[设计](design.md) 说明备选方案、文件、风险和回退。[任务](tasks.md) 对应 10 项需求及 30 个可验收场景。批准范围与评审补充见启动单第六节。
