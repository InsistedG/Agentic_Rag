# Phase 7.5 · 双屏咨询中的型号澄清

[本次委托](delegation-2026-12-27.md) · [产品目标](../prd/PRD-001-agentic-rag-product-assistant.md) · [提案](../../openspec/changes/archive/2026-12-27-clarify-pending-docks/proposal.md) · [设计](../../openspec/changes/archive/2026-12-27-clarify-pending-docks/design.md) · [增量](../../openspec/changes/archive/2026-12-27-clarify-pending-docks/specs/pending-dock-confirmation/spec.md) · [任务](../../openspec/changes/archive/2026-12-27-clarify-pending-docks/tasks.md)

2026-12-27，codex/agentic-rag 既有 5962915 工作树差异上单独复核。本机多轮实测和两种 HTTP 模式均可复现，双屏待补后输入“D2？”会清掉主机、两屏及模式，却仍提示只补型号。再发 D2 也无法继续。已确认 D1 后试探更正同样会要求用户自行重述条件。

在隔离多轮页区分待补条件和已确认型号。用户试探单一扩展坞时只澄清，明确答复后重新查证。已确认接法受到质疑时停用该配置并给出可重新提交的完整问法。只允许本机多轮合成宿主显式开启。保留旧 Dialog、User 层和 SC-141 默认失效语义。无新增持久化数据、记忆层、模型请求、客户端消息缓存或接口字段。无需改变页面协议。

依据 ADR-003、ADR-008、ADR-010。由宿主显式传入当前目录可用的扩展坞集合，默认空。仅在 Session 和受控接法下匹配单一型号的问号输入，允许“型号是”“扩展坞是”“更正为”前缀。先核对可重建问题的四个角色和原模式，再走无工具澄清。待补时不写入试探型号，不更新版本、来源或期限。已确认接法仍先失效，再用核对过的条件给出完整问法。禁止在回复前沿用过期或被清空的会话。不同条件、切题、未知型号和角色错位一律沿用旧流程。

|任务|规格及场景|验证|涉及文件|验收条件|
|---|---|---|---|---|
|TASK-129|SPEC-050 / SC-156|TEST-156|processor/query_process/memory/dialog.py、test/query/memory_samples.py、test/query/test_memory_dialog.py|test_pending_dock。仅授权的待补会话保留原条件与原期限，零检索、无引用、不确认型号，明确补充后重新检索，混合或未知输入不继承|
|TASK-130|SPEC-050 / SC-157|TEST-157|processor/query_process/memory/dialog.py、test/query/test_memory_dialog.py|test_setup_dock。撤销旧目标并提供按原模式和待核型号重建的完整问法。不能默认为确认、自动提交或执行过期请求|
|TASK-131|SPEC-050 / SC-158|TEST-158|test/query/memory_preview.py、test/query/decision_samples.py、test/query/test_memory_preview.py|test_preview_dock。仅多轮页面启用，刷新可见原待补目标和版本，过期或变更拦截迟到答案，确认后可检索。核验页面按钮可用性|

TASK-132。覆盖真实路由、两种交付、跨主体、过期和撤回。保持冻结对照，在基础回归和插件组无失败、无跳过后进行页面走查，按审批表和 OpenSpec 核对并归档。

仅显式授权的待补情形适用 SPEC-050，原 SPEC-047 不变。已有设备受到质疑时优先防止误用，模板要求用户主动提交。回退时取消多轮宿主的显式目录注入。模板仅用于合成目录，不能解释为真实产品兼容证明。

## 受托启动

2026-12-27，Codex 依据本次授权通过本地 4 项，开始时任务 0/4，材料 4/4，严格校验 19/19。编号承接 SPEC-049、SC/TEST-155、TASK-128。新增范围另行复核。
