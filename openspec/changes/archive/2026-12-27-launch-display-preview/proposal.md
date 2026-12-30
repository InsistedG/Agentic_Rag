## Why

为双频工作台提供可重复使用的本机启动入口。现有服务到期后只能从命令行启动，已启动时也缺少与 Qwen 五题工作台同等的只读检查。

## What Changes

新增 start-display-preview.cmd，沿用现有预览启动器，提供独立互斥选项 --live-display、--check 与 --no-open。只读取本地 python、bge、lite 路径，复用 18772 独立服务，保留已有服务和页面。只调整静态页面组装的标准库依赖，保持实际字节、九题与提交规则一致。限制在本机，禁用外部请求、真实资料与推送。

## Impact

PRD-001 B1、ADR-010、012，SPEC-112，SC/TEST-363 至 365，TASK-397 至 400。
