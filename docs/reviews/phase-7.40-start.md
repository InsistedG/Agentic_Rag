# Phase 7.40 · 识别手册反证中的同义刷新率单位

[委托](delegation-2026-12-27.md) · [PRD-001](../prd/PRD-001-agentic-rag-product-assistant.md) · [提案](../../openspec/changes/archive/2026-12-27-recognize-hertz-in-manual-dissent/proposal.md) · [设计](../../openspec/changes/archive/2026-12-27-recognize-hertz-in-manual-dissent/design.md) · [增量](../../openspec/changes/archive/2026-12-27-recognize-hertz-in-manual-dissent/specs/manual-hertz-dissent/spec.md) · [任务](../../openspec/changes/archive/2026-12-27-recognize-hertz-in-manual-dissent/tasks.md)

2026-12-27，codex/agentic-rag 5962915 既有工作树，保留原有差异。在本地合成手册补入同型号同模式的相反陈述。75Hz 得到冲突，75HZ 保守退出，75 赫兹却被忽略。D2 给出肯定，D1 给出否定，两者仍被判可写入。改变该单位不应使反向说明失效。

ADR-006、ADR-007、ADR-008、ADR-009、ADR-010、ADR-012 已接受。只在同条件异议预检中识别既有双屏模式末尾的 Hz 与赫兹。相反陈述必须阻断单侧肯定或否定，不能凭同义单位新增引用、改变原片坐标或放宽直接作证。不同刷新率、错误设备、提问、示例与撤回文本沿用原有隔离。

只改变同条件异议判据。冻结既有直接匹配、语义确认、目标生成、记忆、重排和默认图，合成应用每种交付必须 8/8，错误会话为零。只在本机测试替身，不改真实资料、模型、价格或生产准入。回退仅撤回本次单位分支，保持有争议的手册停用。

|任务|规格和验证|实现与验证文件|通过条件|
|---|---|---|---|
|TASK-272|SPEC-083 / SC-266 / TEST-266|knowledge/processor/query_process/agent/grading.py、knowledge/test/query/test_hertz_dissent.py|对同条件的反向信号维持保守退出，保留可独立核对的其他证据。只存在同义改写时不能单独作证。不同型号、模式及限定仍按原有规则。|
|TASK-273|SPEC-083 / SC-267 / TEST-267|knowledge/test/query/test_hertz_delivery.py、docs/evaluations/phase-7.40-comparison.md|同条件异议不写会话、不发错误结论，另外三组保持原有结论。相关引用与重新查询时的设备目标一致。|

TASK-274。按[离线检查](../engineering/agent-checks.md)逐组先观察预期失败，再原样复跑并检查既有回归。独立 SQLite 与观测插件组不得跳过。按同一数据和原有门槛复核，不修改样本、断言或发布开关。

只匹配双屏数值加 p 和 Hz 的标准目标，禁止任意替换单位、模糊数值和跨范围借用。

控制组只调整相反说明的模式、疑问语气或撤回标志。保留完整原片与其他三条可确认的引用。

## 启动决定

2026-12-27，Codex 依据本次委托批准上述本机隔离范围。OpenSpec 严格 52/52。启动前实测 D1 与 D2 同模式异议被遗漏。仅调整异议判定，不将同义改写提升为可独立发布的引文。
