# Phase 7.41 · 双屏反证与系列比较

[委托](delegation-2026-12-27.md) · [PRD-001](../prd/PRD-001-agentic-rag-product-assistant.md) · [提案](../../openspec/changes/archive/2026-12-27-resolve-comparisons-and-manual-objections/proposal.md) · [设计](../../openspec/changes/archive/2026-12-27-resolve-comparisons-and-manual-objections/design.md) · [反证](../../openspec/changes/archive/2026-12-27-resolve-comparisons-and-manual-objections/specs/manual-objection-wording/spec.md) · [比较](../../openspec/changes/archive/2026-12-27-resolve-comparisons-and-manual-objections/specs/series-interface-clarification/spec.md) · [任务](../../openspec/changes/archive/2026-12-27-resolve-comparisons-and-manual-objections/tasks.md)

## Context

双模式合成对照发现，“不能同时使用 HDMI 和 VGA”与“重要说明”后的反证均可能漏检。多轮页对“A1 与 B 系列接口有什么区别？”也未保存 A1，补 B2 后继续要求完整条件。

## Goals / Non-Goals

沿用 PRD-001 和已接受的 ADR-003、006、007、008、010、012。仅本地合成候选。保持精确作证、模型裁判、默认四路图、数据归属、请求和存储结构、前端发布规则不变。禁止猜测设备、调用外网或变更既有题集。

## Decisions

仅在 _possible_statements 和 _contrary_pattern 保留整句匹配，覆盖说明与动作顺序。不得将宽松判定交给语义模型。系列问法复用现有接口语法，只允许一个 A1 和一个 B 系列，以既有 pending_compare 传递。检索目标只来自明确选择。保留跨会话与单轮隔离。

## Risks / Trade-offs

无条件消除标点或替换系列为具体型号会使范围扩大，禁止模糊匹配。为漏检、误阻断、错误引用和错误记忆分别设置反例。仅验证有限中文表达。回退时分别撤回两处解析增量，停用有争议的手册，保留原有明确型号问法。

## 任务和门槛

|任务|规格|场景与验证|文件|
|---|---|---|---|
|TASK-275|SPEC-084|SC-268 / TEST-268|knowledge/processor/query_process/agent/grading.py、knowledge/test/query/test_manual_action_order.py|
|TASK-276|SPEC-084|SC-269 / TEST-269|knowledge/processor/query_process/agent/grading.py、knowledge/test/query/test_manual_notice_scope.py|
|TASK-277|SPEC-084|SC-270 / TEST-270|knowledge/processor/query_process/agent/grading.py、knowledge/test/query/test_manual_objection_delivery.py|
|TASK-278|SPEC-085|SC-271 / TEST-271|knowledge/processor/query_process/agent/routing.py、knowledge/test/query/memory_samples.py、knowledge/test/query/test_series_comparison.py|
|TASK-279|SPEC-085|SC-272 / TEST-272|knowledge/test/query/memory_samples.py、knowledge/test/query/test_series_delivery.py|

TASK-280 记录 docs/evaluations/phase-7.41-comparison.md 与阶段验收单。按[离线命令](../engineering/agent-checks.md)先观察失败，再做最小修改。双端口语序冻结每侧三条异议和两条对照，每种交付从 4/10 达到 10/10。标签、问句、撤回和越界组全部通过。系列两种顺序、两款选择、问句试探、附加条件、会话隔离在同步与 SSE 均须正确，浏览器验证首问与补充。基础和扩展全量无失败或跳过，独立 Git 重放，保持生产门槛。

## 启动决定

2026-12-27，Codex 依据用户委托批准本单，工作树 codex/agentic-rag 基点 5962915。OpenSpec 严格 53/53。审批前已核实 SC-268 至 SC-272、SPEC-084 至 SPEC-085 和 TASK-275 至 TASK-280 无既有定义。两项可独立修复，在同一阶段统一回归。
