# 干净环境安装与恢复插件归属

## Why

中文 Windows 的默认解释器在读取含中文注释的 UTF-8 清单时以 GBK 解码失败。现有大环境有四项无关的包冲突，版本探针也无法区分插件来自基础环境还是指定目录。

## What Changes

确保查询、恢复与观测的依赖清单在中文 Windows 默认编码下可读取，提供全新隔离环境复现证据，恢复页只信任指定插件目录内的 SQLite 实现。

## Capabilities

### New Capabilities

- `clean-agent-environment` — 干净环境安装与恢复插件归属。

### Modified Capabilities

无。

## Impact

[审批单](../../../../docs/reviews/phase-7.17-start.md)。不更改原解释器、已选启动路径或已运行服务，不引入模型或生产数据，不改业务行为与评测门槛。
