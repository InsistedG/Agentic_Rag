# Phase 7.70 · 核验同一手册原片内不同显示模式的独立陈述

2026-12-27，Codex 依据[委托](delegation-2026-12-27.md)受托批准以下本地范围。用户未亲自验收。

[提案](../../openspec/changes/archive/2026-12-27-grade-coexisting-display-modes/proposal.md) · [设计](../../openspec/changes/archive/2026-12-27-grade-coexisting-display-modes/design.md) · [增量](../../openspec/changes/archive/2026-12-27-grade-coexisting-display-modes/specs/coexisting-display-modes/spec.md) · [任务](../../openspec/changes/archive/2026-12-27-grade-coexisting-display-modes/tasks.md)

PRD-001 B1、ADR-006、007、010、012，SPEC-110，SC/TEST-357 至 359，TASK-389 至 392。

以本机 7.69 为父，仅验证后建立 codex/agentic-rag-mode-paragraphs-verified 本机版本，不推送。

在候选服务增加服务端显式选项 read_mode_paragraphs，默认关闭。只处理同一型号、同一双屏属性、明确显示条件、每句独立且全片满足规范的直接陈述。在评分和来源回查中使用同一判断。既有单句筛选、原始语料、检索、排序、旧服务、所有已运行网页、模型、默认行为、依赖与预算均保持不变。

先用既有 grade 基线与固定合成反例对照。每句必须是同一目标的规范直接陈述或可由现有规则确认的异模式直接陈述，沿用既有说明书和附录标记。未知句、撤回、额外条件、问句、混入改写和跨型号不能借新规则作证。保留整片摘要及每条原句坐标，正反不合并为单侧答案，未选中证据只能阻断。复验 60Hz 支持和 75Hz 否定按两种顺序、合片与分片、两种传输给出相同结论，核对每题四项引文、同一原片号及拒绝错用。测试只用合成输入、真实 ASGI 和候选图，模型与存储为替身。关闭新选项或回退 7.69。
