# Phase 7.74 · 核对同一条 Markdown 原片中的双频证据能否完整交付

2026-12-27，Codex 依据[委托](delegation-2026-12-27.md)受托批准以下本地范围。用户未亲自验收。

[提案](../../openspec/changes/archive/2026-12-27-deliver-markdown-mode-evidence/proposal.md) · [设计](../../openspec/changes/archive/2026-12-27-deliver-markdown-mode-evidence/design.md) · [增量](../../openspec/changes/archive/2026-12-27-deliver-markdown-mode-evidence/specs/markdown-mode-delivery/spec.md) · [任务](../../openspec/changes/archive/2026-12-27-deliver-markdown-mode-evidence/tasks.md)

PRD-001 B1、ADR-006、007、010、012，SPEC-114，SC/TEST-369 至 371，TASK-405 至 408。

以上版 7.73 为父，仅增加本机 codex/agentic-rag-markdown-delivery-verified，不推送。

新增独立 --markdown-delivery。复用 7.73 冻结的 35 片和八题、14 个首轮目标，另加 D3 75Hz 的固定 HyDE 补查。仅在进程内客户端和独占临时库用本机 CPU BGE，固定 SamplePlanner。通过真实候选图、核验与 HTTP 路由检查同步和 SSE，保留原命令、页面、默认配置、公共契约和权限。未触及真实资料、外部服务或已运行的预览。

每种传输各八题，D1、D2、D3、D5 在 75Hz 依次不可行、可行、缺证、冲突，四种 60Hz 均可行。逐题检查进度、终态、原句、片号、来源与检索目标。每组 33 次检索、165 条实际命中、正文 32 处引用、31 条按原片去重的来源。D3 仅 75Hz 补查一次，D5 必须在同一原片上保留正反两句。另测同一会话 D5 在 75→60→75 时交替同步与 SSE，12 次检索、60 条命中、14 处正文引用、12 条来源。失败保留分母且退出非零，模型串行运行，两份目录独立复验。回退到 7.73。
