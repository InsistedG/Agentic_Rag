# Phase 7.67 · 保留同型号手册里的适用反证

2026-12-27，Codex 依据[委托](delegation-2026-12-27.md)受托批准以下本地范围。用户未亲自验收。

[提案](../../openspec/changes/archive/2026-12-27-filter-explicit-display-modes/proposal.md) · [设计](../../openspec/changes/archive/2026-12-27-filter-explicit-display-modes/design.md) · [增量](../../openspec/changes/archive/2026-12-27-filter-explicit-display-modes/specs/explicit-display-mode-filter/spec.md) · [任务](../../openspec/changes/archive/2026-12-27-filter-explicit-display-modes/tasks.md)

PRD-001 B1、ADR-005、006、007、012，SPEC-107，SC/TEST-348 至 350，TASK-377 至 380。

以本机 7.66 分支为父，只允许验证后新增 codex/agentic-rag-display-scope-verified 本地分支，不推送。

仅在 AgentGraph 显式启动参数为真且手册快照已绑定时增加按每个子任务判断的显示模式筛选。独立 --scoped-distractors 实验启用。保留所有原始命中和冲突记录，评分、预算、规则、模型、旧实验、API、默认图和网页行为不变，不开放客户端参数。

只识别完全匹配的单句原片，必须同一型号和受支持的显示属性，目标和正文均含规范分辨率与刷新率。对明确的异条件支持和反对句对称排除。模糊、范围、多句、附带撤回及未识别格式一律保留后续判断。进入 RRF 前按命中筛查，保持原位。禁止根据题号、预期极性、金标、位置或分数过滤，禁止恢复截断证据。单槽、全空、跨任务、跨轮和冲突逐项验。实测沿用 7.66 原始 45/135 片、16 个目标、九道题、同一检索参数和全部金标。原实验仍能复现 7/9。独立方案两库必须 9/9、34/34 证据完整且无额外引用，报告实际送入重排的数量。失败不得调整门槛，默认保持关闭。撤去显式参数即回退。
