# 限制候选 Agent 发给模型的单次生成上限

## Context

同步候选已在发出请求前预留回复空间，收到结果后校验 UTF-8 字节。然而在真实 SDK 与内存传输中，结构化模型配置 reply=128 的请求未携带生成上限，或延用客户端的 8192，透传额外参数也能覆盖。仅在事后丢弃超长回答无法限制请求本身。

## Goals / Non-Goals

只调整候选同步 ChatOpenAI 每次请求的参数与原有输出校验衔接，保持模型名、提示、依赖、预算口径、共享对象和默认图。保留模型返回后独立校验，覆盖超长多字节与截断。隔离实测全部使用 httpx.MockTransport 和合成输入，外部请求为零。失败时关闭候选真实模型装配，回退该次副本限制并保留反例。

## Decisions

在受控的同步 Chat Completions 中给每次请求单独指定正整数输出 token 上限。结构化模型以本次 reply 数值为上限，HyDE 与图谱抽取为 2048，同时保留更小的已配置限制。拒绝可能覆盖上限的透传参数。保留后验字节和完整性校验，不能把 token 上限当成字节数、实际用量或费用。

### TASK-263 结构化生成上限

knowledge/processor/query_process/agent/model.py、knowledge/test/query/test_sdk_generation_cap.py。最终请求仅有一个与本次上限相符的参数，异常限制在网络前拒绝。无共享实例污染，原有超时、取消、单次尝试与完整答案要求继续成立。

### TASK-264 检索工具生成上限

knowledge/processor/query_process/base.py、knowledge/test/query/test_tool_generation_cap.py、docs/engineering/agent-checks.md。两种工具的实际请求都受限，保留图谱 JSON 要求和当前调用记账。禁止无效回复进入后续检索。

## Risks / Trade-offs

只改受控运行的客户端副本，不更改独立直接调用、未受控默认图和框架代理。客户指定的更小正整数必须保留。

仅核验本机内存传输与合成证据。第三方是否遵守参数、计费单位、推理 token 及实际语义效果须另外评测。
