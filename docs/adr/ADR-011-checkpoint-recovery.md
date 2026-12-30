# ADR-011 · 执行持久化与恢复

| 字段 | 记录 |
|---|---|
| 状态 | Accepted · 架构原则 |
| 提出日期、提出人 | 2026-12-18 · 项目负责人与 Codex 讨论，Codex 整理 |
| 适用范围 | [PRD-001](../prd/PRD-001-agentic-rag-product-assistant.md) · 在途互斥与队列归属 |
| 关联规格与变更 | SPEC-010、SPEC-012 · [Phase 1 提案](../../openspec/changes/archive/2026-12-27-establish-reliable-rag-baseline/proposal.md) 仅列前置工作 |
| 决策人、日期、批准依据、版本 | 项目负责人 · 2026-12-18 · 逐项讨论中明确选择本方案 · 原则 v1.0 |
| 替代 / 被替代 | 无 |

## 问题与约束

[任务字典](../../knowledge/utils/task_utils.py) 和 [事件队列](../../knowledge/utils/sse_util.py) 均在进程中，当前查询复用 session_id。重连、恢复图计算、重放外部副作用分别需要不同的状态。

## 候选方案

| 方案 | 如何满足目标 | 开发与运行成本 | 兼容性、失败模式与可逆性 |
|---|---|---|---|
| 仅进程内任务 | 单实例简单 | 最低 | 重启丢失，可保留为开发模式 |
| 检查点与任务存储分工 | 计算、用户可见状态与重放分别控制 | 需版本、并发租约和幂等记录 | 先评估已有 MongoDB 技术栈，适配仍需验证 |
| Redis 全量协调 | 低延迟分发 | 引入独立运维和持久化要求 | Pub/Sub 单独无法提供可靠重放 |

## 推荐决定与后果

服务端分配 run_id 与独立 thread_id，Task Store 管理归属、终态、取消和 SSE 快照，LangGraph Checkpointer 保存执行进度。Recovery Manager 校验归属、版本和有效租约后恢复。外部写入使用稳定幂等键和补偿记录。取消与完成竞争同一条件更新，已提交终态不可覆盖。

## 验证、迁移与回退

Phase 1 先限制同会话并发。Phase 6 模拟中断、重放、旧快照、并发恢复、重复取消及已发结果未写记忆。验证驱动和检查点版本、事务条件、保留期与容量。若不可用，明确关闭恢复、标记中断，禁止从头无条件重跑。Redis 保留扩展位。

## 用户结论

采用持久化 Checkpointer、独立 Run / Thread、Task Store、Recovery Manager、幂等副作用、快照重连与取消。优先评估 MongoDB。 具体接口、参数和交付门槛随对应阶段送审。
