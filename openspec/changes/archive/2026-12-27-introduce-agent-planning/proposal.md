# Proposal

## Why

[PRD-001](../../../../docs/prd/PRD-001-agentic-rag-product-assistant.md) · Phase 3。现有 query_app 在已有追问或失败答复时直接输出，其余固定四路。固定图的每轮调用默认只有一个 root，缺少跨商品依赖。B1 需要区分单品查参、缺项与整链路取证。

## What Changes

简单事实缩短检索路径，多商品问题按必要条件拆分，只有通过校验且前置满足的动作才能调用底层工具。

不改默认图、原接口、历史、提示和依赖，不发布动态检索产生的商品结论。禁止外发、真实模型和数据库操作。补查、答案核验、长期记忆和恢复留在后续阶段。

## Capabilities

### New Capabilities

- `agent-planning` — 影子路由、结构化计划与动态检索。

### Modified Capabilities

无。仅新增受控候选。

## Impact

ADR-001、ADR-002、ADR-003、ADR-004、ADR-005、ADR-006、ADR-012。独立候选复用 Phase 2 的 Registry、Executor、Client 适配、EvidencePool、局部重排和服务端代次检查。宿主先解析实体和目标事实，路由只判路径。规则限定非事实直答、缺项和复杂条件，模型仅对未决意图给结构化建议。模型拟定任务和依赖，程序拼装一项事实对应的检索参数。Fast 跳过 Planner。LangGraph Send 按就绪波次派发，只返回本任务结果，稳定归并后再派下一波。相比串行执行增加了依赖校验和同步开销，避免不同分支并发扣同一份配额。总时限不重置。

见[启动单](../../../../docs/reviews/phase-3-start.md)及[设计](design.md)。
