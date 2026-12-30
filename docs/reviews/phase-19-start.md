# Phase 19 · 强语义基线上的精确约束与缺对象澄清

2026-12-29 UTC，v1。[本次委托](delegation-2026-12-27.md)明确覆盖阶段启动、人工审核和验收，Codex 受托独立复审。独立工作树 codex/agentic-rag，HEAD 596291512d501ca633f84f9c3893fff30e5e7056，启动前含分支 1770 行（包含全部未跟踪文件），暂存空，保留既有修改。[上期验收](phase-18-end.md)。

PRD-001 B1，Accepted ADR-003、005、006、007、009、010、012。SPEC-159，SC/TEST-568 至 575，TASK-638 至 645。

增加可独立调用的内部复核候选，保留 Phase 13 的提示、模型标签、工具图和核验发布，仅在狭窄的可证明场景判读或拒绝。补充选品前澄清、双款和模型失败测试。离线重放两个已封存的复核题组，展示逐句变化及保留的错误。

基线基础 16520 通过，插件 456、启动器 441 通过。已核对 ScopedEvidence、LiveRun、LiveGraph、LiveEvidence、发布器、两组封存标签与现行 SPEC-153 至 158。验收分开看两组 48 问，原来各 43、44 问通过，候选每组至少 46 问与 22 整对，不得新增损失、误肯定、错误限制或单边冲突。另作 500 组以上独立变换及故障注入。用户可在报告中看原句、同一票如何被判读、改对和未解决的问法。使用隔离 Python 与本机页面，原问答入口保持运行。禁止新增 DeepSeek 请求、写业务数据和改动历史协议。回退停用候选及其静态报告。

[提案](../../openspec/changes/archive/2026-12-30-preserve-scoped-review-with-constraint-checks/proposal.md) · [设计、冻结、判据和回退](../../openspec/changes/archive/2026-12-30-preserve-scoped-review-with-constraint-checks/design.md) · [增量规格](../../openspec/changes/archive/2026-12-30-preserve-scoped-review-with-constraint-checks/specs/scoped-constraint-review/spec.md) · [逐项任务及验证](../../openspec/changes/archive/2026-12-30-preserve-scoped-review-with-constraint-checks/tasks.md)

**受托批准启动。** 独立核对编号、增量场景和变更范围，OpenSpec 严格检查 128/128 通过。按上述 8 项实施，逐项先观察有效失败，阶段验收另行记录。
