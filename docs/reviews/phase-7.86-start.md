# Phase 7.86 · 让 B1 候选多轮查询使用服务端冻结的接法目录与规划器

2026-12-27，Codex 依据[委托](delegation-2026-12-27.md)受托批准以下本地范围。用户未亲自验收。

[提案](../../openspec/changes/archive/2026-12-27-bind-catalog-session-query/proposal.md) · [设计](../../openspec/changes/archive/2026-12-27-bind-catalog-session-query/design.md) · [增量](../../openspec/changes/archive/2026-12-27-bind-catalog-session-query/specs/catalog-session-query/spec.md) · [任务](../../openspec/changes/archive/2026-12-27-bind-catalog-session-query/tasks.md)

PRD-001 B1，ADR-003、008、010、012，SPEC-126，SC/TEST-405 至 408，TASK-453 至 457。

以上版 7.85 为父，仅新增本机 codex/agentic-rag-catalog-session-verified。开发与独立重放回归、插件、OpenSpec 及八道配对均须通过。无新增依赖。

新增显式构造的本机进程内同步候选，在真实登记且归属当前实例的任务内执行。复用单轮工具授权、目录校验、规划器、证据核验与 Memory Manager。只使用每实例独有的内存 SQLite，支持服务端目录中指定的接口与双屏接法。原 HTTP、SSE、预览、用户记忆、存储及默认单轮入口行为保持不变。禁止从请求传入服务端资源、会话权限、记忆来源和外部服务。不作真实语义或生产评测。

提取单轮现有的工具运行、意图核对和决策服务构造，先锁定基线。新宿主使用登记任务派生会话授权与内部事件键，拒绝其它宿主、失效任务、流式请求及越权状态。按受信目录完整解析双屏设备与端口，只有明确的单一缺项可形成短期目标。补全、更正、复查全部回到原授权与核验链。试探不检索，未知或冲突不存为已确认。以同目录的八题为配对基线，另用非示例型号检验泛化。不同主体、会话、到期、撤回及重放都要验证。回退到 7.85，仅移除显式候选。

## 2026-12-27 受托增量复审

SC-407 的合成反例表明，旧多轮短值逻辑消除全部空白后可将 H UB 误识别为 HUB。冻结目录无法再区分拼接前的输入。批准在 TASK-455 中补充 knowledge/processor/query_process/memory/dialog.py，仅供新服务显式选择严格校验。保留旧调用者行为，按原始连续型号接收短值，控制字符和可变成 ASCII 型号的非 ASCII 字符不得触发承接。仍须完整通过旧多轮与单轮回归。

SC-408 在规划中关闭时可降级返回结果。批准在新服务内登记活动运行，关闭时发出原有取消信号，返回前复核存活状态。调用中的授权撤销要复核运行权限，不得让节点包装掩盖失效。无新增依赖或公共路由改动，仍按原计划回退。
