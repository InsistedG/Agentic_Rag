# Phase 7.107 · 正式建设长期记忆

2026-12-28 · 用户在讨论自动提取、跨会话召回、更正、遗忘、规划融合和管理页后明确要求实施。沿用[受托验收](delegation-2026-12-27.md)。PRD-001 B1，ADR-008、009、010、012，SPEC-147。仅在独立真实页新增可关闭的浏览器授权空间，沿用指定官方 DeepSeek API、本地 BGE 和现有内嵌 Mem0。未授予匿名用户账户权限。暂缓登录注册、跨设备、迁移、默认查询切换、外部发布。

[提案](../../openspec/changes/archive/2026-12-28-learn-shopping-preferences/proposal.md) · [设计](../../openspec/changes/archive/2026-12-28-learn-shopping-preferences/design.md) · [场景](../../openspec/changes/archive/2026-12-28-learn-shopping-preferences/specs/shopping-profile/spec.md) · [任务](../../openspec/changes/archive/2026-12-28-learn-shopping-preferences/tasks.md)

对照 7.106 固定选品手册问答，关闭授权不改变旧报文。固定 B3-241H，用明确的 HDMI 偏好与无接口名的追问，检查同一浏览器重开后上下文命中、原文归属、改选与遗忘，另测异主、时钟、失败和版本竞争。隔离泄漏、失效复活、未授权写入、虚构来源任一发生即退回。真实 SDK 与真实浏览器单列。记忆只允许结构化偏好，应用最多三条，提取最多增加一次模型调用。页面明示外发及计费。可用 -NoMemory 关闭或退回原 /api/ask。无质量提升或生产发布承诺。
