# Phase 7.85 · 让双频会话页过期后可从仓库重新打开，并且在已有进程运行时复用原会话

2026-12-27，Codex 依据[委托](delegation-2026-12-27.md)受托批准以下本地范围。用户未亲自验收。

[提案](../../openspec/changes/archive/2026-12-27-launch-session-manual-preview/proposal.md) · [设计](../../openspec/changes/archive/2026-12-27-launch-session-manual-preview/design.md) · [增量](../../openspec/changes/archive/2026-12-27-launch-session-manual-preview/specs/session-manual-launcher/spec.md) · [任务](../../openspec/changes/archive/2026-12-27-launch-session-manual-preview/tasks.md)

PRD-001 B1，ADR-008、010、012，SPEC-125，SC/TEST-402 至 404，TASK-449 至 452。

以上版 7.84 为父，仅新增本机 codex/agentic-rag-session-launcher-verified。开发与重放回归、插件、OpenSpec 和既有宿主复用均须通过。无新增依赖。

只给 7.81 的合成页增加显式启动选项和 Windows 双击入口。复用现有进程检查、独立锁、环境白名单和超时逻辑。仅监听 127.0.0.1:18776 八小时。可为该页单独选用本机隔离解释器，不改通用配置。未提供时沿用原有解释器选择规则。允许在本机未跟踪的预览配置目录首次登记当前隔离解释器，仅用于本页。不得停止、替换已运行进程，不改变默认双页、模型页、原业务入口和存储。

从宿主提取只依赖标准库的页面转换与固定命令，复用模板并按完整字节检查。前后核对真实监听者、解释器、工作目录、参数、启动时间和父进程。与旧手册页和模型选项互斥。检查模式仅探测，启动模式最多派生一次，打开前再确认。两侧验证老页面字节、所有启动分支及旧入口回归。实机仅复用当前宿主，重放目录对同一端口必须拒绝，冷启动派生和故障用替身验证。回退到 7.84，保留原手工命令。
