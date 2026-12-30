# Phase 7.66 · 测量候选数量超过召回上限时的漏证风险

2026-12-27，Codex 依据[委托](delegation-2026-12-27.md)受托批准以下本地范围。用户未亲自验收。

[提案](../../openspec/changes/archive/2026-12-27-measure-retrieval-distractors/proposal.md) · [设计](../../openspec/changes/archive/2026-12-27-measure-retrieval-distractors/design.md) · [增量](../../openspec/changes/archive/2026-12-27-measure-retrieval-distractors/specs/retrieval-distractors/spec.md) · [任务](../../openspec/changes/archive/2026-12-27-measure-retrieval-distractors/tasks.md)

PRD-001 B1、ADR-005、006、007、012，SPEC-106，SC/TEST-345 至 347，TASK-373 至 376。

保持隔离运行，仅本机 7.65 分支为父，独立恢复后允许新增 codex/agentic-rag-distractors-verified 本机分支。不对外发布。

仅在独立 Milvus Lite 离线命令显式开启 --distractors，固定九题、原金标和首轮向量计划。对照每型号 5 片与 15 片。共用原片向量，同一 CPU BGE-M3 编码、Milvus Lite 实查和 BGE 实时重排，使用原 ToolRun、AgentGraph.rank 和 grade。不开启补查或模型规划，不改业务路由、提示、权重、阈值、既有实验或页面。

每份手册附加 10 条同型号干扰，覆盖其他频率、分辨率或操作说明。冻结原 45 片与 90 个新字符串编号。每组九题、34 个目标、34 个必需原片出现位置（D3 在 75Hz 为空，D5 在 75Hz 须正反两片）。按实际型号与条件逐项目核对。原库每次 5 个命中，扩展库每次取 10 个，复核 SDK 原片、实际融合、入选与引用。保留失败分母。实验验收要求故障可检测、两组均有完整可复验的真实数据。质量通过另需全题结论一致、必需原片全覆盖且无额外引用，否则命令返回非零并保留风险记录。不得根据结果修改题集或降低门槛。移除参数即回退。
