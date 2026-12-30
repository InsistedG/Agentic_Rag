# Phase 7.72 · 为双频工作台提供可重复使用的本机启动入口

2026-12-27，Codex 依据[委托](delegation-2026-12-27.md)受托批准以下本地范围。用户未亲自验收。

[提案](../../openspec/changes/archive/2026-12-27-launch-display-preview/proposal.md) · [设计](../../openspec/changes/archive/2026-12-27-launch-display-preview/design.md) · [增量](../../openspec/changes/archive/2026-12-27-launch-display-preview/specs/display-preview-launcher/spec.md) · [任务](../../openspec/changes/archive/2026-12-27-launch-display-preview/tasks.md)

PRD-001 B1、ADR-010、012，SPEC-112，SC/TEST-363 至 365，TASK-397 至 400。

以本机 7.71 为父，验证后仅增加 codex/agentic-rag-display-launcher-verified 本机版本，不推送。

新增 start-display-preview.cmd，沿用现有预览启动器，提供独立互斥选项 --live-display、--check 与 --no-open。只读取本地 python、bge、lite 路径，复用 18772 独立服务，保留已有服务和页面。只调整静态页面组装的标准库依赖，保持实际字节、九题与提交规则一致。限制在本机，禁用外部请求、真实资料与推送。

检查解释器、根目录、固定参数、两次进程归属和精确页面字节，已有端口身份不明不接管。只读检查不启动、不抢锁、不开网页。单独启动锁、服务锁、预热等待、超时、配置缺失和异常均须验证。真实运行 --check 与 --no-open 复用原预览并验证进程未变，不重复加载模型。首次拉起与故障走替身，真实服务启动沿用 7.69 已验命令。保留旧模式。移除新入口并恢复 7.71 即可回退。
