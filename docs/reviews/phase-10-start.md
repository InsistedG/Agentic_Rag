# Phase 10 · 真实效果评测与性能优化

2026-12-28，用户已明确启动。依[受托流程](delegation-2026-12-27.md)代办启动与验收。独立树 codex/agentic-rag，596291512，初始 git status --short --branch -uall 共 1472 行。沿用真实 DeepSeek Flash、BGE、VMware 和合成测试问题权限。PRD-001 B1，ADR-006 至 012，SPEC-043、044、148、149。基线见 [Phase 9](phase-9-end.md)。

[提案](../../openspec/changes/archive/2026-12-28-measure-live-agent/proposal.md) · [增量](../../openspec/changes/archive/2026-12-28-measure-live-agent/specs/live-agent-evaluation/spec.md) · [预登记](../../openspec/changes/archive/2026-12-28-measure-live-agent/design.md) · [逐项计划](../../openspec/changes/archive/2026-12-28-measure-live-agent/tasks.md)。受托批准 TASK-562 至 567 的本机实现、开发组验证、一次留出评测及回归。保持主应用、索引、历史数据、记忆与旧评测不变，不推送、不迁移、不发布。性能试验限定单并发，禁止以真实用户问题调试。未通过准入时保留原行为，回退只需不启用内部候选。
