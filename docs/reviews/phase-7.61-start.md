# Phase 7.61 · 让服务端在执行前整批核对工具权限

2026-12-27，Codex 依据[委托](delegation-2026-12-27.md)受托批准以下本地范围。用户未亲自验收。

[提案](../../openspec/changes/archive/2026-12-27-restrict-plans-to-host-tools/proposal.md) · [设计](../../openspec/changes/archive/2026-12-27-restrict-plans-to-host-tools/design.md) · [增量](../../openspec/changes/archive/2026-12-27-restrict-plans-to-host-tools/specs/host-tool-permissions/spec.md) · [任务](../../openspec/changes/archive/2026-12-27-restrict-plans-to-host-tools/tasks.md)

PRD-001 B1、ADR-004、005、010、012，SPEC-027、SPEC-101，SC/TEST-328 至 330，TASK-351 至 354。

本期只增内部可选参数。验收归档后以 7.60 核验分支为父，在空库单独核对本期文件、bundle、恢复及专项，成功后只增加本机 codex/agentic-rag-tool-scope-verified。不移动原分支、不推送。仅在必要时重启无在途连接的本机合成预览。

保留已接受的通用 DAG 与默认三种只读工具。为单轮服务和 ToolRun 增加仅服务端可传的可选 allowed_actions。按轮次、型号、渠道限定本机 BGE 首轮及补查。沿用原 HTTP 契约、排序后复核、预算和未指定限制的行为。不得让模型或请求扩权，不改变模型提示词、默认图或存储。

只接受不可变三元组的 frozenset，空集表示不授权，None 保留原受控工具。组装时核验受信目录和参数，计划完成通用校验后、发出任一 Send 前检查整批，单步再次复核。增量不合法时禁止该批检索，不丢失先前动作记录。使用真实 ChatOpenAI SDK 加内存响应验证计划，禁止外部调用。回退至 7.60 并只运行原合成规划器。
