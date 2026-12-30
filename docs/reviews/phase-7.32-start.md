# Phase 7.32 · 手册状态和问答段落的标点边界

[委托](delegation-2026-12-27.md) · [PRD-001](../prd/PRD-001-agentic-rag-product-assistant.md) · [提案](../../openspec/changes/archive/2026-12-27-guard-punctuated-manual-claims/proposal.md) · [设计](../../openspec/changes/archive/2026-12-27-guard-punctuated-manual-claims/design.md) · [增量](../../openspec/changes/archive/2026-12-27-guard-punctuated-manual-claims/specs/manual-sentence-boundaries/spec.md) · [任务](../../openspec/changes/archive/2026-12-27-guard-punctuated-manual-claims/tasks.md)

2026-12-27，codex/agentic-rag 5962915 既有工作树，保留原有差异。在合成多轮入口，D2 的作废标题加上感叹号，或在同条件反向原句前加一句问话，原先被排除的资料会被当成可行，随后 D2 写入会话目标。影响 B1 的兼容性判断与后续重查。

ADR-006、ADR-007、ADR-008、ADR-010、ADR-012 已接受。在已有的明确作废、撤回及错误示例判据中识别中英文感叹号。在异议检查中识别问句之后的独立反向陈述，问句本身不能成为证据或异议。保持原片与坐标，不放宽直接作证的规则。

基于 7.31 本机候选，按上述六例复测，要求两种模式各 6/6，错误确定结论和错误目标写入均为零。保留 SC-138 与 SC-195 至 198 的原有判据。无模型、提示词、默认图、依赖、真实资料、界面或上线门槛变化。未通过时保持候选关闭，仅回退本次标题与异议解析改动并保留反例。

|任务|规格和验证|实现与验证文件|通过条件|
|---|---|---|---|
|TASK-244|SPEC-075 / SC-246 / TEST-246|knowledge/processor/query_process/retrieval/evidence.py、knowledge/test/query/test_title_punctuation.py|明确禁用的标题不进入有效证据，同片不同顺序仍排除。未作废、作废记录、如何撤回以及单纯提问不误伤。|
|TASK-245|SPEC-075 / SC-247 / TEST-247|knowledge/processor/query_process/agent/grading.py、knowledge/test/query/test_question_dissent.py|同条件反向陈述只阻断单侧结论，覆盖两种极性和选中或落选。问句本身、示例、已撤回或错模式不干扰。|
|TASK-246|SPEC-075 / SC-248 / TEST-248|knowledge/test/query/test_punctuation_delivery.py、docs/evaluations/phase-7.32-comparison.md|同步和 SSE 均拒绝错误肯定或否定，保留独立商品依据，不泄露无效原片，不写入错误目标。正常对照仍可回答。|

TASK-247。按[离线检查](../engineering/agent-checks.md)逐组先观察预期失败，再原样复跑并检查既有回归。独立 SQLite 与观测插件组不得跳过。按同一数据和原有门槛复核，不修改样本、断言或发布开关。

只扩展明确状态的排版，无效原片不得靠更换渠道复活。保留旧图投影。

不得把疑问当成肯定句或否定句。保留原有换行和相邻声明约束，不将整段放宽为直接证明。

先通过真实多轮宿主和替身客户端记录两种模式各六项对照，分别覆盖 D2 作废、D1 错误示例、A1 作废、D2 与 D1 问后相反陈述及单纯反向疑问。仅前三种禁用标题与两种问后异议应降级。

## 启动决定

2026-12-27，Codex 依据本次委托批准上述本机隔离范围。OpenSpec 严格校验 44/44，新场景 SC-246 至 248。启动前已核对两处错误对结论及记忆的实际影响。回退时保持候选关闭。
