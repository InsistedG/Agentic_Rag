# Phase 7.18 · 保护设备记忆与试探性补充

[本次委托](delegation-2026-12-27.md) · [产品目标](../prd/PRD-001-agentic-rag-product-assistant.md) · [提案](../../openspec/changes/archive/2026-12-27-protect-spoken-memory-intent/proposal.md) · [设计](../../openspec/changes/archive/2026-12-27-protect-spoken-memory-intent/design.md) · [增量](../../openspec/changes/archive/2026-12-27-protect-spoken-memory-intent/specs/spoken-memory-intent/spec.md) · [任务](../../openspec/changes/archive/2026-12-27-protect-spoken-memory-intent/tasks.md)

2026-12-27，codex/agentic-rag 既有 5962915 工作树差异上单独复核。独立复现表明，用户说“别忘了这套设备”或询问“你还记得这套设备吗”时会撤回配置。待补时回复“是 B2 吗？”或“75 赫兹吗？”也会意外清空未决条件。

在会话内区分独立的保留意愿、记忆问句、型号试探和明确的同角色纠错。试探不发起检索，不续期，不将记忆当证据。更正后须从新问题重新取证。不新增记忆字段、授权、删除命令或客户端参数，不拓宽用户层跨会话语法，不改旧图、模型、手册或冻结样本。

依据 ADR-003、ADR-008、ADR-010。仅在受信目录启用的多轮会话处理新增口语。否定及记忆问句必须整句匹配，不暗示有无设备。疑问助词仅限单值，复用原问号和交付时限检查。同一扩展坞明确改口仅限已确认接法和受信目录，提到旧值必须与原值匹配，先撤旧后复核。含未识别条件的句子不能从中抽取单个设备进行继承。

|任务|规格及场景|验证|涉及文件|验收条件|
|---|---|---|---|---|
|TASK-191|SPEC-063 / SC-205|TEST-205|processor/query_process/memory/dialog.py、test/query/test_spoken_keep.py|test_spoken_keep。纯否定和询问澄清，不回显配置、不改版本与期限。真撤回仍然清空，混有新条件不得保持旧配置|
|TASK-192|SPEC-063 / SC-206|TEST-206|processor/query_process/memory/dialog.py、test/query/test_spoken_probe.py|test_spoken_probe。合法单值沿用问号规则和期限，明确补充后重新核验。已确认接法被质疑即停用，错位与混杂答复不得复用旧条件|
|TASK-193|SPEC-063 / SC-207|TEST-207|processor/query_process/memory/dialog.py、test/query/test_spoken_correction.py|test_spoken_correction。更正绑定同一角色，重新核验所有目标后按原条件决定可否保存。错误旧值、额外条件、未知型号和疑问不得执行更正|
|TASK-194|SPEC-063 / SC-208|TEST-208|test/query/memory_preview.py、test/query/test_spoken_intent_delivery.py|test_spoken_intent_delivery。同步和 SSE 均只交付已核验终态，保护已有来源和设备期限，旧版本不能执行更正|

TASK-195。逐项测试，运行干净环境基础和插件回归、冻结配对、浏览器走查和状态复位。

这是受限语法，无法覆盖开放域表达。回退时撤下多轮会话新增的三个识别分支，保留原来的确认与遗忘规则。

## 受托启动

2026-12-27，Codex 依据本次授权通过本地 5 项，开始时任务 0/5，材料 4/4，严格校验 32/32。编号承接 SPEC-062、SC/TEST-204、TASK-190。新增范围另行复核。
