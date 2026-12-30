# Phase 7.44 · 真实 BGE 到同步与 SSE 交付

2026-12-27，Codex 根据[本轮委托](delegation-2026-12-27.md)独立批准本地实验。开发树 codex/agentic-rag，基线 5962915，上一核验版本 31b2aee。已复核编号与真实链路，未更改 ADR。关联 PRD-001、ADR-005、006、007、010、012。

[提案](../../openspec/changes/archive/2026-12-27-verify-bge-answer-delivery/proposal.md) · [设计与回退](../../openspec/changes/archive/2026-12-27-verify-bge-answer-delivery/design.md) · [规格](../../openspec/changes/archive/2026-12-27-verify-bge-answer-delivery/specs/bge-answer-delivery/spec.md) · [逐文件任务](../../openspec/changes/archive/2026-12-27-verify-bge-answer-delivery/tasks.md)

## 范围与判据

沿用 [7.42](../evaluations/phase-7.42-bge.md) 的五题、45 片、9 目标与金标，不改阈值。新增 D3 一条冻结假设，只用于补查。每种传输依次核对 D1 不可行、D2 可行、D3 未知、D5 冲突、A1/B2 接口事实，预期引用分别 4、4、3、5、2，全部首轮向量命中。各模式各 18 次首轮向量检索，另有一次 D3 HyDE，补查后无进展停止。每次重排五片，工具、重排和引用任一异常阻断。SSE 仅进度和安全元数据可在终态前出现。两种传输的答案与来源须一致。

只变更 knowledge/test/query 内任务表所列文件，按 RED、GREEN、回归实施。新增 docs/evaluations/phase-7.44-delivery.md、docs/reviews/phase-7.44-end.md，更新导航和交接。两套目录分别运行本机权重交付实验与基础、扩展回归，核对稳定字段与 OpenSpec。使用进程内 HTTP，不新增页面。真实模型仅限本机 BGE，规划、假设生成、存储和索引仍为替身。生产准入与 TASK-065 保持独立。
