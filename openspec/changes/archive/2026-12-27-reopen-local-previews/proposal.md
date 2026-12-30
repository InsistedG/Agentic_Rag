# 可重复打开的本地合成体验

## Why

两个合成宿主仅运行一天，重启后原链接失效，不能要求用户自行安装或排查插件。

## What Changes

让用户在本机回环服务退出后双击一次重新体验多轮和恢复。只服务于原合成页面，不接真实客户、模型或数据库。

## Capabilities

### New Capabilities

- `local-previews` — 同机启动与现有页面复用。

### Modified Capabilities

无。

## Impact

[范围与判据](../../../../docs/reviews/phase-7.1-start.md)。不添加系统服务、定时任务、防火墙例外、默认端口切换或联网安装。不读取 .env，不提交本机路径、二进制依赖和配置。拒绝陌生占用，不结束现有进程，不试探已被禁用的地址。
