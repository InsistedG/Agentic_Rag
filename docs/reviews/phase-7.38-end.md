# Phase 7.38 · 原片主键与引用核对受托验收

[委托](delegation-2026-12-27.md) · [启动](phase-7.38-start.md) · [逐条对照与命令](../evaluations/phase-7.38-comparison.md) · [运行架构](../architecture/local-agent-runtime.md)

## SPEC-081 证据

- TASK-266，SC-262 / TEST-262。test_milvus_hit_identity 原先 22 失败、32 通过。PyMilvus 实际解码合成包，经真实向量与 HyDE 节点证实错号被接受。沿用 decimal_id 校验两处显式同名编号，单行无效时沿用原来 invalid 记录和原始位次，修正后 54 通过。
- TASK-267，SC-263 / TEST-263。test_milvus_identity_delivery 原先 6 失败、10 通过，外层浮点、相邻错号和混合两行分别在同步与 SSE 中错误交付。修正后 16 通过。连同 test_citation_origin_delivery、test_citation_origin_trace、test_manual_scope_rank、test_retrieval_projection 共 232 项通过，6.67 秒。
- 根说明、文档导航和本机运行图已标明工作树、恢复包和两个合成目录的范围。按 Web 节点与配置核对默认清单，按调度源码复核流程图内的函数位置。独立 Mermaid 与 jsdom 解析 8 张架构图均通过。
- TASK-268。开发树 agent_acceptance 5785 通过，132.89 秒，扩展组 426 通过，45.39 秒。独立重放树 fbb832cf4f4067e925295a4d5588ec9479ef8b70 分别 5785 通过，129.80 秒和 426 通过，45.01 秒。均零跳过，有既有的 langchain-community 和 Starlette AnyIO 弃用警告各一条。两组重叠。七组硬条件两次通过，release=false，holdout 与 semantic 为空。

## 受托决定

2026-12-27，Codex 通过上述本机候选。SDK 合成故障和多轮 ASGI 宿主都已复验，真实 Milvus 检索、商品质量及长期记忆未验证。缺少原片编号时沿用原规则，未用通用主键或外层列补齐。原预览页使用无外层重复主键的合成目录，没有改前端或把模拟网页当成真实数据库验收。
