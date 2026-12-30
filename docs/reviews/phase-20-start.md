# Phase 20 · 双款手册分问检索与可见证据对照

2026-12-29 UTC，v1。[本次委托](delegation-2026-12-27.md)明确覆盖阶段启动、人工审核和验收，Codex 受托独立复审。独立工作树 codex/agentic-rag，HEAD 596291512d501ca633f84f9c3893fff30e5e7056，启动前含分支 1798 行（包含全部未跟踪文件），暂存空，保留既有修改。[上期验收](phase-19-end.md)。

PRD-001 B1，Accepted ADR-003、004、005、006、007、009、010、012。SPEC-160，SC/TEST-576 至 582，TASK-646 至 652。

仅在两个已确认商品各自带有一条独立问题、计划无依赖且均为 embedding 时，保留原分问做混合检索与重排。原模型规划校验、复核、上下文预算和发布契约保持不变。用真实本地 BGE、VMware 只读检索做整问与分问对照，分别记录召回、融合、重排、归属和原句可见性。提供可复核的逐题页面，既有默认不变。

[第 18 期](../evaluations/phase-18-recovery.md)已经验证本机隔离与恢复。当前真实页监听回环端口。本期延续用户明确要求的本地 BGE 和虚拟机真实集成。实测只读取证，不新增模型生成、默认替换、连接持久化、提交或发布。已核查双商品历史路径和 Accepted ADR、SPEC-026、027、145、153、157 至 159。7 项任务，48 个输入、132 个真实取证位置。工程、业务和效率门槛分别按设计固定，允许有证据地否决候选。回退恢复原服务、停用内部实验。

[提案](../../openspec/changes/archive/2026-12-30-measure-individual-manual-retrieval/proposal.md) · [设计、冻结、判据和回退](../../openspec/changes/archive/2026-12-30-measure-individual-manual-retrieval/design.md) · [增量规格](../../openspec/changes/archive/2026-12-30-measure-individual-manual-retrieval/specs/individual-manual-retrieval/spec.md) · [逐项任务及验证](../../openspec/changes/archive/2026-12-30-measure-individual-manual-retrieval/tasks.md)

**受托批准启动。** 独立核对编号、增量场景和变更范围，OpenSpec 严格检查 129/129 通过。按上述 7 项实施，逐项先观察有效失败，阶段验收另行记录。

## 受托增补复审 · 2026-12-29 UTC

首批封存后，另做跨款指代检查。“该输出”“所述信号”和“这一电压”仍被首版接受。SC-576 需要补强。首批协议锁定的 66 个文件和指标不能修改。首版仅保留作复算和对照，禁止在新路径直接启用。新增 TASK-653、SC-583、TEST-583，在本期验收前完成。独立安全入口先检查指代再复用冻结的分问、计划和查询，不能确定独立性时使用完整原问，拒绝无效计划。对所有冻结题逐一证明判定一致。保留原候选否决，不把修补宣称为首批实测或启用授权。受托批准该限定增补，无公共路由、依赖、业务数据和外部请求变化。
