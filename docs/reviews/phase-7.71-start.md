# Phase 7.71 · 用实际 Markdown 切片核验双屏说明

2026-12-27，Codex 依据[委托](delegation-2026-12-27.md)受托批准以下本地范围。用户未亲自验收。

[提案](../../openspec/changes/archive/2026-12-27-bind-display-manual-heading/proposal.md) · [设计](../../openspec/changes/archive/2026-12-27-bind-display-manual-heading/design.md) · [增量](../../openspec/changes/archive/2026-12-27-bind-display-manual-heading/specs/display-manual-heading/spec.md) · [任务](../../openspec/changes/archive/2026-12-27-bind-display-manual-heading/tasks.md)

PRD-001 B1、ADR-006、007、010、012，SPEC-111，SC/TEST-360 至 362，TASK-393 至 396。

以本机 7.70 为父，验证后只建立 codex/agentic-rag-display-manual-verified 本机版本，不推送。

只扩展显式 read_mode_paragraphs 模式。在本地候选评分及来源回查中，允许严格匹配证据标题与正文开头的一级标题「# 型号 手册」，仅限同一型号双屏目标。保留原文、坐标、摘要、已存在的版本和标题限制。导入、分块、存储、默认关闭逻辑、服务接口、模型和已开放页面均不变。

先用真实 DocumentSplitNode.process 在无备份路径的合成 Markdown 上得到切片，按原题目标验证。沿用 CATALOG_MODEL 约束目录型号。只有标题逐字等于预期且原片以该标题和两个换行起始时，才核验余下所有独立规范陈述。拒绝标题错位、标题附加条件、示例、撤回、子章节、分段编号、正文改写、表格、错版本和未选中直接作证。首句与末句保留整片坐标。使用现行工作台工厂、真实图和合成模型及存储，核对两种传输均按 75→60→75 切换，四个型号各一条可追踪依据。旧语料、开关关闭与缺证场景均做对照。关闭 read_mode_paragraphs 或回退至 7.70。
