# Phase 7.79 · 按实际引用占用保护必要证据

2026-12-27，Codex 依据[委托](delegation-2026-12-27.md)受托批准以下本地范围。用户未亲自验收。

[提案](../../openspec/changes/archive/2026-12-27-preserve-byte-limited-evidence/proposal.md) · [设计](../../openspec/changes/archive/2026-12-27-preserve-byte-limited-evidence/design.md) · [增量](../../openspec/changes/archive/2026-12-27-preserve-byte-limited-evidence/specs/context-byte-coverage/spec.md) · [任务](../../openspec/changes/archive/2026-12-27-preserve-byte-limited-evidence/tasks.md)

PRD-001 B1、ADR-006、009、010、012，SPEC-119，SC/TEST-384 至 386，TASK-425 至 428。

以 7.78 本机核验树为父，仅建立 codex/agentic-rag-context-coverage-verified，不推送。

仅调整候选 ContextManager 在证据超窗时的同目标同方向选择。按实际序列化字节选取代表，保留独立反证优先、完整引用、确定性次序、权限和到期检查。充足窗口清单逐字不变。不得放宽答案验证、变动模型或切换默认图。

预先计量每个公开引用在 JSON 数组中的 UTF-8 成本，计入转义、坐标、片号和全部元数据。仅在总量超窗时按此成本分配同一方向的代表。固定 D1 与 D2 两个合成目标，以 1 至 128 段前缀改变同一原句在重复资料中的位置。旧版精确预算 636 字节只通过 102/128，修复要求 128/128 可核验；635 字节不能伪造支持。补充反证、冲突与完整候选交付。预算以序列化字节计，并非真实 token。退回 7.78 可撤销。
