# Phase 7.102 · 核对指定频率下的手册首句和折行限制

2026-12-27，Codex 依据[委托](delegation-2026-12-27.md)受托批准以下本地范围。用户未亲自验收。

[提案](../../openspec/changes/archive/2026-12-27-respect-scoped-manual-notices/proposal.md) · [设计](../../openspec/changes/archive/2026-12-27-respect-scoped-manual-notices/design.md) · [增量](../../openspec/changes/archive/2026-12-27-respect-scoped-manual-notices/specs/scoped-manual-notices/spec.md) · [任务](../../openspec/changes/archive/2026-12-27-respect-scoped-manual-notices/tasks.md)

PRD-001 B1，ADR-006、007、008、010、012，SPEC-142，SC/TEST-456 至 458，TASK-520 至 523。

以上版 7.101 为父，增加本机 codex/agentic-rag-manual-notices-verified。需要按固定口径配对、全量基础及插件回归、OpenSpec 与空仓复核。生产准入、真实语义和保留集结论不变。

只修复 B1 显示目标中未决原片的指定模式异议路径。沿用上版标题识别。复用现有提示、问答、示例与撤回规则，在折行时保留紧邻的明确范围、否定和疑问，不消去其他段落中的独立证据。保留非显示目标、全称路径和表格处理，禁止改变直接证据资格、公开协议、输入资料、分块或记忆开关。

在适用来源已经核实后，共用规范手册正文的起点。仅在异议副本上进行模式分隔符及提示词识别。明确的仅限、仅适用于、只限、并非、疑问和尾部限定与被折行的陈述不可拆开用于阻断。同一行仍可跨行拼合为完整陈述，多个独立的有效说明仍要检查。原有真冲突、其他设备独立反证、原片绝对坐标与摘要保持可复核。

锁定 36 次输入，覆盖 D1、D2，是否经真实分块，及真实声明、示例、注意、撤回、疑问、示例结束、假设、问答、海外版换行九种正文。每份资料在有无规范标题时需得到相同判定。只有真实声明、注意、示例结束后的独立陈述及独立问答阻断。补充不同角色、已选和落选、相邻行限制、实际同步与 SSE 更正和重问。回退时暂停受影响自动判断，人工阅读完整片段。
