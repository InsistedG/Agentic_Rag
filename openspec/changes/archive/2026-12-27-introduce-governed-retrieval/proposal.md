# Proposal

## Why

[PRD-001](../../../../docs/prd/PRD-001-agentic-rag-product-assistant.md) 的多商品兼容性问题需要把同一份手册中不同设备、不同版本的限制分别保留下来。[Phase 1 已验收](../../../../docs/reviews/phase-1-end.md)的固定四路图能做单轮去重，但还没有跨任务的命中记录、派发前统一授权或可重放的并行合并规则。

## What Changes

**Phase 2 · v1.0 · 待启动审批。** 建议增加一条由服务端显式装配、仅在隔离验证中启用的候选路径。保留原图节点名、边和默认入口。

- 用分层 State、Pydantic 和 LangGraph Reducer 合并本轮的尝试、证据与来源，验证并发顺序、冲突和重复事件。
- 只登记已有的向量、HyDE、图谱和 Web 四种只读检索，统一授权、参数、并发、次数、截止时间、清理及脱敏计量。Web 默认关闭。
- 在一次运行内统一证据身份，按子任务独立融合及重排。用冻结的多任务、多轮输入检验对象覆盖与反证保留。实际聊天仍只派发一轮固定检索。
- 把结果转换回现有字段，逐题比对实际入模内容、分支状态和业务动作。由 Codex 验证后打开独立的模拟聊天页，供用户试用。
- 不开启真实服务、模型或观测导出，不改公共接口、历史、记忆、导入和索引。路由、Planner、ReAct、事实判断、核验发布与持久化恢复保留给后续阶段。

## Capabilities

### New Capabilities

- `retrieval-state` — 版本化检索状态、写入边界与确定性合并。
- `retrieval-tools` — 只读工具准入、资源控制、Local 与 MCP 适配和结果语义。
- `evidence-pool` — 运行内证据身份、轨迹、子任务排名与跨对象候选选择。
- `retrieval-projection` — 新结果到旧查询链路的兼容转换、隔离计量与等价验证。

### Modified Capabilities

无。沿用[检索](../../../specs/retrieval-baseline/spec.md)、[评测](../../../specs/evaluation-baseline/spec.md)、[交付](../../../specs/query-delivery/spec.md)和[会话](../../../specs/session-isolation/spec.md)正式要求。若要改变既有行为或切换默认路径，须明确列出差异并复审。

## Impact

采用 [ADR-002](../../../../docs/adr/ADR-002-agent-state-management.md)、[ADR-005](../../../../docs/adr/ADR-005-tool-registry-execution.md)、[ADR-006](../../../../docs/adr/ADR-006-evidence-pool-fusion.md)，按 [ADR-012](../../../../docs/adr/ADR-012-observability-evaluation.md) 评估本地观测字段。代价是过渡期维护两套装配，增加输入校验和内存开销。更小方案仅冻结基线并验证状态合并，暂不能验证工具治理和证据选择。默认替换的风险在于直接影响现有查询，并且没有真实数据对照。

[启动单](../../../../docs/reviews/phase-2-start.md)列出授权边界及通过条件。[设计](design.md)列出文件、风险和回退。[任务](tasks.md)与[执行计划](../../../../docs/plans/2026-12-27-governed-retrieval.md)按场景组织。本次仅申请本地实现与隔离验证。
