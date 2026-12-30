# Phase 21 · 长片尾部证据与原句重排保护

2026-12-29 UTC，v1。[本次委托](delegation-2026-12-27.md)明确覆盖阶段启动、人工审核和验收，Codex 受托独立复审。独立工作树 codex/agentic-rag，HEAD 596291512d501ca633f84f9c3893fff30e5e7056，启动前含分支 1825 行（包含全部未跟踪文件），暂存空，保留既有修改。[上期验收](phase-20-end.md)。

PRD-001 B1，Accepted ADR-003、004、005、006、007、009、010、012。SPEC-161，SC/TEST-584 至 590，TASK-654 至 660。

保留模型计划、混合召回、RRF 与整片 BGE。只在符合独立性检查的双 embedding 初轮中，为每个授权片段选一条可回查的完整原文行，追加一组有界本地 BGE 短句对照。每槽至多把一个候选提前，原有的已归属集合不缩水。满额时仅能用同槽且已确认的原片替换未通过归属核验的末位候选。实测记录两种输入的分词边界、成本和六阶段位置。比较整问、分问和加保护后的表现。仅限内部入口，默认不变。

已核对 PRD-001、ADR-006、009、010、012、SPEC-158 至 160、真实 AgentGraph.rank、LiveEvidence 归属、控制器补查与 FlagEmbedding 1.4.0 的 512 token 规则。上一期 17668 项基础通过，真实页已恢复。用户委托允许此有界的本机实验和虚拟机只读核查。无外部生成和付费，保留已封存实现及上期否决。验收页按轮次、题目、槽位展示整片和短句覆盖、保留变化、附加成本和未覆盖事项。回退仅停用内部入口并恢复原问答服务。

[提案](../../openspec/changes/archive/2026-12-30-protect-reranking-with-grounded-passages/proposal.md) · [设计、冻结、判据和回退](../../openspec/changes/archive/2026-12-30-protect-reranking-with-grounded-passages/design.md) · [增量规格](../../openspec/changes/archive/2026-12-30-protect-reranking-with-grounded-passages/specs/grounded-passage-reranking/spec.md) · [逐项任务及验证](../../openspec/changes/archive/2026-12-30-protect-reranking-with-grounded-passages/tasks.md)

**受托批准启动。** 独立核对编号、增量场景和变更范围，OpenSpec 严格检查 130/130 通过。按上述 7 项实施，逐项先观察有效失败，阶段验收另行记录。
