# Phase 7.2 · 双屏条件与记忆确认

[本次委托](delegation-2026-12-27.md) · [产品目标](../prd/PRD-001-agentic-rag-product-assistant.md) · [提案](../../openspec/changes/archive/2026-12-27-protect-b1-decisions/proposal.md) · [设计](../../openspec/changes/archive/2026-12-27-protect-b1-decisions/design.md) · [增量](../../openspec/changes/archive/2026-12-27-protect-b1-decisions/specs/b1-decision-integrity/spec.md) · [任务](../../openspec/changes/archive/2026-12-27-protect-b1-decisions/tasks.md)

2026-12-27，codex/agentic-rag 既有 5962915 工作树差异上单独复核。已在合成目录复现同范围反证因逗号丢失、单口目标替代同时输出、同号异文被第三片掩盖、带问号的型号触发确认及“不要忘记设备”实际撤回。上述问题均可能误导后续咨询。

在进入判定前绑定设备、角色与必要能力，保留可疑反向信号，限制冲突来源的使用，并区分型号试探、明确确认和撤回。限本机合成 B1 目录，保留默认图、正式接口、旧题与存储层，不变更对外权限、评分模型或真实数据。

依据 ADR-003、ADR-006、ADR-007、ADR-008、ADR-010、ADR-012。在 DecisionService 入口按当前受控问法核对结构。宽松排版仅作异议保护，严格引用仍用原文。沿用 SPEC-020 中对污染键的隔离和其他独立片的保留，仅在下游判定时将命中污染键的目标单独标为不可用。其他目标有明确反证时仍可否决，禁止写入。多轮只保护可枚举的纯遗忘问句和否定，歧义更正继续停用旧目标。不通过放宽实体或压缩数字解决自然语言泛化。

|任务|规格及场景|验证|涉及文件|验收条件|
|---|---|---|---|---|
|TASK-108|SPEC-047 / SC-138|TEST-138|processor/query_process/agent/grading.py、test/query/test_grading.py|test_b1_dissent。双向保护已选与漏选异议，不能据变体单独定论、引用、送裁判或写入。异型号、异条件、示例、问句、撤回和单口条件不干扰|
|TASK-109|SPEC-047 / SC-139|TEST-139|processor/query_process/agent/routing.py、test/query/test_decision_service.py|test_b1_binding。受控服务拒绝错位任务，规划、检索和写入均为零。换序的等价目标、单品和双品对照仍可用|
|TASK-110|SPEC-047 / SC-140|TEST-140|processor/query_process/agent/grading.py、test/query/test_decision_service.py|test_b1_collision。完整保留证据池，仅受影响目标停用且不向裁判提交，严禁成功写入。其他独立反证可正常报告并标出故障|
|TASK-111|SPEC-047 / SC-141|TEST-141|processor/query_process/memory/dialog.py、test/query/test_memory_dialog.py|test_b1_confirmation。纯询问或明确不要忘记时只澄清，既有配置和版本保持。疑问型号不发布、不写成确认，沿用歧义更正的失效策略。真实遗忘、重放、切题与显式确认保留原约束|
|TASK-112|SPEC-047 / SC-142|TEST-142|test/query/decision_samples.py、processor/query_process/memory/dialog.py、processor/query_process/agent/routing.py、test/query/test_memory_dialog.py|test_b1_tokens。拆分数字和型号不得拼成已知配置，零取证、零确认，合法的 1080p 75 Hz 与 120 Hz 正常。待补型号和完整查询使用相同边界|

TASK-113。分项先失败再最小实现。冻结 12 题三档动作、工具与引用不得变化，45 轮五组记忆保留基线，全量离线和独立插件套件无失败或跳过。复核浏览器多轮与恢复、编号、链接、Git 与正式规格。

只在新代码通过离线验证后更新已证实归属且无用户数据的两个合成宿主，使用原地址复验。会话重启后失效。独立端口 18764 保留待验，禁止借此改址。回退使用前次受控版本，关闭受影响候选的使用，不向默认图扩散。测试报告、启动及验收、交接和导航同步更新。

## 启动复核

SC-141 兼顾待补状态的 Hi、Hello，保持直接问候。SC-142 还需避免将角色不符的设备持久化为待补配置。分词规则由 routing.py 提供，复用现有识别入口。另有同代次标签页、核验结果到记忆层的角色绑定、执行中取消和工具内模型预算问题，单独复审，不借此扩张本单。

2026-12-27，Codex 依本次授权通过上述 6 项，实施前 0/6。校验 16/16，材料 4/4，前序 SPEC-046、SC/TEST-137、TASK-107。受托验收须逐项核实结果。

## 补审

第二次独立复核发现同代次标签页仍可覆盖新设备、同一设备集合交换角色或反转结论后仍具资格、D5 的正确冲突草稿按可见顺序引用却被丢弃，以及接口数量按原文比较导致误判。追加四项，沿用 ADR-006、008、009、010、011，限定已有本机字段与受控语法，不切换默认入口或更改持久化格式。仅多轮预览提供可选设备版本头，新页面须携带。拒绝失效请求，不将旧客户端的兼容路径称为强制并发控制。

|任务|规格及场景|验证|涉及文件|验收条件|
|---|---|---|---|---|
|TASK-114|SPEC-047 / SC-143|TEST-143|knowledge/api/query_router.py、test/query/memory_preview.py、test/query/memory_lab.html、test/query/test_memory_preview.py|test_focus_revision。新页面获取当前版本并用于查询与清空，错误版本返回 409，禁止派发和清空。原键重试仍可确认，老客户端及默认入口保持兼容|
|TASK-115|SPEC-047 / SC-144|TEST-144|processor/query_process/memory/contracts.py、processor/query_process/agent/grading.py、test/query/test_recovery_manager.py、test/query/test_memory_scope.py|test_b1_eligibility。记忆资格拒绝错位或不完整回执，独立交付管理器也拒绝，保持原有正确回放。复用现有字段，不添加持久化状态|
|TASK-116|SPEC-047 / SC-145|TEST-145|processor/query_process/agent/answer.py、test/query/test_verified_answer.py|test_b1_writer。同一目标的引用排列不改变完整性，规范化后按原顺序渲染。重复、遗漏、错配继续拒绝，独立否决后不重试|
|TASK-117|SPEC-047 / SC-146|TEST-146|processor/query_process/agent/grading.py、test/query/test_grading.py|test_b1_ports。同义清单不冲突，数量冲突不能单侧发布，非规范变体仅阻断，错误计数不成为确认事实，原文和坐标保持|

补审由 Codex 依据同次委托独立通过，先复验上述场景再做最终全套验收。回退可按文件停用补充能力，保留原入口和已有保护。
