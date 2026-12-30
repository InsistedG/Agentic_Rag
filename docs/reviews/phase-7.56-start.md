# Phase 7.56 · Windows 本机模型工作台启动

2026-12-27，Codex 根据[委托](delegation-2026-12-27.md)受托批准。承接[本机 BGE 实测](phase-7.55-end.md)，关联 PRD-001 B1、ADR-005、012、SPEC-097、SC/TEST-317 至 319、TASK-336 至 339。

[目标与非目标](../../openspec/changes/archive/2026-12-27-launch-live-bge-workbench/proposal.md) · [设计与回退](../../openspec/changes/archive/2026-12-27-launch-live-bge-workbench/design.md) · [规格](../../openspec/changes/archive/2026-12-27-launch-live-bge-workbench/specs/live-bge-launcher/spec.md) · [逐文件任务](../../openspec/changes/archive/2026-12-27-launch-live-bge-workbench/tasks.md)

按既定 TDD 先核对实际模板、命令、旧启动器和三端口兼容。只在独立工作树的忽略目录中准备本机路径，不改用户安装和默认服务。检查模式不得启动模型。需检查一次真实冷启动、重复请求启动、权重及进程异常、复用、浏览器体验与双目录基础、插件、OpenSpec 回归。路径未确认或端口已有其他服务时保留原服务。失效可回退 7.55 前台命令。
