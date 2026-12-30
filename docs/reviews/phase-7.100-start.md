# Phase 7.100 · 补齐评测切分时沿候选分组传播的复核范围

2026-12-27，Codex 依据[委托](delegation-2026-12-27.md)受托批准以下本地范围。用户未亲自验收。

[提案](../../openspec/changes/archive/2026-12-27-audit-linked-evaluation-groups/proposal.md) · [设计](../../openspec/changes/archive/2026-12-27-audit-linked-evaluation-groups/design.md) · [增量](../../openspec/changes/archive/2026-12-27-audit-linked-evaluation-groups/specs/linked-evaluation-groups/spec.md) · [任务](../../openspec/changes/archive/2026-12-27-audit-linked-evaluation-groups/tasks.md)

PRD-001 B1，ADR-012，SPEC-140，SC/TEST-450 至 452，TASK-512 至 515。

以上版 7.99 为父，增加本机 codex/agentic-rag-linked-split-verified。仅离线统计，独立对照、既有输入口径、全量回归、OpenSpec 与空仓恢复均须通过。

仅在离线评估模块提供两种独立汇总 audit_split_groups 和 development_script_exposure。保留既有 audit_split、development_inventory、题集、金标及发布条件。沿用四份开发数据指纹和输入校验，拒绝无效行。仅在候选内部联通同轴的商品族、手册、模板、会话和规范化题面。跨开发组的直接命中仍包含稳定键、题面及已有全部轴。不同字段同名不合并。开发记录只用于标记直接命中，不作为候选之间的连接。无分组信息的冻结资料只提供题面风险，不能证明独立性。无真实保留集访问、无推理、无原文或逐题标识导出。

报告分别统计候选组与最大组、直接交叉、交叉所涉整组、仅经关联命中的新增位置、内部题面重复及两类风险相并后的整组复核位置。单纯共用模板或同一会话不直接判错。复用既有校验、规范化和冻结读取，用带字段名的分组索引和并查集处理多值桥接、长链和重复，避免候选两两扫描。只输出固定字段计数、布尔和空值。结果是离线人工复核的工作量，不能用于打分、删除题目或开启生产准入。

六题固定反例须得到 1 个直接位置、4 个新增关联位置、2 个候选组、5 个整组复核位置。加入相同题面、分组键大小写、错轴、单分区共享、长链和无效记录。用独立两两比较的连通分量算法逐组对照，输入换序和多轴命中后汇总一致。原报告、开发题计数及旧检查均不能改变。回退为停用新增入口并继续整组人工核对。

冻结开发资料只按已有脚本边界对照其他三类输入，逐字和规范化各报告轮数、命中脚本、整段涉及轮数和新增关联轮数。无外部分组标注时不得编造手册或商品族。原 17 轮与整段 43 轮分别给出，不得声称 43 轮均为重复问题。
