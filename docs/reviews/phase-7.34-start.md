# Phase 7.34 · 单轮双屏接法的口语提问与条件绑定

[委托](delegation-2026-12-27.md) · [PRD-001](../prd/PRD-001-agentic-rag-product-assistant.md) · [提案](../../openspec/changes/archive/2026-12-27-recognize-spoken-display-questions/proposal.md) · [设计](../../openspec/changes/archive/2026-12-27-recognize-spoken-display-questions/design.md) · [增量](../../openspec/changes/archive/2026-12-27-recognize-spoken-display-questions/specs/spoken-display-questions/spec.md) · [任务](../../openspec/changes/archive/2026-12-27-recognize-spoken-display-questions/tasks.md)

2026-12-27，codex/agentic-rag 5962915 既有工作树，保留原有差异。多轮模拟入口已识别“请问，h1 经 d2 同时接 s5 和 s6，1080p 75 赫兹 能用吗？”，单轮工作台却追问全部条件。逐项只替换单位或结束问法都能复现。不能靠删减未识别的词语进入查询。

ADR-001、ADR-003、ADR-004、ADR-005、ADR-007、ADR-010、ADR-012 已接受。仅对受信单轮目录的双屏整句增加可选的“请问”、中英文逗号、连接词“与”、刷新率“赫兹”和结尾“能用吗”。保留原问供规划，核对设备顺序、角色、模式、四项必要属性和目录许可，条件不足只问缺项，混合及额外要求不进入检索。

按 7.33 单轮候选和合成目录先冻结 12 题。每种模式必须 12/12，错误肯定与工具越界均为零，附加复核浏览器。只接受以上有限同义表达，原固定图、模板、旧多轮宿主、工具、模型、预算、材料与业务 API 保持不变。不扩大目录或授权。失败时撤回两处解析增量，回到原标准问法。

|任务|规格和验证|实现与验证文件|通过条件|
|---|---|---|---|
|TASK-253|SPEC-077 / SC-253 / TEST-253|knowledge/processor/query_process/agent/catalog.py、knowledge/processor/query_process/agent/routing.py、knowledge/test/query/test_display_phrasing.py|合法完整请求进入原 Agent 路径，规范化为原有 p 与 Hz 条件。无布局许可或越界输入只给固定澄清，缺项不猜测，不能用伪造目标替换用户条件。|
|TASK-254|SPEC-077 / SC-254 / TEST-254|knowledge/test/query/test_display_delivery.py、docs/evaluations/phase-7.34-comparison.md、docs/engineering/agent-checks.md|两种模式实测结论、来源、规划与检索调用和对应标准输入一致，拒绝项无工具和规划调用，流式仅核验后发正文。|

TASK-255。按[离线检查](../engineering/agent-checks.md)逐组先观察预期失败，再原样复跑并检查既有回归。独立 SQLite 与观测插件组不得跳过。按同一数据和原有门槛复核，不修改样本、断言或发布开关。

复用一套有界完整匹配，服务端许可与计划约束仍单独核对。保留 SC-210 既定的可疑断词拒绝和 SC-139 属性核对，原问不改写，不改变多轮语法。

逐题观察原输入与同角色标准问法。D1 否定、D2 肯定、D3 缺证、D4 补查、D5 冲突、D2 连接 S5/S6 重规划、缺刷新率、缺分辨率、缺扩展坞、拆分数值、追加 HDR、交换两屏共十二题。

## 启动决定

2026-12-27，Codex 依据本次委托批准上述本机隔离范围。OpenSpec 严格 46/46。只接受所列同义表达，保留原有拒绝条件及预算。先在合成工作台执行两种交付测试和目录规则反例，再实现调整。
