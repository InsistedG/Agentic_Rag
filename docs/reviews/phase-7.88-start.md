# Phase 7.88 · 在工作台空闲会话到期后回收专属进程内记忆，并让当前设备页面显示的期限受会话剩余时间约束

2026-12-27，Codex 依据[委托](delegation-2026-12-27.md)受托批准以下本地范围。用户未亲自验收。

[提案](../../openspec/changes/archive/2026-12-27-expire-catalog-session-records/proposal.md) · [设计](../../openspec/changes/archive/2026-12-27-expire-catalog-session-records/design.md) · [增量](../../openspec/changes/archive/2026-12-27-expire-catalog-session-records/specs/catalog-session-expiry/spec.md) · [任务](../../openspec/changes/archive/2026-12-27-expire-catalog-session-records/tasks.md)

PRD-001 B1，ADR-008、011、012，SPEC-128，SC/TEST-413 至 415，TASK-463 至 466。

以上版 7.87 为父，仅新增本机 codex/agentic-rag-session-expiry-verified。开发和重放组合、插件、OpenSpec、故障注入及到期行数对照均须通过。无新增依赖。

只在显式装配的目录会话候选启用到期回收。仅处理到期授权实例派生的专属 SQLite 内存作用域，沿用已有 LocalProvider.purge，不接触项目数据库、其它工作台或持久化文件。没有定时线程，不改变原单轮、默认站、端口和公开接口。保留 1800 秒空闲授权、300 秒待补、3600 秒确认目标及原任务保留策略。

使用授权目录的单调时钟限定可展示期限，并与记忆墙钟期限取较小值。读取目标不续期。下一次目录解析先让过期会话不可用，再尝试按精确旧作用域回收目标、版本头和回执。会话锁忙或库失败时保留可重试记录，计入容量并拒绝复用该标识。不得为清理持有会话目录锁等待其它线程，不清理未失效会话。关闭仍由实例生命周期处理。回退至 7.87。
