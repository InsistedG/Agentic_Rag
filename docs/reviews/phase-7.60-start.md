# Phase 7.60 · 本机 BGE 经 Milvus Lite 到核验答案

2026-12-27，Codex 依据[委托](delegation-2026-12-27.md)受托批准以下本地范围。用户未亲自验收。

[提案](../../openspec/changes/archive/2026-12-27-verify-bge-milvus-lite/proposal.md) · [设计](../../openspec/changes/archive/2026-12-27-verify-bge-milvus-lite/design.md) · [增量](../../openspec/changes/archive/2026-12-27-verify-bge-milvus-lite/specs/bge-milvus-lite/spec.md) · [任务](../../openspec/changes/archive/2026-12-27-verify-bge-milvus-lite/tasks.md)

PRD-001 B1、ADR-005、006、010、012，SPEC-100，SC/TEST-325 至 327，TASK-347 至 350。

受托批准本机版本保存。以 7.58 已验收本机提交 38f5d6c 为基点，独立库仅纳入这两期已列文件及归档，逐期核对差异与清单，生成完整 bundle 并在空库还原。复跑专项和真实 Lite，成功后仅新增 codex/agentic-rag-lite-verified 本机分支，不移动开发分支、不推送。

新增显式离线命令。仅在本机临时目录启动回环 gRPC，临时包使用 Milvus Lite 3.2.2 和 faiss-cpu 1.10.0，沿用 PyMilvus 2.6.12 及本机权重。仅 45 条合成手册、10 个预编码查询。模拟规划和 HyDE 文本。不开放新网页、不动默认服务、VMware、生产索引、业务依赖或旧题集。

不接受端点、库名或现有数据目录。实例独占临时目录和随机回环端口，集合固定 bge_replay。校验写入回执和读回，再将真实 describe_collection 及 hybrid_search 返回交给原 Agent。按单次任务核对绑定与 SDK 参数，使用真实服务分数，禁止内存替代。复用原实时重排、核验、同步及流式交付，不以 Lite 与内积原始分数相等作为条件。以五题逐题核对、双目录复验与退出释放临时资源为通过条件。缺失任何一项则该集成不通过，仍可用 7.58 原工作台。
