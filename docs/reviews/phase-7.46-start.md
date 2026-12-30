# Phase 7.46 · 导入来源回执与图谱后继保护

2026-12-27，Codex 按[最新委托](delegation-2026-12-27.md)受托复审批准。开发树 codex/agentic-rag 基点 5962915，7.45 验收树 831e1c3。引入 SPEC-089，沿用 PRD-001、ADR-006、010、012。复核[导入边界](../architecture/import-architecture.md)和 R14。现状在主键不足时只告警，后继仍可能处理商品。本次明确改变异常批次的行为，阻断图谱处理。已有成功数据结构与 API 不变。

[提案](../../openspec/changes/archive/2026-12-27-guard-import-chunk-receipts/proposal.md) · [设计、限制与回退](../../openspec/changes/archive/2026-12-27-guard-import-chunk-receipts/design.md) · [规格](../../openspec/changes/archive/2026-12-27-guard-import-chunk-receipts/specs/import-chunk-receipts/spec.md) · [任务](../../openspec/changes/archive/2026-12-27-guard-import-chunk-receipts/tasks.md)

## 受托补充复审

检查实际 PyMilvus 2.6.12 后，现有建表参数 enable_dynamic_fields 没有启用动态列。批准将 SC-285 的合法行限定为 BGE 当前输出的五个文本字段、part 和两路向量。附加字段不得送入客户端，已有定制动态集合需在采用前复核。若状态已声明商品型号或文件标题，逐行归属必须一致，避免将另一份资料写入后继当前商品。若未声明，仍以各行明示的归属为准。客户端抛出的同类领域异常也不能作为安全文案直接透传。保留旧 schema，不自动开启动态字段。

只改 knowledge/processor/import_process/nodes/import_milvus.py 及 knowledge/test/query 的任务表四份测试，更新 docs/architecture/import-architecture.md、docs/README.md、docs/STATUS.md、验收单和 OpenSpec。先用受控测试复现，再修复。现有向量化输出的五个文本字段需符合 VARCHAR 类型与长度，正文、文件名、型号非空，part 为 INT8，稠密维数一致，稀疏索引和权重合法，均为有限值。异常批次不得创建切片客户端，回执失败不得继续图谱或标记完成。测试以全新内存存储和真实 SDK 协议为边界，同型号两份资料、重复提交、异常后人工核对、已存在 ID、范围边界、并发、故障和两套目录回归。无新页面，不部署、不访问现库，不触发真实图谱或导入。真实空集合留作独立准入项。
