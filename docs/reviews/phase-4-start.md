# Phase 4 · 证据闭环、补查与核验后发布 启动单

2026-12-27 · 独立工作树 codex/agentic-rag，基点 5962915 加前序未提交改动。依据[本次委托](delegation-2026-12-27.md)受托代审。

[PRD-001](../prd/PRD-001-agentic-rag-product-assistant.md)，ADR-001、ADR-002、ADR-004、ADR-005、ADR-006、ADR-007、ADR-009、ADR-010、ADR-012 均为已接受原则。

[提案](../../openspec/changes/verify-agent-decisions/proposal.md) · [设计](../../openspec/changes/verify-agent-decisions/design.md) · [增量规格](../../openspec/changes/verify-agent-decisions/specs/verified-decisions/spec.md) · [任务](../../openspec/changes/verify-agent-decisions/tasks.md) · [逐文件计划](../plans/2026-12-27-verify-agent-decisions.md)

## 审批对象 v1.0

在影子路径中，4 份不同来源只能证明发生过检索，不能证明扩展坞能同时输出。原固定路径的增量还可能早于核验到达。将多商品判断拆成必要事实，只让用户看到可追溯的核验结果或保守说明，并对候选的取证与修正次数设置运行上限。

在既有 AgentGraph 与 ToolRun 之上装配可选的闭环。准入后的本地原片按目标、版本、实际可见条件归属。确定性规则只承认明确定义的语句，歧义可交给受限语义模型，异常按未知处理。以完整原句和出处为最小引用单位，程序从已核验的结构化草稿渲染，模型不能增加自由事实。首轮缺口仅补尚缺目标，仍有进展才允许一次增量 DAG。选择这一方式可以单独撤下补查，又不让投机推断提前到达客户端。相比让模型自由检索并拼写答案，受控资料格式较窄，能验证硬约束并量化未知。

默认 query_app、已有 API、正式历史与真实模型均不切换。独立回环页仅使用合成资料及内存。长期记忆、持久恢复、真实质量和费用评测分别留待后续。禁止外发、导入、修改既有题集、发布和提交。

## 顺序、边界及验证

前置为 Phase 3 独立影子图 538 项通过，32 条路径和 25 对回放。67 个知识库改动文件聚合 SHA-256 0866c025bb0de49f82ce7af4b15aae8ce2fa48780ea5562d9f575e9ba17594bd。按表逐项验收。

|任务|规格与场景|验证项|文件，相对 knowledge/，docs/ 从仓库根起|验证条件|
|---|---|---|---|---|
|TASK-051|SPEC-030 / SC-086|TEST-086|evaluation/data/decision_cases.json、test/query/test_decision_baseline.py|test_decision_baseline。12 个唯一用例，原影子入口无核验结论，原题及路由集指纹不变|
|TASK-052|SPEC-030 / SC-087|TEST-087|processor/query_process/agent/grading.py、test/query/test_grading.py|test_grade_source。按命中任务和目标绑定合法来源，保留原文区间及指纹，属性数值和否定词不丢失，未知不等同支持|
|TASK-053|SPEC-030 / SC-088|TEST-088|processor/query_process/agent/grading.py、test/query/test_grading.py|test_grade_verdict。全支持才可行，单项明确反证可否决，冲突未知与服务故障单列，排序不能裁决真伪|
|TASK-054|SPEC-030 / SC-089|TEST-089|processor/query_process/agent/grading.py、test/query/test_grading.py|test_grade_semantic。只对范围匹配且规则未决的原句询问，核对返回句、主体和条件，拒绝注入和越界，失败保守退出|
|TASK-055|SPEC-031 / SC-090|TEST-090|processor/query_process/agent/context.py、processor/query_process/agent/model.py、test/query/test_agent_context.py|test_context_budget。按实际消息计数且先预留回复，超限前拒绝，失败不返还，不改变旧模型默认行为|
|TASK-056|SPEC-031 / SC-091|TEST-091|processor/query_process/agent/context.py、test/query/test_agent_context.py|test_context_manifest。保留适用原句不截断，反证优先，清单与实际输入一致，只卸载未取回项不具引用资格，跨域与过期拒绝|
|TASK-057|SPEC-032 / SC-092|TEST-092|processor/query_process/agent/controller.py、test/query/test_agent_loop.py|test_loop_policy。仅对缺失目标启动未使用渠道，终止理由稳定，禁止重派旧动作及绕过依赖|
|TASK-058|SPEC-032 / SC-093|TEST-093|processor/query_process/agent/graph.py、processor/query_process/agent/controller.py、test/query/test_agent_loop.py、test/query/decision_samples.py|test_loop_retrieve。复用同一 ToolRun、全局证据与局部排序。只新增缺失动作，重复不增票，重复片停止|
|TASK-059|SPEC-032 / SC-094|TEST-094|processor/query_process/agent/controller.py、processor/query_process/agent/graph.py、test/query/test_agent_loop.py|test_loop_replan。校验整个增量后按依赖执行一次，复用既有结果，全部尝试合计不超上限，取消后无后续派发|
|TASK-060|SPEC-033 / SC-095|TEST-095|processor/query_process/agent/answer.py、test/query/test_verified_answer.py|test_answer_draft。校验全部原子陈述与可见 ID，保留明确依据、反证、冲突和未决条件。决定性资料放不下则不发肯定结论|
|TASK-061|SPEC-033 / SC-096|TEST-096|processor/query_process/agent/answer.py、test/query/test_verified_answer.py|test_answer_repair。至多一次重写，整稿重验，无法验证时只给保守提示，绝不复用未通过草稿|
|TASK-062|SPEC-033 / SC-097|TEST-097|processor/query_process/agent/service.py、test/query/test_decision_service.py、test/query/decision_samples.py|test_decision_service。真实阶段串联并复查身份，只在通过后交付最终文本，失败无成功写入，暴露安全进度和合格写入资格|
|TASK-063|SPEC-033 / SC-098|TEST-098|test/query/decision_preview.py、test/query/agent_preview.py、test/query/test_decision_preview.py、test/query/decision_samples.py|test_decision_preview。SSE 仅安全进度先行，final 唯一，界面显示结论与可核对来源。原始错误与草稿不可见，不写正式历史|
|TASK-064|SPEC-033 / SC-099|TEST-099|test/query/test_decision_baseline.py、docs/evaluations/phase-4-comparison.md|test_decision_pairs。逐题记录判断、调用、引用和耗时，明确增益与额外开销，旧题集和控制条件不变|

TASK-065 复核以上任务，更新 tasks.md、docs/reviews/phase-4-end.md、docs/STATUS.md、相关导航与架构记录，受托验收后比对归档规格。

## 通过与回退

冻结 12 道本地开发题，原条件影子图无结论，另以关闭补查且保留核验的同一引擎配对。标注动作和支持判定逐题检查。错误肯定、漏掉已知决定性反证、越权执行、不可见引用、失败写成功或未核验正文提前发送均为零。12 题均有记录，至少 1 题因定向补查恢复决定性证据，逐题统计尝试及耗时，不以单次时延外推生产。8 个初始任务、并发 4，最多两轮补查且增量规划至多一次，累计工具尝试至多 12，25 秒共享截止，修正至多一次。上下文默认 16,384 单位，整轮 65,536 单位及 16 次结构化模型上限，离线按 UTF-8 字节保守估算并预留回复和协议开销，真实分词和 SDK 内部用量另验。旧 538 项零回退，验证双模式 HTTP、浏览器、故障后恢复和关闭入口。

关闭新增体验进程即可回到上一阶段。可先将补查轮数置零，保留核验和保守出口。核验失败不允许切回直接流式正文。

## 第一次审批

2026-12-27，Codex 按用户本次委托代审，批准本地 v1.0。OpenSpec 严格校验 11/11，规划 4/4，启动前 0/15，编号连续且无重复。仅限本表实现与隔离验证。未授权外发、真实写入、提交或修改默认服务。

## TASK-063 页面文件复审
2026-12-27，Codex 受托批准将页面模板拆为 knowledge/test/query/agent_lab.html，避免多层替换旧聊天模板。仅由 decision_preview.py 提供，不挂入正式 front。用户可直接点击对照场景，实时查看检查进度与原片 ID。保留只读、同源、模拟、失败重试和不写默认历史的原条件。


## TASK-065 补充复审

2026-12-27，Codex 依据本次委托复核 SC-060、087、088、092、095、097 的组合。保持现有硬条件，增加以下失败探针和修复路径。

- 同一标识、同一正文却归属不同型号的来源不得继承第一条命中。本次将 retrieval/evidence.py、test/query/test_evidence_pool.py 纳入修复，沿用 SPEC-020 的冲突隔离和现有数据结构。未标注型号不与明确的另一型号发生冲突。
- 在 grading.py、controller.py、answer.py、service.py 和相应原测试中按目标区分技术不可用、正常缺口及独立反证，局部故障不冒充业务缺项。原片上下文不完整和含例外条件不得抽出正句。已发现的冲突不得因截断而变成肯定。
- 增量派发不能复用原 DAG 中受阻动作，复验已有反例与旧路由。无默认图切换、存储、接口或依赖变更。Browser Use 保存权限拒绝原预览，不通过其他途径绕过，真实浏览器验收仍待验证。独立后续工作仅使用已技术复核的内部接口。

### 第二次补充复审

Codex 按委托批准修复独立复核发现的 SC-087、089、091、095、097 问题。仅在 grading.py、context.py、answer.py、service.py 及对应既有测试内处理未决反向改写的否决保护、确定性渲染的模型预算隔离、有限窗口下保留独立反证并明示其他项省略。仅在 decision_samples.py 与 test_decision_service.py 修复隔离目录的追问，保留已给型号、列出歧义候选。原审批阈值、冻结题集和默认入口不变。

2026-12-27，补充受托批准 SC-089、093。只在 agent/controller.py、grading.py 及 test_agent_loop.py、test_grading.py 或 test_decision_service.py 内按本次运行、事实和原句定位复用语义判定，包括未决与失败。不得重复调用同片来制造进展，也不能跨运行、不同原片复用。

### 页面复验前补充复审

2026-12-27，Codex 依据本次委托批准在 TASK-063 / SC-098 / TEST-098 的原范围内复核独立页异常响应。只涉及 knowledge/test/query/agent_lab.html 与 test_decision_preview.py 或独立的 test_decision_page.py。新增 Node 脚本模拟同步、流式的非受控进度、草稿、矛盾终态、迟到回调和失败后再试，先观察失败，再按 DecisionService 实际响应约束呈现。保持原有渲染、合成场景、接口与旧测试，回退只撤下本次页面增量。用当前工作树在 18764 验收，旧进程不作证据。
