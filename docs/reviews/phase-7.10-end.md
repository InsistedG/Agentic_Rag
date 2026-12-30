# Phase 7.10 · 结构化模型的单次请求与剩余时限验收

[启动记录](phase-7.10-start.md) · [委托](delegation-2026-12-27.md) · [复验环境](../engineering/agent-checks.md) · [逐项命令](../../openspec/changes/archive/2026-12-27-bound-structured-model-dispatch/tasks.md)

本阶段仅运行本地隔离验证。业务模型、商品手册、向量与图谱客户端均采用合成替身。以下各组存在重叠。

|任务|规格|场景与测试|选择器|失败和原样复验|
|---|---|---|---|---|
|TASK-151|SPEC-055|SC-173 / TEST-173|test_sdk_dispatch|10 失败、10 通过 → 20 通过。规划和写作限流、超时和 503 从 3 次 SDK 尝试降至 1 次。|
|TASK-152|SPEC-055|SC-174 / TEST-174|test_sdk_scope|28 失败、3 通过 → 31 通过。普通与 JSON 入口、并发复用、撤销和过期均覆盖。|
|TASK-153|SPEC-055|SC-175 / TEST-175|test_planner_protocol|10 失败、10 通过 → 20 通过。初始计划的版本、大小和拓扑均已核验。|

## TASK-154 受托验收

联合定向 179 项通过。基础 2913 项通过（66.02 秒），恢复与观测插件组 366 项通过（41.53 秒），各一条既有 langchain-community 弃用提示。两次配对复验通过。LOCAL_CHECKS 通过，release 仍为 false。启动器 --check 两页都在，OpenSpec 24/24，git diff --check HEAD 无错误。

按[复验环境](../engineering/agent-checks.md)执行基础入口、恢复和观测插件组，以及 test_memory_pairs 和 test_benchmark_pairs_matrix。冻结 12 题按补查上限 0、1、2 匹配 11、12、12 题，B1 为 7/8、8/8、8/8。检索 29、36、36 次，引用原片 22、23、23 条。记忆五种配置各 45 轮，无记忆 34，Session 和两组只读投影各 45，User 按原会话口径 40、按授权规则 45，各组污染计数为零。以上是合成开发集，真实模型、线上费用时延、语义指标和保留集未测。

首轮 D2 系统消息仍为 1028 字节、数据 494、合计预留 3698。提示说明任务依赖、覆盖、去重与整数版本，响应上限不变。重规划复用的 Schema 由 782 增至 840 字节，极限时会更早耗尽预算。

实测 langchain-openai 1.2.1、openai 2.38.0、httpx 0.28.1。只限定同步受控 ChatOpenAI 的 SDK 尝试、请求参数和四项 I/O 时限。未对不受控调用承诺上限，无法撤回已发请求。独立复核还发现 307/308 在同一次 SDK 尝试内可能二次 POST，多条 choices 也可能被 LangChain 截为首条。两项均需另行修复后才可接入真实客户端。合成目录另测发现附带「注意」前缀的同范围反证可能漏判，列为下一轮业务阻断项。

2026-12-27，Codex 依据本次委托通过以上本机增量，同意归档并同步 SPEC-055。默认图、发布条件、生产质量和 Phase 4 独立页面均不在本次结论内。可按[启动记录](phase-7.10-start.md)回退。
