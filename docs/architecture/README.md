# 掌柜智库 2.0 架构导读

**已实施的本机路径**　[当前运行架构](local-agent-runtime.md)按 7.29 工作树核对默认入口与三个隔离宿主，列出核心调用和仍待实测的部分。以下原有图保留各自的基线和目标标注。

**阅读顺序**　先看 [产品与贯穿案例](../prd/PRD-001-agentic-rag-product-assistant.md)，再沿着“请求从哪里来、依据从哪里来、失败如何结束”检查设计。

| 读者问题 | 入口 | 关注点 |
|---|---|---|
| 今天有哪些进程、数据存储和外部调用 | [系统边界](system-architecture.md) | C4 上下文、现状容器与目标组件 |
| 简单问题和多商品问题分别经过哪里 | [查询图](agent-query-graph.md) | 当前真实边、未来路径、重规划出口 |
| 手册怎样成为可追踪的证据 | [导入架构](import-architecture.md) | 文件、索引、自动 ID 和跨库风险 |
| 计划与证据如何安全地并行合并 | [领域模型](domain-models.md) | 分层状态、Reducer、重复与冲突 |
| 哪个模块拥有最后决定权 | [模块边界](module-boundaries.md) | 输入输出、依赖、禁止的跨层操作 |
| 一题中每一步留下什么 | [数据流](data-flow.md) | B1 示例、写入时序、恢复与取消 |
| 数据能否被读取、外发、撤销 | [安全与隐私](security-and-privacy.md) | 威胁、控制点、负例 |

## 读图约定

标注“现状”的图依据独立工作树 `5962915` 及其上已验收的 Phase 1 本地改动，服务可用性和生产部署待验证。标注“目标”的图表达 [已确认原则](../adr/README.md) 下的建议实现。节点名和字段名供设计对齐，公共契约以验收后的 [正式规格](../../openspec/specs/) 为准。Mermaid 图可直接在 GitHub 的 Markdown 预览中查看。

[Phase 1 验收记录](../reviews/phase-1-end.md)覆盖固定四路基线的本地实现与隔离验证。[Phase 2 设计](../../openspec/changes/archive/2026-12-27-introduce-governed-retrieval/design.md)为已受托验收的隔离检索层方案。后续阶段独立审批，详见 [迁移计划](../roadmap/module-migration-plan.md)。形成本目录后，架构取舍按 ADR 生命周期维护，文件级任务留在对应 Change。

### 2026-12-27 · 隔离候选验收范围

[Phase 4](../reviews/phase-4-end.md) 内部技术复核，独立页面仍待验。[Phase 5](../reviews/phase-5-end.md) 的 ADR-002、008、009、010、012 对应 [SPEC-034 至 037](../../openspec/specs/layered-memory/spec.md)，SC-100 至 111。仅批准合成多轮体验，Mem0 真实写入保持关闭。[Phase 6](../reviews/phase-6-end.md) 已受托验收 ADR-002、008、010、011、012 的本地交付恢复候选，见 [SPEC-038 至 041](../../openspec/specs/run-recovery/spec.md)，SC-112 至 121。

[Phase 7 本地验收](../reviews/phase-7-end.md) · [SPEC-042 至 045](../../openspec/specs/agent-evaluation/spec.md)。默认固定图保持不变。隔离服务的观测器显式注入，沿用共享 12 槽，候选动作短暂等待计入绝对时限。
