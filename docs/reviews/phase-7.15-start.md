# Phase 7.15 · 手册章节有效性与模式前置反证

[本次委托](delegation-2026-12-27.md) · [产品目标](../prd/PRD-001-agentic-rag-product-assistant.md) · [提案](../../openspec/changes/archive/2026-12-27-reject-retired-manual-evidence/proposal.md) · [设计](../../openspec/changes/archive/2026-12-27-reject-retired-manual-evidence/design.md) · [增量](../../openspec/changes/archive/2026-12-27-reject-retired-manual-evidence/specs/manual-evidence-validity/spec.md) · [任务](../../openspec/changes/archive/2026-12-27-reject-retired-manual-evidence/tasks.md)

2026-12-27，codex/agentic-rag 既有 5962915 工作树差异上单独复核。隔离会话复现了两类错误。D2 支持句的手册标题已注明作废，系统仍回答可行并保存接法。同一模式下，把“D2 的 HDMI 与 VGA 不能同时输出”放在条件之后，系统也漏掉了这条反证。

在候选决策链路中排除章节标题明确标记作废或错误示例的本地原片。对模式前置且型号、方向与适用条件一致的相反陈述，阻止未经解决的单侧结论进入答案和会话。不切换默认图，不重建文档与索引，不增改公共字段，不调整旧题集、模型、预算、评分权重。标题不证明事实，不从标题推断适用型号和版本。

依据 ADR-005、ADR-006、ADR-007、ADR-008、ADR-009、ADR-010、ADR-012。在同一运行、快照、版本及原片 ID 内保留明确失效的本地标题，复用原证据身份、冲突隔离与命中轨迹。只在 Agent 的排序候选和事实分级中排除该类原片，包括未入选异议和语义裁判。扩充异议预检可接受的整句语序，不将其提升为引用或发给裁判。异型号、异模式、疑问、附加限制、撤回和示例均不得混淆。

|任务|规格及场景|验证|涉及文件|验收条件|
|---|---|---|---|---|
|TASK-178|SPEC-060 / SC-195|TEST-195|processor/query_process/retrieval/evidence.py、test/query/test_manual_title_pool.py|test_manual_title_pool。同一身份保留明确禁用标题，顺序无关。普通说明、未作废、异版本和 Web 不误伤，正文冲突仍隔离，原始命中、原文和编号不改|
|TASK-179|SPEC-060 / SC-196|TEST-196|processor/query_process/agent/graph.py、processor/query_process/agent/grading.py、test/query/test_manual_title_grade.py|test_manual_title_grade。Agent 送重排前排除无效原片，已选和落选均不得用于裁判、裁决、异议或引用。独立有效片仍能支撑结论，旧图投影和预算不变|
|TASK-180|SPEC-060 / SC-197|TEST-197|processor/query_process/agent/grading.py、test/query/test_manual_mode_first.py|test_manual_mode_first。同条件正负双向阻断，覆盖已选和被截断的异议。仅靠这种变体不可直接作证，错范围、限定、撤回、示例和疑问不干扰|
|TASK-181|SPEC-060 / SC-198|TEST-198|processor/query_process/agent/grading.py、processor/query_process/agent/graph.py、test/query/test_manual_validity_delivery.py|test_manual_validity_delivery。核实真实决策和会话。无可靠依据不作肯定或否定，不保存错误配置，不泄露无效原片。独立有效来源、单品与缺证保持预期|

TASK-182。先复现同一问题下的错误结论，逐项红绿和相关旧测试，复验冻结业务与记忆、全量和插件、隔离页面同条件对照。

限定已有本地标题元数据和常见中文状态标签。标题缺失不视为无效，也不能据此证明版本真实有效。无独立语料质量结论。若误判，关闭候选决策或回退本次标题合并、候选过滤和语序检查。

## 受托启动

2026-12-27，Codex 依据本次授权通过本地 5 项，开始时任务 0/5，材料 4/4，严格校验 29/29。编号承接 SPEC-059、SC/TEST-194、TASK-177。新增范围另行复核。
