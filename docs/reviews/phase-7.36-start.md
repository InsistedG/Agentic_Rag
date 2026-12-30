# Phase 7.36 · 多轮咨询对齐单轮目录与设备条件

[委托](delegation-2026-12-27.md) · [PRD-001](../prd/PRD-001-agentic-rag-product-assistant.md) · [提案](../../openspec/changes/archive/2026-12-27-align-session-question-parsing/proposal.md) · [设计](../../openspec/changes/archive/2026-12-27-align-session-question-parsing/design.md) · [增量](../../openspec/changes/archive/2026-12-27-align-session-question-parsing/specs/session-question-parsing/spec.md) · [任务](../../openspec/changes/archive/2026-12-27-align-session-question-parsing/tasks.md)

2026-12-27，codex/agentic-rag 5962915 既有工作树，保留原有差异。实测多轮合成应用在同步与 SSE 都把 S21080p、形似 S 的 ſ、拆开的“同 时”拼成合法问句并给出肯定结论，写入后再查仍然肯定。错位输入也可先挂起再补齐。正常“与”被拒绝，“对比 A1 接口”只返回失败和空答案。

ADR-001、ADR-003、ADR-008、ADR-009、ADR-010、ADR-012 已接受。只在启用多轮补充的本地会话目录按原句完整匹配机型、角色和参数，复用单轮双屏和接口语法。双屏解析拒绝后不得通过旧解析重新取证、挂起或继承。完整且可信的短问法可按原有模式计入会话。单品比较须追问另一款，不能带着无效目标进入核验。

仅改合成多轮目录与测试，不更改默认图、无记忆模式、用户层、模型、检索或模板。以 7.35 后的同批合成材料为对照，要求两种模式各 12/12，错误肯定及错误目标均为零，再以浏览器复核。失败保留反例，撤回多轮解析增量并暂停有歧义的候选接法。

|任务|规格和验证|实现与验证文件|通过条件|
|---|---|---|---|
|TASK-259|SPEC-079 / SC-257 / TEST-257|knowledge/test/query/memory_samples.py、knowledge/test/query/test_session_display_parse.py|完整句才可规范化，只认 H1、D1 至 D5 和 S1/S2 或 S5/S6。允许“与”及有效空格。坏输入只能澄清，不得取证或留下目标，补充和再查不能恢复旧结论。|
|TASK-260|SPEC-079 / SC-258 / TEST-258|knowledge/test/query/memory_samples.py、knowledge/test/query/test_session_interface_parse.py|仅允许 A1、B1、B2、C1、T1，按原有取证与快慢路径处理。缺另一款时明确澄清并拒绝猜测，重复和越界不执行。保留 B 系列有效选择。|
|TASK-261|SPEC-079 / SC-259 / TEST-259|knowledge/test/query/test_session_question_delivery.py、docs/evaluations/phase-7.36-comparison.md|核对每一轮的结果、引用、工具与会话目标，拒绝项不能取证，合法补充后必须重新核验，原有重规划仍由真实渠道触发。|

TASK-262。按[离线检查](../engineering/agent-checks.md)逐组先观察预期失败，再原样复跑并检查既有回归。独立 SQLite 与观测插件组不得跳过。按同一数据和原有门槛复核，不修改样本、断言或发布开关。

规范化只在全句核对后进行，避免拒绝后又由旧的无空白匹配恢复误答。保持已有的缺多项、否决与重新取证规则。

不扩展事实目录，不能因提问出现“对比”而臆测第二款。已有试探或补充不改变作用域。

各组为粘连整句、混淆字符待补、拆词、粘连缺刷新率、S5/S6 粘连、正常“与”、S5/S6 缺扩展坞、缺分辨率、单品接口、两款区别、比较缺另一款、B 系列选择。

## 启动决定

2026-12-27，Codex 依据本次委托批准上述本机隔离范围。已核对单轮整句解析、多轮目录、历史解析与会话写入顺序，复查双屏错误肯定和单品比较空答。OpenSpec 严格 48/48，新增 SC-257 至 SC-259。按固定的十二条会话先做失败对照，再独立回归。
