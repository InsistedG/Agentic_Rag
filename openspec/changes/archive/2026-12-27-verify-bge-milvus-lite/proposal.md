## Why

本机 BGE 经 Milvus Lite 到核验答案。现有工作台只计算内存内积，SDK 解码测试不能证明真实服务端的过滤、主键和混合检索兼容。

## What Changes

新增显式离线命令。仅在本机临时目录启动回环 gRPC，临时包使用 Milvus Lite 3.2.2 和 faiss-cpu 1.10.0，沿用 PyMilvus 2.6.12 及本机权重。仅 45 条合成手册、10 个预编码查询。模拟规划和 HyDE 文本。不开放新网页、不动默认服务、VMware、生产索引、业务依赖或旧题集。

## Impact

PRD-001 B1、ADR-005、006、010、012，SPEC-100，SC/TEST-325 至 327，TASK-347 至 350。
