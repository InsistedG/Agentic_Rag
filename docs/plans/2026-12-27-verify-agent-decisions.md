# Phase 4 · 证据闭环、补查与核验后发布 Implementation Plan

> 由 Codex 使用 executing-plans 逐项执行。依据[启动单](../reviews/phase-4-start.md)受托审核。

**目标**　将多商品判断拆成必要事实，只让用户看到可追溯的核验结果或保守说明，并对候选的取证与修正次数设置运行上限。

**架构**　在既有 AgentGraph 与 ToolRun 之上装配可选的闭环。准入后的本地原片按目标、版本、实际可见条件归属。确定性规则只承认明确定义的语句，歧义可交给受限语义模型，异常按未知处理。以完整原句和出处为最小引用单位，程序从已核验的结构化草稿渲染，模型不能增加自由事实。首轮缺口仅补尚缺目标，仍有进展才允许一次增量 DAG。选择这一方式可以单独撤下补查，又不让投机推断提前到达客户端。相比让模型自由检索并拼写答案，受控资料格式较窄，能验证硬约束并量化未知。

**技术栈**　Python 3.12、Pydantic v2、LangGraph、FastAPI、pytest。

---

[提案](../../openspec/changes/verify-agent-decisions/proposal.md) · [设计](../../openspec/changes/verify-agent-decisions/design.md) · [增量规格](../../openspec/changes/verify-agent-decisions/specs/verified-decisions/spec.md) · [任务](../../openspec/changes/verify-agent-decisions/tasks.md)

按[离线检查](../engineering/agent-checks.md)运行。首次出现的文件若不存在则创建，后续只改表内行为。未获提交授权，保留工作树差异。

### TASK-051 冻结对照

`knowledge/evaluation/data/decision_cases.json`、`knowledge/test/query/test_decision_baseline.py`。

1. 写 TEST-086 / SC-086。安排以下条件并记录初始对照。准备双屏互斥、可行、缺项、冲突、补查、故障、问候和单品变体。
2. 运行 `Invoke-AgentCheck knowledge/test/query/test_decision_baseline.py test_decision_baseline`，特征先通过，新行为断言应因缺少所述契约失败。
3. 最小实现和断言以此为准。12 个唯一用例，原影子入口无核验结论，原题及路由集指纹不变。
4. 原命令应退出 0，无跳过。依照实际差异整理，再复跑并记下 RED 与 GREEN 证据。

### TASK-052 原文与适用条件

`knowledge/processor/query_process/agent/grading.py`、`knowledge/test/query/test_grading.py`。

1. 写 TEST-087 / SC-087。安排以下条件并记录初始对照。正反例含相邻型号、错条件、冒名、未选中、错快照、指令文本和多句材料。
2. 运行 `Invoke-AgentCheck knowledge/test/query/test_grading.py test_grade_source`，特征先通过，新行为断言应因缺少所述契约失败。
3. 最小实现和断言以此为准。按命中任务和目标绑定合法来源，保留原文区间及指纹，属性数值和否定词不丢失，未知不等同支持。
4. 原命令应退出 0，无跳过。依照实际差异整理，再复跑并记下 RED 与 GREEN 证据。

### TASK-053 必要条件与冲突

`knowledge/processor/query_process/agent/grading.py`、`knowledge/test/query/test_grading.py`。

1. 写 TEST-088 / SC-088。安排以下条件并记录初始对照。互斥证据缺失、同范围矛盾、其他条件未知、重复命中或全部故障。
2. 运行 `Invoke-AgentCheck knowledge/test/query/test_grading.py test_grade_verdict`，特征先通过，新行为断言应因缺少所述契约失败。
3. 最小实现和断言以此为准。全支持才可行，单项明确反证可否决，冲突未知与服务故障单列，排序不能裁决真伪。
4. 原命令应退出 0，无跳过。依照实际差异整理，再复跑并记下 RED 与 GREEN 证据。

### TASK-054 按需语义评分

`knowledge/processor/query_process/agent/grading.py`、`knowledge/test/query/test_grading.py`。

1. 写 TEST-089 / SC-089。安排以下条件并记录初始对照。格式不确定、无法归属、语义模型错引、超时或与明确原文矛盾。
2. 运行 `Invoke-AgentCheck knowledge/test/query/test_grading.py test_grade_semantic`，特征先通过，新行为断言应因缺少所述契约失败。
3. 最小实现和断言以此为准。只对范围匹配且规则未决的原句询问，核对返回句、主体和条件，拒绝注入和越界，失败保守退出。
4. 原命令应退出 0，无跳过。依照实际差异整理，再复跑并记下 RED 与 GREEN 证据。

### TASK-055 动态预算

`knowledge/processor/query_process/agent/context.py`、`knowledge/processor/query_process/agent/model.py`、`knowledge/test/query/test_agent_context.py`。

1. 写 TEST-090 / SC-090。安排以下条件并记录初始对照。窗口临界、并发预留、异常、超长响应及结构化模型重试。
2. 运行 `Invoke-AgentCheck knowledge/test/query/test_agent_context.py test_context_budget`，特征先通过，新行为断言应因缺少所述契约失败。
3. 最小实现和断言以此为准。按实际消息计数且先预留回复，超限前拒绝，失败不返还，不改变旧模型默认行为。
4. 原命令应退出 0，无跳过。依照实际差异整理，再复跑并记下 RED 与 GREEN 证据。

### TASK-056 可见清单与卸载

`knowledge/processor/query_process/agent/context.py`、`knowledge/test/query/test_agent_context.py`。

1. 写 TEST-091 / SC-091。安排以下条件并记录初始对照。关键否定或冲突原句排最后，长材料超窗、异域读取或过期。
2. 运行 `Invoke-AgentCheck knowledge/test/query/test_agent_context.py test_context_manifest`，特征先通过，新行为断言应因缺少所述契约失败。
3. 最小实现和断言以此为准。保留适用原句不截断，反证优先，清单与实际输入一致，只卸载未取回项不具引用资格，跨域与过期拒绝。
4. 原命令应退出 0，无跳过。依照实际差异整理，再复跑并记下 RED 与 GREEN 证据。

### TASK-057 停止与动作选择

`knowledge/processor/query_process/agent/controller.py`、`knowledge/test/query/test_agent_loop.py`。

1. 写 TEST-092 / SC-092。安排以下条件并记录初始对照。已覆盖、反证、无进展、预算不足或未满足前置。
2. 运行 `Invoke-AgentCheck knowledge/test/query/test_agent_loop.py test_loop_policy`，特征先通过，新行为断言应因缺少所述契约失败。
3. 最小实现和断言以此为准。仅对缺失目标启动未使用渠道，终止理由稳定，禁止重派旧动作及绕过依赖。
4. 原命令应退出 0，无跳过。依照实际差异整理，再复跑并记下 RED 与 GREEN 证据。

### TASK-058 真实定向补查

`knowledge/processor/query_process/agent/graph.py`、`knowledge/processor/query_process/agent/controller.py`、`knowledge/test/query/test_agent_loop.py`、`knowledge/test/query/decision_samples.py`。

1. 写 TEST-093 / SC-093。安排以下条件并记录初始对照。首轮缺口，补查得到决定性原片或重复片。
2. 运行 `Invoke-AgentCheck knowledge/test/query/test_agent_loop.py test_loop_retrieve`，特征先通过，新行为断言应因缺少所述契约失败。
3. 最小实现和断言以此为准。复用同一 ToolRun、全局证据与局部排序。只新增缺失动作，重复不增票，重复片停止。
4. 原命令应退出 0，无跳过。依照实际差异整理，再复跑并记下 RED 与 GREEN 证据。

### TASK-059 增量重规划

`knowledge/processor/query_process/agent/controller.py`、`knowledge/processor/query_process/agent/graph.py`、`knowledge/test/query/test_agent_loop.py`。

1. 写 TEST-094 / SC-094。安排以下条件并记录初始对照。第一轮补查有进展仍有缺口，模型返回环、已覆盖任务、未知工具、超额或合法依赖。
2. 运行 `Invoke-AgentCheck knowledge/test/query/test_agent_loop.py test_loop_replan`，特征先通过，新行为断言应因缺少所述契约失败。
3. 最小实现和断言以此为准。校验整个增量后按依赖执行一次，复用既有结果，全部尝试合计不超上限，取消后无后续派发。
4. 原命令应退出 0，无跳过。依照实际差异整理，再复跑并记下 RED 与 GREEN 证据。

### TASK-060 结构化草稿

`knowledge/processor/query_process/agent/answer.py`、`knowledge/test/query/test_verified_answer.py`。

1. 写 TEST-095 / SC-095。安排以下条件并记录初始对照。草稿引用错型号、漏前提、未入窗、偷换结论、伪造原句或添加替代方案。
2. 运行 `Invoke-AgentCheck knowledge/test/query/test_verified_answer.py test_answer_draft`，特征先通过，新行为断言应因缺少所述契约失败。
3. 最小实现和断言以此为准。校验全部原子陈述与可见 ID，保留明确依据、反证、冲突和未决条件。决定性资料放不下则不发肯定结论。
4. 原命令应退出 0，无跳过。依照实际差异整理，再复跑并记下 RED 与 GREEN 证据。

### TASK-061 修正与复核

`knowledge/processor/query_process/agent/answer.py`、`knowledge/test/query/test_verified_answer.py`。

1. 写 TEST-096 / SC-096。安排以下条件并记录初始对照。语义裁判否决或失败，修正仍非法或出现截断。
2. 运行 `Invoke-AgentCheck knowledge/test/query/test_verified_answer.py test_answer_repair`，特征先通过，新行为断言应因缺少所述契约失败。
3. 最小实现和断言以此为准。至多一次重写，整稿重验，无法验证时只给保守提示，绝不复用未通过草稿。
4. 原命令应退出 0，无跳过。依照实际差异整理，再复跑并记下 RED 与 GREEN 证据。

### TASK-062 候选整合

`knowledge/processor/query_process/agent/service.py`、`knowledge/test/query/test_decision_service.py`、`knowledge/test/query/decision_samples.py`。

1. 写 TEST-097 / SC-097。安排以下条件并记录初始对照。从快速路径、复杂方案、缺项、故障和取消进入闭环。
2. 运行 `Invoke-AgentCheck knowledge/test/query/test_decision_service.py test_decision_service`，特征先通过，新行为断言应因缺少所述契约失败。
3. 最小实现和断言以此为准。真实阶段串联并复查身份，只在通过后交付最终文本，失败无成功写入，暴露安全进度和合格写入资格。
4. 原命令应退出 0，无跳过。依照实际差异整理，再复跑并记下 RED 与 GREEN 证据。

### TASK-063 隔离页面与时序

`knowledge/test/query/decision_preview.py`、`knowledge/test/query/agent_preview.py`、`knowledge/test/query/test_decision_preview.py`、`knowledge/test/query/decision_samples.py`。

1. 写 TEST-098 / SC-098。安排以下条件并记录初始对照。双模式切换、核验卡住、异常后重试与普通应用恢复。
2. 运行 `Invoke-AgentCheck knowledge/test/query/test_decision_preview.py test_decision_preview`，特征先通过，新行为断言应因缺少所述契约失败。
3. 最小实现和断言以此为准。SSE 仅安全进度先行，final 唯一，界面显示结论与可核对来源。原始错误与草稿不可见，不写正式历史。
4. 原命令应退出 0，无跳过。依照实际差异整理，再复跑并记下 RED 与 GREEN 证据。

### TASK-064 冻结配对回放

`knowledge/test/query/test_decision_baseline.py`、`docs/evaluations/phase-4-comparison.md`。

1. 写 TEST-099 / SC-099。安排以下条件并记录初始对照。在同一合成快照比较关闭补查与开启补查。
2. 运行 `Invoke-AgentCheck knowledge/test/query/test_decision_baseline.py test_decision_pairs`，特征先通过，新行为断言应因缺少所述契约失败。
3. 最小实现和断言以此为准。逐题记录判断、调用、引用和耗时，明确增益与额外开销，旧题集和控制条件不变。
4. 原命令应退出 0，无跳过。依照实际差异整理，再复跑并记下 RED 与 GREEN 证据。

### TASK-065 综合验收

运行 `Invoke-AgentCheck`。冻结 12 道本地开发题，原条件影子图无结论，另以关闭补查且保留核验的同一引擎配对。标注动作和支持判定逐题检查。错误肯定、漏掉已知决定性反证、越权执行、不可见引用、失败写成功或未核验正文提前发送均为零。12 题均有记录，至少 1 题因定向补查恢复决定性证据，逐题统计尝试及耗时，不以单次时延外推生产。8 个初始任务、并发 4，最多两轮补查且增量规划至多一次，累计工具尝试至多 12，25 秒共享截止，修正至多一次。上下文默认 16,384 单位，整轮 65,536 单位及 16 次结构化模型上限，离线按 UTF-8 字节保守估算并预留回复和协议开销，真实分词和 SDK 内部用量另验。旧 538 项零回退，验证双模式 HTTP、浏览器、故障后恢复和关闭入口。关闭新增体验进程即可回到上一阶段。可先将补查轮数置零，保留核验和保守出口。核验失败不允许切回直接流式正文。
