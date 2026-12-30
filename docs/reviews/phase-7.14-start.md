# Phase 7.14 · 多轮设备到期与冲突草稿保护

[本次委托](delegation-2026-12-27.md) · [产品目标](../prd/PRD-001-agentic-rag-product-assistant.md) · [提案](../../openspec/changes/archive/2026-12-27-refresh-expired-device-focus/proposal.md) · [设计](../../openspec/changes/archive/2026-12-27-refresh-expired-device-focus/design.md) · [增量](../../openspec/changes/archive/2026-12-27-refresh-expired-device-focus/specs/device-focus-expiry/spec.md) · [任务](../../openspec/changes/archive/2026-12-27-refresh-expired-device-focus/tasks.md)

2026-12-27，codex/agentic-rag 既有 5962915 工作树差异上单独复核。切出页面超过五分钟，服务端会拒绝已到期的待补条件，但旧按钮仍能点。此时提交手写回答会碰到 409，输入框先被清空，用户只能重新输入。

让本地多轮页在设备条件到期后停止使用旧选项并重新读取当前状态。对提交前的版本冲突，在同一会话同一代次确认成功后保留手工草稿供用户核对。不更改公共接口、存储期限、授权、模型、默认图和恢复页。不自动重投、不持久化输入框、不因客户端计时延长服务端有效期。

依据 ADR-002、ADR-008、ADR-010、ADR-011。本机 focus 只在目标有效时附相对剩余毫秒，版本仍来自存储。浏览器从读取发起时算起，核对单调时间和墙钟，计时到点、页面恢复可见或交互时阻止已过期的操作并刷新。保留手填内容，清除依赖旧设备的临时值。手写表单仅在 POST 明确 409 且同一会话和代次刷新成功后恢复原文，设备变化时提示重新核对。身份失效、代次更换、试填未编辑、刷新失败或接单状态不确定时不恢复。

|任务|规格及场景|验证|涉及文件|验收条件|
|---|---|---|---|---|
|TASK-173|SPEC-059 / SC-191|TEST-191|test/query/memory_preview.py、test/query/test_focus_lifetime.py|test_focus_lifetime。X-Device-TTL-Ms 以服务端实际剩余毫秒向下取整并设上限，空目标不带头。版本和正文保持原约定，旧版提交仍由服务端拦截|
|TASK-174|SPEC-059 / SC-192|TEST-192|test/query/memory_lab.html、test/query/test_focus_expiry_page.py|test_focus_expiry_page。过期不提交，移除旧试填并串行刷新，保留手写草稿。无头兼容，坏值和已耗尽的期限安全停用，无回调风暴、跨代更新或自动续问|
|TASK-175|SPEC-059 / SC-193|TEST-193|test/query/memory_lab.html、test/query/test_focus_draft.py|test_focus_draft。仅 POST 409 且同会话同代次刷新成功才能恢复未被覆盖的手写原文并提示核对。未编辑试填、失效、清理、换代或接单不明不恢复，始终禁止自动重发和草稿入库|
|TASK-176|SPEC-059 / SC-194|TEST-194|test/query/memory_lab.html、test/query/memory_preview.py、test/query/test_focus_roundtrip.py|test_focus_roundtrip。仅用合成数据，核对请求次数、旧目标失效、手动再次确认、版本与代次。首问及已有样例照常工作|

TASK-177。逐项观察失败后原样复验。使用可控时钟核查到期竞争，回放基础组、插件组、冻结业务和记忆题，冷启动两页做浏览器验证。

过期后须重新确认设备。客户端时钟可能早于真实到期，重新读取仍须听从服务端。可连同本机响应头、页面计时与冲突反馈一起回退，无数据迁移。

## 受托启动

2026-12-27，Codex 依据本次授权通过本地 5 项，开始时任务 0/5，材料 4/4，严格校验 28/28。编号承接 SPEC-058、SC/TEST-190、TASK-172。新增范围另行复核。
