# 按应用实例接入单轮 Agent 查询

## Why

正式同步和 SSE 共用模块级 query_app。候选仅在独立演示中通过替换全局变量运行，无法安全地让多个应用选择各自的图。任务队列只按 task_id 认领，同一主体在另一个实例有可能拿走已验证的终态。

## What Changes

允许服务端在构造 FastAPI 查询应用时显式选择候选运行器。将受信的商品目录与资料快照、每轮工具权限、动态计划和核验后交付串起来，默认入口和客户端契约保持原样。

## Capabilities

### New Capabilities

- `agent-query-host` — 按应用实例接入单轮 Agent 查询。

### Modified Capabilities

无。

## Impact

[审批单](../../../../docs/reviews/phase-7.19-start.md)。不默认切流，不放开外部资源，不改生产部署与现有预览宿主，不从请求选择工具、计划、模型、快照或应用。候选仅单轮查询，不写入历史与记忆，不改变共用身份、历史和删除接口。
