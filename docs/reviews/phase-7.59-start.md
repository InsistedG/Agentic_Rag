# Phase 7.59 · 受控混合检索的单查询响应边界

2026-12-27，Codex 依据[委托](delegation-2026-12-27.md)受托批准以下本地范围。用户未亲自验收。

[提案](../../openspec/changes/archive/2026-12-27-bound-agent-hybrid-results/proposal.md) · [设计](../../openspec/changes/archive/2026-12-27-bound-agent-hybrid-results/design.md) · [增量](../../openspec/changes/archive/2026-12-27-bound-agent-hybrid-results/specs/agent-hybrid-batches/spec.md) · [任务](../../openspec/changes/archive/2026-12-27-bound-agent-hybrid-results/tasks.md)

PRD-001 B1、ADR-005、006、012，SPEC-099，SC/TEST-323 至 324，TASK-344 至 346。

在 knowledge/tools/milvus_utils.py 共用边界验证结构与实际 K，保留未受控图、图谱、合法 SDK 回包、原有行级处理和空列表兼容。不变更索引、模型与提示词。

按实际请求上限在适配前验证整批。对合法首组截断会掩盖服务异常，不采纳。用执行器错误、未产生候选、无错误终态引文及会话更新作为判据。真实服务可用性另验。回退为恢复 7.58 的共用函数并关闭异常来源。
