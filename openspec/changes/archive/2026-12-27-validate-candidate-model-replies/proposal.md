# 候选模型拒绝信号、派发与写作窗口

## Why

本机 LangChain 用内存合成 ChatCompletion 复现。正文合法且 finish_reason 为 stop，但另带拒绝信号时，D2 的规划、分级或核验仍会给出可行并取得成功记忆资格。HyDE 和图谱也会继续查。预算预留期间撤销仍会派发。A1 的七条重复支持证据在 4500 字节窗口下会挤掉写作请求，手动缩至一条则可完成。

## What Changes

在候选路径拒收矛盾或未完成的模型响应，预留后重新检查派发资格，为写作模型按实际消息开销保护可容纳的关键证据。

## Capabilities

### New Capabilities

- `candidate-model-replies` — 候选模型拒绝信号、派发与写作窗口。

### Modified Capabilities

无。

## Impact

[审批单](../../../../docs/reviews/phase-7.8-start.md)。不接外部服务、不改默认查询图、评分规则、总预算或模型版本，不改变 HTTP 协议和记忆归属。只验收本机合成行为。
