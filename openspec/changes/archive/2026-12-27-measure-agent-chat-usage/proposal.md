# 核对候选查询每轮模型回报的 Token 用量

## Why

受控请求已经预留 UTF-8 字节并限制生成上限，运行结束却无法从同一份预算核对实际返回的模型用量。规划、重新规划、HyDE 与知识图谱可能共享一次查询的额度，累加不完整回执会低报。

## What Changes

在单轮 Budget 中提供独立的 chat_usage() 快照，仅核对本轮受控同步 Chat Completions 原始回包的三项用量。保留预留与有效回报次数，全部预留都有合法回报且至少一次才展示合计，缺项保持未知。HTTP 失败、截断、无用量和未知价格不猜数。不改变模型行为、原始预算、对外字段和上线门槛。

## Capabilities

### New Capabilities

- `agent-chat-usage` — 核对候选查询每轮模型回报的 Token 用量。

### Modified Capabilities

无。

## Impact

只允许同步候选的内部只读统计，快照字段为 reserved、reported、prompt_tokens、completion_tokens、total_tokens、cost。按预留模型调用为分母，无传输、失败或不完整响应不能补齐其覆盖。按完整协议校验通过的回包计，后续应用层拒绝正文时仍须保留用量。真实计价、HTTP 对外字段、观测导出和质量报告不变。回退移除用量记录入口和内部快照，继续保留原字节与调用数预留。
