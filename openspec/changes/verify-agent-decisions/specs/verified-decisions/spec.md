## Purpose

将多商品判断拆成必要事实，只让用户看到可追溯的核验结果或保守说明，并对候选的取证与修正次数设置运行上限。

## ADDED Requirements

### Requirement: SPEC-030 事实归属与判定

候选系统 MUST 只用当前运行、目标和适用范围内可追踪的证据作判断。

关联 PRD-001 与 ADR-001、ADR-002、ADR-004、ADR-005、ADR-006、ADR-007、ADR-009、ADR-010、ADR-012。

#### Scenario: SC-086 冻结对照

- **WHEN** 准备双屏互斥、可行、缺项、冲突、补查、故障、问候和单品变体
- **THEN** 12 个唯一用例，原影子入口无核验结论，原题及路由集指纹不变
- **验证** TEST-086，Invoke-AgentCheck knowledge/test/query/test_decision_baseline.py test_decision_baseline。

#### Scenario: SC-087 原文与适用条件

- **WHEN** 正反例含相邻型号、错条件、冒名、未选中、错快照、指令文本和多句材料
- **THEN** 按命中任务和目标绑定合法来源，保留原文区间及指纹，属性数值和否定词不丢失，未知不等同支持
- **验证** TEST-087，Invoke-AgentCheck knowledge/test/query/test_grading.py test_grade_source。

#### Scenario: SC-088 必要条件与冲突

- **WHEN** 互斥证据缺失、同范围矛盾、其他条件未知、重复命中或全部故障
- **THEN** 全支持才可行，单项明确反证可否决，冲突未知与服务故障单列，排序不能裁决真伪
- **验证** TEST-088，Invoke-AgentCheck knowledge/test/query/test_grading.py test_grade_verdict。

#### Scenario: SC-089 按需语义评分

- **WHEN** 格式不确定、无法归属、语义模型错引、超时或与明确原文矛盾
- **THEN** 只对范围匹配且规则未决的原句询问，核对返回句、主体和条件，拒绝注入和越界，失败保守退出
- **验证** TEST-089，Invoke-AgentCheck knowledge/test/query/test_grading.py test_grade_semantic。

### Requirement: SPEC-031 独立上下文

候选系统 MUST 按节点和运行隔离实际输入、可见片段及调用预算。

关联 PRD-001 与 ADR-001、ADR-002、ADR-004、ADR-005、ADR-006、ADR-007、ADR-009、ADR-010、ADR-012。

#### Scenario: SC-090 动态预算

- **WHEN** 窗口临界、并发预留、异常、超长响应及结构化模型重试
- **THEN** 按实际消息计数且先预留回复，超限前拒绝，失败不返还，不改变旧模型默认行为
- **验证** TEST-090，Invoke-AgentCheck knowledge/test/query/test_agent_context.py test_context_budget。

#### Scenario: SC-091 可见清单与卸载

- **WHEN** 关键否定或冲突原句排最后，长材料超窗、异域读取或过期
- **THEN** 保留适用原句不截断，反证优先，清单与实际输入一致，只卸载未取回项不具引用资格，跨域与过期拒绝
- **验证** TEST-091，Invoke-AgentCheck knowledge/test/query/test_agent_context.py test_context_manifest。

### Requirement: SPEC-032 有限补查与计划增量

候选系统 MUST 按剩余证据缺口和运行预算控制每次重入，禁止以轮次重置配额。

关联 PRD-001 与 ADR-001、ADR-002、ADR-004、ADR-005、ADR-006、ADR-007、ADR-009、ADR-010、ADR-012。

#### Scenario: SC-092 停止与动作选择

- **WHEN** 已覆盖、反证、无进展、预算不足或未满足前置
- **THEN** 仅对缺失目标启动未使用渠道，终止理由稳定，禁止重派旧动作及绕过依赖
- **验证** TEST-092，Invoke-AgentCheck knowledge/test/query/test_agent_loop.py test_loop_policy。

#### Scenario: SC-093 真实定向补查

- **WHEN** 首轮缺口，补查得到决定性原片或重复片
- **THEN** 复用同一 ToolRun、全局证据与局部排序。只新增缺失动作，重复不增票，重复片停止
- **验证** TEST-093，Invoke-AgentCheck knowledge/test/query/test_agent_loop.py test_loop_retrieve。

#### Scenario: SC-094 增量重规划

- **WHEN** 第一轮补查有进展仍有缺口，模型返回环、已覆盖任务、未知工具、超额或合法依赖
- **THEN** 校验整个增量后按依赖执行一次，复用既有结果，全部尝试合计不超上限，取消后无后续派发
- **验证** TEST-094，Invoke-AgentCheck knowledge/test/query/test_agent_loop.py test_loop_replan。

### Requirement: SPEC-033 核验与交付

候选系统 MUST 只发布与实际可见清单、必要条件及合格终态一致的结果。

关联 PRD-001 与 ADR-001、ADR-002、ADR-004、ADR-005、ADR-006、ADR-007、ADR-009、ADR-010、ADR-012。

#### Scenario: SC-095 结构化草稿

- **WHEN** 草稿引用错型号、漏前提、未入窗、偷换结论、伪造原句或添加替代方案
- **THEN** 校验全部原子陈述与可见 ID，保留明确依据、反证、冲突和未决条件。决定性资料放不下则不发肯定结论
- **验证** TEST-095，Invoke-AgentCheck knowledge/test/query/test_verified_answer.py test_answer_draft。

#### Scenario: SC-096 修正与复核

- **WHEN** 语义裁判否决或失败，修正仍非法或出现截断
- **THEN** 至多一次重写，整稿重验，无法验证时只给保守提示，绝不复用未通过草稿
- **验证** TEST-096，Invoke-AgentCheck knowledge/test/query/test_verified_answer.py test_answer_repair。

#### Scenario: SC-097 候选整合

- **WHEN** 从快速路径、复杂方案、缺项、故障和取消进入闭环
- **THEN** 真实阶段串联并复查身份，只在通过后交付最终文本，失败无成功写入，暴露安全进度和合格写入资格
- **验证** TEST-097，Invoke-AgentCheck knowledge/test/query/test_decision_service.py test_decision_service。

#### Scenario: SC-098 隔离页面与时序

- **WHEN** 双模式切换、核验卡住、异常后重试与普通应用恢复
- **THEN** SSE 仅安全进度先行，final 唯一，界面显示结论与可核对来源。原始错误与草稿不可见，不写正式历史
- **验证** TEST-098，Invoke-AgentCheck knowledge/test/query/test_decision_preview.py test_decision_preview。

#### Scenario: SC-099 冻结配对回放

- **WHEN** 在同一合成快照比较关闭补查与开启补查
- **THEN** 逐题记录判断、调用、引用和耗时，明确增益与额外开销，旧题集和控制条件不变
- **验证** TEST-099，Invoke-AgentCheck knowledge/test/query/test_decision_baseline.py test_decision_pairs。
