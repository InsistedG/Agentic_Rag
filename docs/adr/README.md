# 架构决策记录

当选择影响多个模块、公共接口、数据归属、核心依赖、迁移路径或长期运行成本时，用一份 ADR 记录一个决定。局部实现细节留在 Change 的 design.md。

| 编号 | 决策主题 | 状态 | 用户决定及日期 | 关联变更或替代关系 |
|---|---|---|---|---|
| [ADR-001](ADR-001-agent-execution-architecture.md) | 单 Agent 执行模式 | Accepted | 用户逐项确认 · 2026-12-18 | SPEC-008、SPEC-009 · 保留四路基线与澄清出口 |
| [ADR-002](ADR-002-agent-state-management.md) | 分层状态与并行合并 | Accepted | 用户逐项确认 · 2026-12-18 | SPEC-005、SPEC-009、SPEC-012 · 兼容扩展状态与结果字段 |
| [ADR-003](ADR-003-query-understanding-routing.md) | 查询理解、实体解析与路由 | Accepted | 用户逐项确认 · 2026-12-18 | SPEC-008 · 保留部分确认和澄清上下文 |
| [ADR-004](ADR-004-planner-task-dag.md) | 动态规划与任务 DAG | Accepted | 用户逐项确认 · 2026-12-18 | 无直接增量 · 后续按依赖执行与有限重规划 |
| [ADR-005](ADR-005-tool-registry-execution.md) | 工具注册与执行治理 | Accepted | 用户逐项确认 · 2026-12-18 | SPEC-006、SPEC-009 · 调用参数、分支状态与外发控制 |
| [ADR-006](ADR-006-evidence-pool-fusion.md) | 证据池与子任务融合 | Accepted | 用户逐项确认 · 2026-12-18 | SPEC-006、SPEC-007 · 统一证据标识和融合输入 |
| [ADR-007](ADR-007-evidence-grading-replanning.md) | 事实覆盖评估与有限补查 | Accepted | 用户逐项确认 · 2026-12-18 | SPEC-009 · 先区分空结果与工具故障 |
| [ADR-008](ADR-008-memory-architecture.md) | 记忆分层与生命周期 | Accepted | 用户逐项确认 · 2026-12-18 | SPEC-010、SPEC-011、SPEC-012 · 会话归属、遗忘与写入边界 |
| [ADR-009](ADR-009-context-engineering.md) | 节点上下文与可见证据 | Accepted | 用户逐项确认 · 2026-12-18 | SPEC-005、SPEC-011 · 记录实际入模证据和历史窗口 |
| [ADR-010](ADR-010-answer-verification.md) | 答案核验与发布 | Accepted | 用户逐项确认 · 2026-12-18 | SPEC-009、SPEC-012、SPEC-013 · 失败不写成功记录与唯一终态 |
| [ADR-011](ADR-011-checkpoint-recovery.md) | 执行持久化与恢复 | Accepted | 用户逐项确认 · 2026-12-18 | SPEC-010、SPEC-012 · 在途互斥与队列归属 |
| [ADR-012](ADR-012-observability-evaluation.md) | 可观测性、评测与质量门槛 | Accepted | 用户逐项确认 · 2026-12-18 | SPEC-004、SPEC-005、SPEC-013 · 隔离评测、逐题分母与安全日志 |

以上记录对应 [PRD-001](../prd/PRD-001-agentic-rag-product-assistant.md)。Accepted 标记用户明确选择的架构方向。实现顺序见 [路线图](../roadmap/agentic-rag-roadmap.md)，表中 SPEC 对应 [Phase 1 已归档规格](../reviews/phase-1-end.md)。问题与约束段保留决策时的源码背景，当前行为以[查询图](../architecture/agent-query-graph.md)和正式规格为准。具体示例、部署选型、参数及实验阈值待相应阶段批准。改变原则须通过新 ADR 替代。

## Phase 2 关联草案

[启动单](../reviews/phase-2-start.md)将下列已接受的原则落实为待审批的增量。没有变动原决定或批准实施。

| 决策 | 拟关联需求 |
|---|---|
| ADR-002 | SPEC-014、SPEC-015、SPEC-017、SPEC-020、SPEC-023 |
| ADR-005 | SPEC-016、SPEC-017、SPEC-018、SPEC-019、SPEC-023、SPEC-025 |
| ADR-006 | SPEC-019、SPEC-020、SPEC-021、SPEC-022、SPEC-023、SPEC-025 |
| ADR-012 | SPEC-015、SPEC-024、SPEC-025 |

## 生命周期

1. 复制 [模板](template.md)，按 [统一编号规则](../engineering/identifiers.md) 分配 `ADR-NNN-主题.md`。先标为 `Proposed`。附备选方案、维持现状的代价、失败方式和验证证据。
2. 用户明确同意后才标为 `Accepted`，记录对应版本、批准依据、日期、适用范围并更新索引。用户明确否决可保留为 `Rejected`。缺少结论时保持提议状态。
3. 需要改变已接受决定时，创建新的提案。新提案获批前原决定仍有效。获批后旧记录转为 `Superseded`，两份记录相互链接，保留原理由和历史。按影响同步规格和回归验证。

决定和现行契约发生冲突时，提交影响分析并请求复审。阶段启动批准仅覆盖列明的决策，项目设计文档中的建议不自动生效。

### Phase 3 受托验收关联

ADR-001、ADR-002、ADR-003、ADR-004、ADR-005、ADR-006、ADR-012 → [SPEC-026 至 SPEC-029](../../openspec/specs/agent-planning/spec.md)，SC-076 至 SC-085。限[验收记录](../reviews/phase-3-end.md)所列候选。

### 2026-12-27 · 隔离候选验收范围

[Phase 4](../reviews/phase-4-end.md) 内部技术复核，独立页面仍待验。[Phase 5](../reviews/phase-5-end.md) 的 ADR-002、008、009、010、012 对应 [SPEC-034 至 037](../../openspec/specs/layered-memory/spec.md)，SC-100 至 111。仅批准合成多轮体验，Mem0 真实写入保持关闭。[Phase 6](../reviews/phase-6-end.md) 已受托验收 ADR-002、008、010、011、012 的本地交付恢复候选，见 [SPEC-038 至 041](../../openspec/specs/run-recovery/spec.md)，SC-112 至 121。

[Phase 7 本地验收](../reviews/phase-7-end.md) · [SPEC-042 至 045](../../openspec/specs/agent-evaluation/spec.md)。关联 ADR-001、003、005、007、008、010、011、012，SC-122 至 134。候选观测与验收条件只在本地隔离范围生效。
