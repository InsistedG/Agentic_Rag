# 交付路线与依赖

进度和授权见 [交接页](../STATUS.md)。此处只维护阶段目的与进入条件。

| 阶段 | 目的 | 交付物 | 进入与退出条件 |
|---|---|---|---|
| Phase 0 | 核实现状与技术差异 | [源码审计和候选计划](../SHOPKEEPER_BRAIN_2.0_IMPLEMENTATION_PLAN.md) | 已交付审计结果，候选计划保留待讨论 |
| Phase 0.5 | 建立工程规范，保护现有业务 | [验收记录](../reviews/phase-0.5.md) · [生效规格](../../openspec/specs/phase-governance/spec.md) | 2026-12-18 验收通过并归档 |
| 2.0 架构文档 | 确立 B1 主场景和系统边界 | [产品目标](../prd/README.md) · [架构视图](../architecture/README.md) · [ADR](../adr/README.md) | 用户已逐项确认 12 项原则，并授权准备文档和审批包 |
| Phase 1 | 保留四路图，建立可隔离的可靠基线 | [阶段启动单](../reviews/phase-1-start.md) · [实施文件表](../../openspec/changes/archive/2026-12-27-establish-reliable-rag-baseline/design.md) | 2026-12-27 [本地验收通过并归档](../reviews/phase-1-end.md) |
| Phase 2 | 分层状态、工具治理、证据池与兼容投影 | [启动单](../reviews/phase-2-start.md) · [逐文件计划](../plans/2026-12-27-governed-retrieval.md) | [已受托验收归档](../reviews/phase-2-end.md) |
| Phase 3 | 路由、计划、DAG 及影子图 | [验收单](../reviews/phase-3-end.md) | 隔离范围已归档 |
| Phase 4 | 证据判定、定向补查和核验后发布 | [验收单](../reviews/phase-4-end.md) | 14/15，原独立页 TASK-065 仍受浏览器策略限制 |
| Phase 5 | 多轮设备记忆和更正 | [验收单](../reviews/phase-5-end.md) | 合成范围已归档，Mem0 真实写入关闭 |
| Phase 6 | 任务持久化和交付恢复 | [验收单](../reviews/phase-6-end.md) | 本机 SQLite 候选已归档 |
| Phase 7 | 本机评测与观测 | [组合验收](../reviews/phase-7-end.md) · [后续逐项记录](../STATUS.md) | 已完成本机评测，保留集、线上质量和成本待验证 |
| Phase 7.23 至 7.29 | 单轮设备核验、来源和手册版本 | [运行架构](../architecture/local-agent-runtime.md) · [版本对照](../evaluations/phase-7.29-comparison.md) | 单轮候选独立装配，原站默认图未切换 |

详细阶段依赖见[分阶段路线](agentic-rag-roadmap.md)和[模块迁移](module-migration-plan.md)。旧方案中的规划文字按当时的基线阅读。

更新阶段时注明前置依赖、验收证据位置和回退条件。不要将审计中的长期建议拆成已批准任务，或提前承诺模型、数据库、记忆框架和收益。
