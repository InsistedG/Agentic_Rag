# Phase 7.76 · 为手册原文页提供可重复使用的本机启动入口

2026-12-27，Codex 依据[委托](delegation-2026-12-27.md)受托批准以下本地范围。用户未亲自验收。

[提案](../../openspec/changes/archive/2026-12-27-launch-manual-reader/proposal.md) · [设计](../../openspec/changes/archive/2026-12-27-launch-manual-reader/design.md) · [增量](../../openspec/changes/archive/2026-12-27-launch-manual-reader/specs/manual-reader-launcher/spec.md) · [任务](../../openspec/changes/archive/2026-12-27-launch-manual-reader/tasks.md)

PRD-001 B1、ADR-010、012，SPEC-116，SC/TEST-375 至 376，TASK-413 至 415。

以上版 7.75 为父，仅增加本机 codex/agentic-rag-manual-launcher-verified，不推送。

独立 start-manual-preview.cmd 及 --live-manual 互斥选项。复用已验的模型目录、解释器、插件校验和隐藏启动。命令固定 18773 对应的 --manual 模式。只读检查和重复启动要求回环端口、命令、工作树、进程创建时间及页面内容匹配。不开新端口、不开启新的模型能力或外部访问。

页面实际由分块器生成。独立轻量检查按归档的 7.75 页面长度和 SHA-256 逐次核对，以免加载模型依赖。任何模板与语料变化都必须先复验再更新指纹。锁独立，超时或错误归属不得打开。实机只读和复用时检查同一进程与 18771、18772 的兼容性，首次启动及故障使用替身。旧入口和已有服务不变。回退到 7.75 即可。
