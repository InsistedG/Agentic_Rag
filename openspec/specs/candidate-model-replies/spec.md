# candidate-model-replies Specification

## Purpose

在候选路径拒收矛盾或未完成的模型响应，预留后重新检查派发资格，为写作模型按实际消息开销保护可容纳的关键证据。

## Requirements

### Requirement: SPEC-053 候选模型拒绝信号、派发与写作窗口

候选系统 MUST 在候选路径拒收矛盾或未完成的模型响应，预留后重新检查派发资格，为写作模型按实际消息开销保护可容纳的关键证据。

关联 PRD-001、ADR-003、ADR-004、ADR-005、ADR-007、ADR-009、ADR-010。

#### Scenario: SC-163 结构化模型终态和撤销

- **WHEN** 正常及异常的 LangChain 消息、拒绝、异常调用和预留间撤销
- **THEN** 禁止带拒绝、工具动作、错误状态或未完成的消息控制决策。预留间失权后零实际调用，保留受控失败和预算
- **验证** TEST-163，Invoke-AgentCheck knowledge/test/query/test_model_finality.py test_model_finality。

#### Scenario: SC-164 工具内模型终态

- **WHEN** 图谱或 HyDE 收到冲突元数据、拒绝、分片、历史替身或合法文本
- **THEN** 坏响应不再编码或检索，预算照扣。独立旧节点不变，候选工具沿用统一检查
- **验证** TEST-164，Invoke-AgentCheck knowledge/test/query/test_tool_finality.py test_tool_finality。

#### Scenario: SC-165 写作窗口与证据

- **WHEN** 窗口或剩余总量只能容纳部分原句、恰好装下或少一字节
- **THEN** 按实际写作请求扣除固定开销，保留可放入的必要证据。受限不得挤掉独立反证或引用卸载片段，已知缺少必要证据时不派发写作，最终预留与核验不放宽
- **验证** TEST-165，Invoke-AgentCheck knowledge/test/query/test_writer_window.py test_writer_window。

#### Scenario: SC-166 决策端到端核验

- **WHEN** 在规划、分级、写作或核验各阶段注入真实消息对象和拒绝对照
- **THEN** 冲突回包不能凭其正文取得肯定结论和写入资格。合法 D2 和 A1 仍准确，异常文本不外泄
- **验证** TEST-166，Invoke-AgentCheck knowledge/test/query/test_model_decisions.py test_model_decisions。
