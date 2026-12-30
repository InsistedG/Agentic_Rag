# 限制候选 Agent 发给模型的单次生成上限

## Why

同步候选已在发出请求前预留回复空间，收到结果后校验 UTF-8 字节。然而在真实 SDK 与内存传输中，结构化模型配置 reply=128 的请求未携带生成上限，或延用客户端的 8192，透传额外参数也能覆盖。仅在事后丢弃超长回答无法限制请求本身。

## What Changes

在受控的同步 Chat Completions 中给每次请求单独指定正整数输出 token 上限。结构化模型以本次 reply 数值为上限，HyDE 与图谱抽取为 2048，同时保留更小的已配置限制。拒绝可能覆盖上限的透传参数。保留后验字节和完整性校验，不能把 token 上限当成字节数、实际用量或费用。

## Capabilities

### New Capabilities

- `agent-completion-ceilings` — 限制候选 Agent 发给模型的单次生成上限。

### Modified Capabilities

无。

## Impact

只调整候选同步 ChatOpenAI 每次请求的参数与原有输出校验衔接，保持模型名、提示、依赖、预算口径、共享对象和默认图。保留模型返回后独立校验，覆盖超长多字节与截断。隔离实测全部使用 httpx.MockTransport 和合成输入，外部请求为零。失败时关闭候选真实模型装配，回退该次副本限制并保留反例。
