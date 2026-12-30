# 核对 Milvus 命中主键与证据原片编号

## Context

实际导入将 chunk_id 定义为 INT64 主键。使用 PyMilvus 2.6.12 解码合成 SearchResultData，主键 9007199254740993 与内层原片号 9007199254740994 不同。当前单品核验按内层编号发布引用并判可写入。这是受控故障注入，没有连接服务端。

## Goals / Non-Goals

只收紧经过现有检索适配器的显式双编号校验，兼容平面记录和旧字典形状，不调整过滤、排序、权重、数据库结构、导入、依赖、模型或真实数据。两种交付各 8/8，错误引用和错误记忆为零。故障时停用冲突来源，撤回本次增量并保留反例。同步梳理 README.md、docs/README.md 和 docs/architecture/local-agent-runtime.md 的本机交付与证据范围。

## Decisions

在检索适配器中对同时明确提供外层和内层 chunk_id 的命中逐条做无损核对。非法、缺失内层或两处不一致的命中不能用作证据。保留合法同批行、原始位次和既有错误分类。不得推断通用 id 与原片同义，也不得用外层主键补齐缺列。

### TASK-266 真实 SDK 的双编号校验

knowledge/processor/query_process/retrieval/adapters.py、knowledge/test/query/test_milvus_hit_identity.py。单条冲突不能得到证据，混合结果保留正确原片及原始名次。长整型精度保持，通用 id 不自动当成 chunk_id。

### TASK-267 进入报告之前的证据归属

knowledge/test/query/test_milvus_identity_delivery.py、docs/evaluations/phase-7.38-comparison.md。错号行不得进入引用、来源或记忆。合成咨询两种交付均核对当前设备，正确原片能继续交付。

## Risks / Trade-offs

不能依赖 Hit.get 判断外层列存在，必须检查明确键。验证含通用主键的兼容行为。

两种交付分别使用同号、仅内层、通用 id、缺内层、相邻错号、外层浮点、内层布尔和混合八种情况。不得因一个坏行丢掉独立好行。
