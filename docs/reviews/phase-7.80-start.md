# Phase 7.80 · 已确认接法后允许单独更正刷新率或分辨率

2026-12-27，Codex 依据[委托](delegation-2026-12-27.md)受托批准以下本地范围。用户未亲自验收。

[提案](../../openspec/changes/archive/2026-12-27-revise-session-display-mode/proposal.md) · [设计](../../openspec/changes/archive/2026-12-27-revise-session-display-mode/design.md) · [增量](../../openspec/changes/archive/2026-12-27-revise-session-display-mode/specs/session-display-revision/spec.md) · [任务](../../openspec/changes/archive/2026-12-27-revise-session-display-mode/tasks.md)

PRD-001 B1、ADR-003、008、010、012，SPEC-120，SC/TEST-387 至 389，TASK-429 至 432。

以上版 7.79 为父，仅增加本机 codex/agentic-rag-display-revision-verified，不推送。 上版归档后独立空仓恢复 3,769 项通过，核验点 39fe723c。以原合成会话 1080p 75Hz D2 为对照，三句更正均为 clarify 且零检索。要求每次明确更正后四目标各有新检索，旧证据泄漏、越权和过期交付均为零，双侧离线回归和规格全过，生产门槛保留。

仅限显式启用多轮承接的 session 层、已确认 setup 和批准的扩展坞目录。识别改成、改为、换成或更正为加一个带单位的参数，可显式指定匹配的字段名。重建同一接法，四项重新取证。疑问不执行更正，撤下原接法并提示完整新问。禁止多值、混合改动、断裂单位、过期和跨会话承接。保留原资料、前端模板、持久化形状和授权。

复用会话更正的版本、撤销、失效、补查与终态核验。先用受信解析器核对完整问法、目标、端口角色及新模式，未知、失败与冲突不写新目标。模拟资料只有 75 Hz，60 Hz 或 120 Hz 需显示缺少对应证据，不能从旧模式复制答案。成功更正另以限定合成资料夹具证明。使用原多轮宿主的 --port 18775 运行独立进程，仅回环、八小时。旧 18765 不重启。退回 7.79 可撤销。
