# Phase 7.58 · 双屏问句中的显式刷新率

2026-12-27，Codex 依据[委托](delegation-2026-12-27.md)受托批准。关联 PRD-001 B1、ADR-003、008、010、012、SPEC-098、SC/TEST-320 至 322、TASK-340 至 343。

[目标与边界](../../openspec/changes/archive/2026-12-27-accept-explicit-display-rate/proposal.md) · [增量](../../openspec/changes/archive/2026-12-27-accept-explicit-display-rate/specs/explicit-display-rate/spec.md) · [设计与回退](../../openspec/changes/archive/2026-12-27-accept-explicit-display-rate/design.md) · [任务](../../openspec/changes/archive/2026-12-27-accept-explicit-display-rate/tasks.md)

新增模式等价写法，保留单轮问句和原有多轮目标规范化。旧代码只接收 p 和数字间可选的空格。先逐层验证失败，再改共用解析。新写法和空格对照须有相同结论、原片号、来源和步骤。真实 BGE 五题使用[冻结口径](phase-7.55-end.md)。含 120Hz 时不得套用 75Hz。补充、更正与非法问句以会话状态和工具执行为准。核对同步、流式、浏览器和开发及恢复目录回归。仅重启本次空闲的合成预览。可回退[7.57 本地分支](phase-7.57-end.md)，不更改外部依赖或默认图。

## 本机版本复审

按用户纳入 Git 版本管理的要求与 [7.57 受托范围](phase-7.57-start.md)批准在该阶段通过、正式归档后，从 7.57 核验提交 f46c129086304baec2f2f3ec08f9f88ea8887c8a 新建本地 codex/agentic-rag-display-verified。仅保存本期已列文件及 OpenSpec。用两份完整包分别从空库核验父链、状态和每个文件，最终包再运行显式刷新率、多轮、原有边界和单轮交付专项。保留开发树和其他引用，不推送。失败时保留 7.57。
