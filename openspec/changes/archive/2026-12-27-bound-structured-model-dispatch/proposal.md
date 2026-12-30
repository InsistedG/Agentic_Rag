# 结构化模型的单次请求与剩余时限

## Why

在本机 SDK 内存传输层复现，给规划或写作只预留一次预算，顺序返回 429、429、200 时仍观察到三次 POST，并得到成功答案。首次 503 即撤销也不能阻止 SDK 自动重试。首轮计划 Schema 未表明仅接受版本 1。

## What Changes

让按运行作用域注入的同步 ChatOpenAI 结构化请求使用剩余时限并禁用 SDK 隐式重试，拒绝无效调用配置，保持共享客户端不变，让初始计划约束与准入校验一致。

## Capabilities

### New Capabilities

- `structured-model-dispatch` — 结构化模型的单次请求与剩余时限。

### Modified Capabilities

无。

## Impact

[审批单](../../../../docs/reviews/phase-7.10-start.md)。不改默认查询或导入客户端、不引入在线连接、不配置密钥、不承诺终止已发往远端的请求，不添加真实模型或收费。不扩展至异步、第三方自定义执行器或任意服务商。
