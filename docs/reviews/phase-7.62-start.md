# Phase 7.62 · 实测本机语言模型生成计划

2026-12-27，Codex 依据[委托](delegation-2026-12-27.md)受托批准以下本地范围。用户未亲自验收。

[提案](../../openspec/changes/archive/2026-12-27-evaluate-local-qwen-planning/proposal.md) · [设计](../../openspec/changes/archive/2026-12-27-evaluate-local-qwen-planning/design.md) · [增量](../../openspec/changes/archive/2026-12-27-evaluate-local-qwen-planning/specs/local-qwen-planning/spec.md) · [任务](../../openspec/changes/archive/2026-12-27-evaluate-local-qwen-planning/tasks.md)

PRD-001 B1、ADR-004、005、009、010、012，SPEC-102，SC/TEST-331 至 333，TASK-355 至 358。

仅在本机核实本次独立实验。以 7.61 已核验版本为父，独立还原后可新增 codex/agentic-rag-qwen-verified 本地分支，仅包含上述变更、工作记录与归档。不保存模型文件、配置与推理缓存，不推送。

实验仅在独立命令内显式注入本机 Qwen2.5-1.5B-Instruct。临时依赖使用公开 Apache 2.0 安全张量与分词器，权重 SHA-256 对照官方两个仓库，禁用远程代码、配置文件和联网推理。只用合成目标。保留原规划器、默认页面、HTTP、索引、模型预算和安全限制。

基线一为 7.61 的 SamplePlanner 加真实 Milvus Lite 和 BGE。基线二为本机语言模型按现有原始计划消息生成。先记录原始五题结果，再比较限于首轮向量的提示。模型只输出结构化计划，不读手册答案、金标或用户数据。禁止补写缺失步骤、替换坏计划或隐式重试。首轮 5 题全部通过结构、工具、覆盖、DAG 与预算检查才进入联合交付。联合实验逐题重复生成，按实际接受的计划核对两种传输、原片与 D3 补查。每种传输 19 个检索、95 条命中、18 条引用。任一失败保留原报告并禁止切换。局部结果不推断真实业务收益。退回 7.61 可停用此实验。
