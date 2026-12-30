# Phase 7.82 · 区分比对历史快照和比对当前会话

2026-12-27，Codex 依据[委托](delegation-2026-12-27.md)受托批准以下本地范围。用户未亲自验收。

[提案](../../openspec/changes/archive/2026-12-27-recheck-current-shadow-memory/proposal.md) · [设计](../../openspec/changes/archive/2026-12-27-recheck-current-shadow-memory/design.md) · [增量](../../openspec/changes/archive/2026-12-27-recheck-current-shadow-memory/specs/current-memory-observation/spec.md) · [任务](../../openspec/changes/archive/2026-12-27-recheck-current-shadow-memory/tasks.md)

PRD-001 B1，ADR-008、012，SPEC-122，SC/TEST-393 至 395，TASK-437 至 440。

以 7.81 为父，仅增加本机 codex/agentic-rag-current-shadow-verified。两类提供者均要求过时 match 或 empty 为零，稳定用例正确，开发及独立重放回归和 OpenSpec 通过。不启用真实 Mem0 写入。 7.81 已通过阶段验收并归档，独立空仓复测与本次开发目录隔离，上一版复测如失败则停止本期交付。两类影子在七种初始测量中，固定快照接口在遗忘、更正、同值重写时各报告 match，空转有效各报告 empty。

保留 observe(access, expected) 的固定快照比较。新增由服务端 MemoryManager 提供当前快照的显式只读比较路径，并用于独立的会话评测。只报告状态。禁止影响问答、跨用户读取或真实提供者写入。原有影子基准、历史资料、模型和页面均不改。

在会话授权内取得本地版本，固定作用域，释放本地锁再读取一次外部提供者。返回正向比对或空集前重新确认同一授权与完整本地快照。并发遗忘、更正、同值重写、空转有效、过期时拒绝旧结果，代次失效时拒绝权限，存储不可用时不得给出匹配。外部观察只读，MemoryManager.read 沿用已有本地过期处理。以本地内存 SQLite、合成摘要和 Mem0 替身验证，无真实外部调用。旧接口仍可用于比对指定历史版本。回退 7.81。
