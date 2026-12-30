# Phase 7.42 · 本机 BGE 真模型与候选排序验证

[委托](delegation-2026-12-27.md) · [PRD-001](../prd/PRD-001-agentic-rag-product-assistant.md) · [提案](../../openspec/changes/archive/2026-12-27-verify-offline-bge-pipeline/proposal.md) · [设计](../../openspec/changes/archive/2026-12-27-verify-offline-bge-pipeline/design.md) · [规格](../../openspec/changes/archive/2026-12-27-verify-offline-bge-pipeline/specs/local-bge-validation/spec.md) · [任务](../../openspec/changes/archive/2026-12-27-verify-offline-bge-pipeline/tasks.md)

## Context

当前回归用替身验证接线。已有离线权重，安装的 FlagEmbedding 1.4.0 使用 devices 指定重排设备，旧工具传 device 可能被静默忽略。真实分数、向量完整性和截断影响未知。

## Goals / Non-Goals

仅限本机受信缓存与合成中文资料。既有解释器，不安装包，不下载、不外发、不读取 .env、不接数据库。默认测试不加载模型。模型按进程依次加载，CPU、FP32，限制并行与超时。任何真实测量失败原样记录，不因排名不佳删题或换金标。

## Decisions

沿用 ADR-005、006、007、012。第一进程经现有导入的 BgeEmbeddingNode、查询 generate_hybrid_embeddings 实测，按型号、原文与实际 search_text 对齐。下一进程按完全匹配的查询重用本次向量。ToolRun、SearchEmbeddingNode 和 PyMilvus 请求经仅内存客户端按稠密与稀疏内积等权排序，保留 AgentGraph.rank、真实 RerankNode、grade 与 verdict。禁止使用会替换模型的 Lab.install。只替换实验进程的向量读取和 Milvus 客户端。运行失败不计为有效排名。

固定四道 H1 通过 D1、D2、D3、D5 接 S1 和 S2 的 1080p 75Hz 问题与一题 A1 和 B2 的接口比较。预期依次 no、yes、unknown、conflict、facts。九个独立型号目标，每款五片，含同型号干扰片，沿用既有明确原句，D3 无适用原句，D5 有两条。以八个有金标的型号宏平均，不重复计算共用主机和屏幕。分母与原片对应先冻结。报告截断后每款入选、证据缺失和错误肯定或否定，不以排序提升作为机制验收前提。

## Risks / Trade-offs

模型内存开销较大，使用两个限时进程。CPU 优先保障设备约束可核验。内积平均没有复现 Milvus 服务端归一化与索引。测量不代表真实商品泛化能力。若发生错误肯定、错误否定、未授权访问或模型静默降级，阻断该路径。回退时撤销设备参数适配，停用该本机实验，保留原离线套件与失败记录。

## SPEC-086 任务

|任务|场景与验证|文件|判据|
|---|---|---|---|
|TASK-281|SC-273 / TEST-273|knowledge/tools/reranker_utils.py、knowledge/test/query/test_bge_device.py|按已有契约传设备。仅在明确声明 devices 且未声明 device 时转换。保持延迟导入、单例、降级与重试，不二次构造。|
|TASK-282|SC-274 / TEST-274|knowledge/test/query/bge_probe.py、knowledge/test/query/test_bge_probe.py|拒绝不完整输入、非有限值、错行和降级，按受控本机进程读取合成目录。完整样本每条都有 1024 维稠密和非空归一稀疏向量。|
|TASK-283|SC-275 / TEST-275|knowledge/test/query/bge_replay.py、knowledge/test/query/test_bge_replay.py|校验两路设备、查询、字段和限制。拒绝错范围、重排降级和缺测，保持每个原片的字符串编号，逐题给出融合和重排顺序、引用、结论。|
|TASK-284|SC-276 / TEST-276|knowledge/test/query/bge_cases.py、docs/evaluations/phase-7.42-bge.md、knowledge/test/query/test_bge_cases.py|保留每题分母和失败，报告 Recall@1、Recall@3、MRR 与分组判断、设备、时长和局限。真实检索服务与独立保留集保持待验证。|

TASK-285。先固定题目，再逐项 RED、GREEN、回归。按[工程命令](../engineering/agent-checks.md)核对两套目录基础与扩展无失败或跳过。另查独立运行时 CPU 目标、实际分数与两次结果稳定性。归档前记录真实输出，核对恢复包与规格。

## 启动决定

2026-12-27，Codex 依据委托批准本地有界实测与兼容修复。工作树 codex/agentic-rag，基点 5962915。已核对编号、真实导入和检索调用链与本机缓存文件。OpenSpec 严格 55/55。使用原工程已有模型环境作为隔离子进程的解释器，不改变其包或配置。
