# Phase 7.22 · 主聊天页的历史、清空和终态

[委托](delegation-2026-12-27.md) · [PRD-001](../prd/PRD-001-agentic-rag-product-assistant.md) · [提案](../../openspec/changes/archive/2026-12-27-stabilize-chat-delivery/proposal.md) · [设计](../../openspec/changes/archive/2026-12-27-stabilize-chat-delivery/design.md) · [增量](../../openspec/changes/archive/2026-12-27-stabilize-chat-delivery/specs/chat-delivery/spec.md) · [任务](../../openspec/changes/archive/2026-12-27-stabilize-chat-delivery/tasks.md)

2026-12-27，codex/agentic-rag 5962915 既有工作树，保留原有差异。主站首次读取历史时可以并发发送，响应迟到会擦掉新消息。读取失败后点击清空可能在确认后改用未显示的新代次。进度事件可提前解锁，错误响应会显示内部错误码。

ADR-008、ADR-010、ADR-011 已接受。在主聊天页将清空确认绑定已展示的会话代次，保护在途请求与唯一终态，并按原记录时间展示历史消息。

仅修改原聊天页和离线检查，保留客户端与 HTTP 成功契约、默认图和独立多轮及恢复页。上一轮基础 4208、插件 426。用 Node 执行实际脚本和合成响应，隔离预览回归，浏览器只操作本机模拟页。不得读取或清空真实历史。异常则回退本页与预览模板差异，保留服务端保护。

|任务|规格和验证|实现与验证文件|通过条件|
|---|---|---|---|
|TASK-210|SPEC-067 / SC-220 / TEST-220|knowledge/front/chat.html 的历史加载、清理与控件，knowledge/test/query/test_chat_history.py|首次加载期间不提交，草稿保留。失败有明确的重试入口，不自动提交删除。清空前必须显示对应历史，确认后不能改用另一代。待重试只用原键、原代次。|
|TASK-211|SPEC-067 / SC-221 / TEST-221|knowledge/front/chat.html 的发送与终态、knowledge/test/query/phase2_preview.py 的重复替换、knowledge/test/query/test_chat_terminal.py|进度不解锁。仅一次合法终态可显示成功，失败清除残稿并用中文提示，释放本轮控件，过期事件不能再改页面。保留旧图 delta。|
|TASK-212|SPEC-067 / SC-222 / TEST-222|knowledge/front/chat.html 的 formatTime、knowledge/test/query/test_chat_time.py|带时区与不带时区的 UTC 时间和秒值按本地时区展示，不将未知历史时间冒充当前时刻。|

TASK-213。按[离线检查](../engineering/agent-checks.md)逐组先观察预期失败，再原样复跑并检查既有回归。独立 SQLite 与观测插件组不得跳过。按同一数据和原有门槛复核，不修改样本、断言或发布开关。

限制历史加载等待，失败后仅主动重读。服务端仍按当前代次拒绝过时请求，代次不是同一代次内的消息条数。

不自动重发查询。断线或超时只标记本页未确认，后台任务仍受原排他规则约束。

只调整显示。无偏移时间只接受服务端约定的 UTC ISO 格式，不推断任意日期格式。

## 受托启动

2026-12-27，Codex 依据本次用户委托批准上述本地范围。材料 4/4，任务 0/4，OpenSpec 严格检查 36/36。沿用现有架构与发布限制，其他阶段独立审查。
