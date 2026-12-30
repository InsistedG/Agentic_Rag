# 双屏咨询中的型号澄清

## Why

本机多轮实测和两种 HTTP 模式均可复现，双屏待补后输入“D2？”会清掉主机、两屏及模式，却仍提示只补型号。再发 D2 也无法继续。已确认 D1 后试探更正同样会要求用户自行重述条件。

## What Changes

在隔离多轮页区分待补条件和已确认型号。用户试探单一扩展坞时只澄清，明确答复后重新查证。已确认接法受到质疑时停用该配置并给出可重新提交的完整问法。

## Capabilities

### New Capabilities

- `pending-dock-confirmation` — 双屏咨询中的型号澄清。

### Modified Capabilities

无。

## Impact

[审批单](../../../../docs/reviews/phase-7.5-start.md)。只允许本机多轮合成宿主显式开启。保留旧 Dialog、User 层和 SC-141 默认失效语义。无新增持久化数据、记忆层、模型请求、客户端消息缓存或接口字段。无需改变页面协议。
