# Phase 7.9 · 双品对照与双屏参数的多轮补充

[本次委托](delegation-2026-12-27.md) · [产品目标](../prd/PRD-001-agentic-rag-product-assistant.md) · [提案](../../openspec/changes/archive/2026-12-27-continue-b1-questions/proposal.md) · [设计](../../openspec/changes/archive/2026-12-27-continue-b1-questions/design.md) · [增量](../../openspec/changes/archive/2026-12-27-continue-b1-questions/specs/b1-followup/spec.md) · [任务](../../openspec/changes/archive/2026-12-27-continue-b1-questions/tasks.md)

2026-12-27，codex/agentic-rag 既有 5962915 工作树差异上单独复核。在多轮页实测 A1 和 B 系列有哪些接口，系统询问 B1 或 B2，回复 B2 却要求重新输入查询目标。仅缺刷新率时，补 75 Hz 也不能承接。两次重复同型号对比会失败。页面将合法的负原片编号误报为无引用。

让本机多轮页在同一会话补齐双品对照型号或双屏配置中唯一缺失的参数，确认后按完整条件重新取证，准确展示来源。不变更正式入口和长期记忆，不提供任意自然语言解析，不对未知型号、冲突接法或缺少两项以上的配置做默认补全，不改变对照数据、权限或原图选择。

依据 ADR-003、ADR-008、ADR-009、ADR-010。仅明确启用的演示目录可使用新承接。在现有版本化 Target 上增加 pending_compare（item 为确认商品，options 为两个候选）及 pending_mode（四件设备与已知的分辨率或刷新率）；不存旧问答。沿用会话权限、待补短期限、显式遗忘和版本检查。问号试探不确认不续期。确认后消费待补，重新解析、验证、检索，双品完成后不设单品指代。仅配置完整且结果合格才可保留双屏配置。候选页原片遵循有符号 INT64 规范字符串。

|任务|规格及场景|验证|涉及文件|验收条件|
|---|---|---|---|---|
|TASK-144|SPEC-054 / SC-167|TEST-167|processor/query_process/memory/contracts.py、processor/query_process/memory/manager.py、test/query/test_pending_target.py|test_pending_target。新增类型只允许显式会话澄清、无取证无引用，短期限和原有过期规则有效，旧形状保持|
|TASK-145|SPEC-054 / SC-168|TEST-168|processor/query_process/memory/dialog.py、test/query/decision_samples.py、test/query/memory_samples.py、test/query/test_compare_followup.py|test_compare_followup。只补 B1 或 B2，确认后分别查两款并展示来源，不能借单品旧指代。重复型号澄清，不得失败或当单品|
|TASK-146|SPEC-054 / SC-169|TEST-169|processor/query_process/memory/dialog.py、test/query/memory_samples.py、test/query/test_mode_followup.py|test_mode_followup。明确补充后按原接法重新检索，不支持的 120Hz 不得沿用 75Hz，缺两项、问号、额外条件不推断|
|TASK-147|SPEC-054 / SC-170|TEST-170|processor/query_process/memory/dialog.py、test/query/memory_preview.py、test/query/test_pending_delivery.py|test_pending_delivery。新待补仅预览启用。同步和 SSE 均受版本、期限和身份限制，迟到不交付，试探不续期，旧失效目标不能复活|
|TASK-148|SPEC-054 / SC-171|TEST-171|test/query/memory_lab.html、test/query/test_followup_page.py|test_followup_page。用户可发现两个新问法，试填不提交不覆盖，当前设备准确标出已知与待补，收起无关动作，旧入口兼容|
|TASK-149|SPEC-054 / SC-172|TEST-172|test/query/memory_lab.html、test/query/agent_lab.html、test/query/decision_samples.py、test/query/test_signed_receipt.py|test_signed_receipt。多轮页及已有决策模板按规范字符串完整展示、统计原片，不丢负号或经浮点转换，替身按原编号回填|

TASK-150。各项先见有效失败后复验。完整基础回归、插件回归、冻结业务与记忆配对保持，冷启动并在浏览器走查合成多轮和恢复。复核编号与归档。

仅 18765 的本机 /focus 扩充新设备状态，旧字段按原契约输出。18764 的独立页面审批限制保留，仅做脚本隔离校验。扩展方只读本机合成目录。回退时关闭新增承接并重启内存预览，恢复历史模板和测试适配，不迁移。

## 受托启动

2026-12-27，Codex 依据本次授权通过本地 7 项，开始时任务 0/7，材料 4/4，严格校验 23/23。编号承接 SPEC-053、SC/TEST-166、TASK-143。新增范围另行复核。
