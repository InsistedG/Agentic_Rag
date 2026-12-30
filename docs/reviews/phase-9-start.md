# Phase 9 · 真实执行恢复与系统可靠性

2026-12-28，用户明确要求进入 Phase 9。依据[受托审核](delegation-2026-12-27.md)在 codex/agentic-rag 工作树、596291512 基点、1454 行初始状态上按启动与验收两节点推进。范围为独立真实手册宿主的生产可靠性机制。PRD-001 B1、ADR-002、008 至 012，沿用既有真实 DeepSeek、BGE、VMware、Mem0 验证权限，不接生产流量。无外部发布、迁移、原环境升级、提交、推送或虚拟机改造。

[提案](../../openspec/changes/archive/2026-12-28-recover-live-agent/proposal.md) · [增量规格](../../openspec/changes/archive/2026-12-28-recover-live-agent/specs/live-run-recovery/spec.md) · [方案与风险](../../openspec/changes/archive/2026-12-28-recover-live-agent/design.md) · [任务及验证映射](../../openspec/changes/archive/2026-12-28-recover-live-agent/tasks.md)。TASK-553 至 561，SC/TEST-483 至 491。批准本地可逆实现及隔离故障测试，保留旧入口行为。

基线见 [Phase 8](phase-8-end.md)。本轮启动前快查真实可用，未复现旧进程 503。MongoDB 为独立单机，未开多文档事务，优先验证后继续使用 SQLite。验收要求跨进程不重复已完成模型及工具、未确定状态安全中断、跨主体拒绝、无明文泄漏、无重复副作用、页面刷新接续和取消有效。延用上一阶段三道冻结开发题及原片回查，不宣称质量提升。失败退回普通入口，关闭恢复选项，保留到期清理。
