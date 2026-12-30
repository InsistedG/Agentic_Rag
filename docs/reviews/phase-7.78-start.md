# Phase 7.78 · 补查规划先核对宿主允许的工具

2026-12-27，Codex 依据[委托](delegation-2026-12-27.md)受托批准以下本地范围。用户未亲自验收。

[提案](../../openspec/changes/archive/2026-12-27-respect-scoped-retrieval-options/proposal.md) · [设计](../../openspec/changes/archive/2026-12-27-respect-scoped-retrieval-options/design.md) · [增量](../../openspec/changes/archive/2026-12-27-respect-scoped-retrieval-options/specs/scoped-retrieval-choice/spec.md) · [任务](../../openspec/changes/archive/2026-12-27-respect-scoped-retrieval-options/tasks.md)

PRD-001 B1、ADR-004、005、007、010、012，SPEC-118，SC/TEST-381 至 383，TASK-421 至 424。

依据授权受托复审。只影响显式限制动作且存在合法替代渠道的内部候选服务。以 7.77 为父，仅建立 codex/agentic-rag-scoped-fallback-verified 本机核验分支，不推送。

只改变确定性补查动作的选择。按轮次、型号、渠道及历史回执过滤可选工具，保留原有顺序。首轮模型计划不代改。整批零派发、单步复核、预算与无进展规则、未知及失败的区分保持。默认入口与运行中的预览不变。

复用 ToolRun 不可变授权。控制器在需要补查时，只从同一目标未尝试的已授权渠道选择。保留预算内原目标次序，不能跳过无权限的同批目标。若某目标有未试工具但无权调用，整批抛出既有 unauthorized_action，禁止降级为成功或向模型提出该动作。无可用新工具仍 exhausted。图和执行器保留独立校验。固定合成 D1、D2、D3、D4、D5 五题，各四种第二轮授权（仅 HyDE、仅图谱、无、两者），预算 6。基线仅图谱时 D3、D4 错拒，目标分别为资料不足与反证否决，其他 18 组不变。每组最多 5 次检索。另查混合目标、重规划、取消、同步和 SSE。无新增权利、不用真实数据或模型。退回 7.77 即可。
