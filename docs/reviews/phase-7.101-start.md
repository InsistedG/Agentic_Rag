# Phase 7.101 · 修复 Markdown 标题遮蔽全称显示异议的误判

2026-12-27，Codex 依据[委托](delegation-2026-12-27.md)受托批准以下本地范围。用户未亲自验收。

[提案](../../openspec/changes/archive/2026-12-27-preserve-universal-manual-objections/proposal.md) · [设计](../../openspec/changes/archive/2026-12-27-preserve-universal-manual-objections/design.md) · [增量](../../openspec/changes/archive/2026-12-27-preserve-universal-manual-objections/specs/universal-manual-heading/spec.md) · [任务](../../openspec/changes/archive/2026-12-27-preserve-universal-manual-objections/tasks.md)

PRD-001 B1，ADR-006、007、008、010、012，SPEC-141，SC/TEST-453 至 455，TASK-516 至 519。

以上版 7.100 为父，增加本机 codex/agentic-rag-manual-scope-verified。须通过配对复验、两侧全量离线及插件回归、OpenSpec、空仓恢复。独立评测、生产成本和准入结论仍保留待验证。

限定在 B1 候选评分器，复用已存在的同型号标题、正文起点和来源核对。全称异议只阻断单侧判断，不产生直接证据，不改变直接引用开关、原片、语义裁判、导入器或页面。仅合成资料，不接入外部服务或真实记录。

标题只在元数据、正文首行、目标型号以及精确空行全部匹配时作为结构处理。异议检查需要保留原片标题，不能通过丢弃每一行的上下文解决。直接引文仍受原开关约束，异议不依赖开关。覆盖普通段落、已选和未选片、模式与四个角色、反向极性、错误或带条件的标题、示例、疑问、遗忘及会话重问。原有通用异议和同频异议判据不放宽。

实际分块前后同条件的结论须一致。两种传输均保留其余三条可核实原片，不得保存受影响的接法或在重问时复用。撤回、其他版本、未决原片不产生越权引用。保留独立决定性反证。回退时停用受影响的候选查询并人工核对对应手册，不可将上版的单侧结果用作放行依据。
