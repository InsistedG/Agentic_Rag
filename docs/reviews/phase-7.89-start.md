# Phase 7.89 · 在独立页面核验多轮双屏接法，逐项对照手册原句和当前设备

2026-12-27，Codex 依据[委托](delegation-2026-12-27.md)受托批准以下本地范围。用户未亲自验收。

[提案](../../openspec/changes/archive/2026-12-27-preview-catalog-session-workbench/proposal.md) · [设计](../../openspec/changes/archive/2026-12-27-preview-catalog-session-workbench/design.md) · [增量](../../openspec/changes/archive/2026-12-27-preview-catalog-session-workbench/specs/catalog-session-preview/spec.md) · [任务](../../openspec/changes/archive/2026-12-27-preview-catalog-session-workbench/tasks.md)

PRD-001 B1，ADR-008、010、011、012，SPEC-129，SC/TEST-416 至 419，TASK-467 至 471。

以上版 7.88 为父，仅新增本机 codex/agentic-rag-session-preview-verified。要求开发及独立重放组合、插件、OpenSpec、专项、页面实际操作和空仓恢复通过。浏览器若无法访问须记录待验。

仅在 127.0.0.1:18777 开启八小时合成预览。单页内存状态，保留 18776、默认站和所有原入口。仅 H1、D1/D2/D3/D5、S1、S2 共 35 片合成资料。只展示已核验终态的原句和可追踪片号。候选图、会话、版本与交付沿用现行实现，规划模型、检索和重排继续使用离线替身。无新依赖、真实资料和外发。

复用 agent_preview.serve 和 create_session_workbench，显式原点、身份、主机和页面策略。单一启动器增加独立互斥开关，沿用隔离解释器并复核进程归属与页面字节。输入区明确区分预填与当前记忆，用户点击才发送。仅有可沿用的设备或待补目标时提供对应短答。每轮先撤下旧证据，收到唯一终态后回读设备状态，过期、冲突、异常与断流隐藏旧结果，保留草稿，禁止自动重发。用纯文本渲染，片号全程使用字符串。回退时停用新开关，沿用 7.88 与独立旧页。
