# Tasks

见[启动单](../../../docs/reviews/phase-4-start.md)。每项依赖前序行为验证，失败先修正再推进。

## 1. 事实归属与判定

- [x] 1.1 TASK-051 [SC-086 / TEST-086] 冻结对照。Invoke-AgentCheck knowledge/test/query/test_decision_baseline.py test_decision_baseline。12 个唯一用例，原影子入口无核验结论，原题及路由集指纹不变。

- [x] 1.2 TASK-052 [SC-087 / TEST-087] 原文与适用条件。Invoke-AgentCheck knowledge/test/query/test_grading.py test_grade_source。按命中任务和目标绑定合法来源，保留原文区间及指纹，属性数值和否定词不丢失，未知不等同支持。

- [x] 1.3 TASK-053 [SC-088 / TEST-088] 必要条件与冲突。Invoke-AgentCheck knowledge/test/query/test_grading.py test_grade_verdict。全支持才可行，单项明确反证可否决，冲突未知与服务故障单列，排序不能裁决真伪。

- [x] 1.4 TASK-054 [SC-089 / TEST-089] 按需语义评分。Invoke-AgentCheck knowledge/test/query/test_grading.py test_grade_semantic。只对范围匹配且规则未决的原句询问，核对返回句、主体和条件，拒绝注入和越界，失败保守退出。

## 2. 独立上下文

- [x] 2.1 TASK-055 [SC-090 / TEST-090] 动态预算。Invoke-AgentCheck knowledge/test/query/test_agent_context.py test_context_budget。按实际消息计数且先预留回复，超限前拒绝，失败不返还，不改变旧模型默认行为。

- [x] 2.2 TASK-056 [SC-091 / TEST-091] 可见清单与卸载。Invoke-AgentCheck knowledge/test/query/test_agent_context.py test_context_manifest。保留适用原句不截断，反证优先，清单与实际输入一致，只卸载未取回项不具引用资格，跨域与过期拒绝。

## 3. 有限补查与计划增量

- [x] 3.1 TASK-057 [SC-092 / TEST-092] 停止与动作选择。Invoke-AgentCheck knowledge/test/query/test_agent_loop.py test_loop_policy。仅对缺失目标启动未使用渠道，终止理由稳定，禁止重派旧动作及绕过依赖。

- [x] 3.2 TASK-058 [SC-093 / TEST-093] 真实定向补查。Invoke-AgentCheck knowledge/test/query/test_agent_loop.py test_loop_retrieve。复用同一 ToolRun、全局证据与局部排序。只新增缺失动作，重复不增票，重复片停止。

- [x] 3.3 TASK-059 [SC-094 / TEST-094] 增量重规划。Invoke-AgentCheck knowledge/test/query/test_agent_loop.py test_loop_replan。校验整个增量后按依赖执行一次，复用既有结果，全部尝试合计不超上限，取消后无后续派发。

## 4. 核验与交付

- [x] 4.1 TASK-060 [SC-095 / TEST-095] 结构化草稿。Invoke-AgentCheck knowledge/test/query/test_verified_answer.py test_answer_draft。校验全部原子陈述与可见 ID，保留明确依据、反证、冲突和未决条件。决定性资料放不下则不发肯定结论。

- [x] 4.2 TASK-061 [SC-096 / TEST-096] 修正与复核。Invoke-AgentCheck knowledge/test/query/test_verified_answer.py test_answer_repair。至多一次重写，整稿重验，无法验证时只给保守提示，绝不复用未通过草稿。

- [x] 4.3 TASK-062 [SC-097 / TEST-097] 候选整合。Invoke-AgentCheck knowledge/test/query/test_decision_service.py test_decision_service。真实阶段串联并复查身份，只在通过后交付最终文本，失败无成功写入，暴露安全进度和合格写入资格。

- [x] 4.4 TASK-063 [SC-098 / TEST-098] 隔离页面与时序。Invoke-AgentCheck knowledge/test/query/test_decision_preview.py test_decision_preview。SSE 仅安全进度先行，final 唯一，界面显示结论与可核对来源。原始错误与草稿不可见，不写正式历史。

- [x] 4.5 TASK-064 [SC-099 / TEST-099] 冻结配对回放。Invoke-AgentCheck knowledge/test/query/test_decision_baseline.py test_decision_pairs。逐题记录判断、调用、引用和耗时，明确增益与额外开销，旧题集和控制条件不变。

## 5. 受托验收

- [ ] 5.1 TASK-065 [SC-086 / TEST-086 至 SC-099 / TEST-099] 复核全量、页面、门槛、编号、链接、Git 和 OpenSpec。
