# ADR-008 · 记忆分层与生命周期

| 字段 | 记录 |
|---|---|
| 状态 | Accepted · 架构原则 |
| 提出日期、提出人 | 2026-12-18 · 项目负责人与 Codex 讨论，Codex 整理 |
| 适用范围 | [PRD-001](../prd/PRD-001-agentic-rag-product-assistant.md) · 会话归属、遗忘与写入边界 |
| 关联规格与变更 | SPEC-010、SPEC-011、SPEC-012 · [Phase 1 提案](../../openspec/changes/archive/2026-12-27-establish-reliable-rag-baseline/proposal.md) 仅列前置工作 |
| 决策人、日期、批准依据、版本 | 项目负责人 · 2026-12-18 · 逐项讨论中明确选择本方案 · 原则 v1.0 |
| 替代 / 被替代 | 无 |

## 问题与约束

[历史工具](../../knowledge/tools/mongo_history_utils.py) 按会话读写消息，[摘要与片段](../../knowledge/tools/chat_memory_utils.py) 分属 MongoDB 和 Milvus。会话标识不足以证明所有权。清消息后旧片段仍可能影响回答。

## 候选方案

| 方案 | 如何满足目标 | 开发与运行成本 | 兼容性、失败模式与可逆性 |
|---|---|---|---|
| 维持分散写入 | 保持历史调用点 | 最低 | 纠错、归属和清除容易不一致 |
| 分层管理与 Provider | 统一策略，先包裹现有存储 | 需要作用域、撤销与一致性测试 | 可关闭单个提供者，跨库删除存在延迟 |
| 直接全量切换 Mem0 | 借助外部抽取与更新 | 新依赖、迁移和模型费用 | 错误画像或不完整删除影响多个会话 |

## 推荐决定与后果

Working 随一次运行结束，Session 管理当前对话，User 仅保存具备可信身份和授权的跨会话事实。Memory Manager 负责读写资格、来源、版本、冲突、遗忘与失效。先隔离再读取，过期或撤销优先于缓存。偏好不能覆盖商品手册。Mem0 OSS 先离线比较，再影子只读，写入需验证删除与过滤。

## 验证、迁移与回退

Phase 1 处理会话归属与清理。Phase 5 按 [记忆评测](../evaluations/memory-evaluation.md) 验证纠正、跨主体、断连重放、过期及部分写失败。泄漏或遗忘失败立即关闭受影响读取，保留受控会话路径。未批准迁移时不搬运旧数据。

## 用户结论

采用分层 Memory Manager、Working / Session / User、可插拔 Provider 和渐进评估 Mem0 OSS。 具体接口、参数和交付门槛随对应阶段送审。
