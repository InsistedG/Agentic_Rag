# layered-memory Specification

## Purpose

为 B1 提供限域的多轮记忆。保留当前配置、补充、更正和撤回。每轮重新检索商品事实，模型假设与旧答案永远不能替代原片。

## Requirements

### Requirement: SPEC-034 记忆范围与来源

候选系统 MUST 按主体、代次、层级和来源检查每次操作，保留可信来源及有效期。

关联 PRD-001 与 ADR-002、ADR-008、ADR-009、ADR-010、ADR-012。

#### Scenario: SC-100 冻结多轮对照

- **WHEN** 双屏、指代、纠错、过期、撤回、错误和切换会话
- **THEN** 冻结独立脚本，现有单轮服务和旧摘要读取行为留证
- **验证** TEST-100，Invoke-AgentCheck knowledge/test/query/test_memory_baseline.py test_memory_baseline。

#### Scenario: SC-101 授权和工作层

- **WHEN** 匿名凭证、同主异会话、跨主体、失效代次和工作区关闭
- **THEN** 读写前核验作用域，工作值随轮结束丢弃，匿名无 User 权限
- **验证** TEST-101，Invoke-AgentCheck knowledge/test/query/test_memory_scope.py test_memory_scope。

#### Scenario: SC-102 持久值与写入资格

- **WHEN** 缺失来源键、空值、伪造输出、模型假设、残稿和非法字段
- **THEN** 只接受有来源的结构化目标与终态，拒绝任意文本、商品能力及旧失败答案
- **验证** TEST-102，Invoke-AgentCheck knowledge/test/query/test_memory_scope.py test_memory_eligibility。

### Requirement: SPEC-035 版本与撤销

候选系统 MUST 在确认版本上实施幂等更正，优先隔离失效记录并允许重试。

关联 PRD-001 与 ADR-002、ADR-008、ADR-009、ADR-010、ADR-012。

#### Scenario: SC-103 受控读写

- **WHEN** 第一轮成功，重复回调、同键异值和数据库重开
- **THEN** 单一确认记录，重放无重复副作用，所有者和版本可核对
- **验证** TEST-103，Invoke-AgentCheck knowledge/test/query/test_memory_provider.py test_memory_store。

#### Scenario: SC-104 更正与竞争

- **WHEN** 重放旧版本、同时更正、提交后丢确认及确认前中断
- **THEN** 过期版本不可覆盖新值，只认已提交收据，同版并发仅一项生效
- **验证** TEST-104，Invoke-AgentCheck knowledge/test/query/test_memory_provider.py test_memory_correction。

#### Scenario: SC-105 撤回与删除重试

- **WHEN** 旧任务迟到、清理出错、同键重试前写入新值
- **THEN** 逻辑撤回先完成，明确物理待办，重试仅清理旧版本
- **验证** TEST-105，Invoke-AgentCheck knowledge/test/query/test_memory_provider.py test_memory_forget。

#### Scenario: SC-106 有效期和授权撤销

- **WHEN** 精确到期、时钟回退、用户撤销同意或会话代次失效
- **THEN** 到期即停用，旧权限不可读写，回退时钟不复活已过期项
- **验证** TEST-106，Invoke-AgentCheck knowledge/test/query/test_memory_provider.py test_memory_expiry。

### Requirement: SPEC-036 候选提供者与多轮调用

候选系统 MUST 由服务端控制可见上下文，外部对照只读且不能影响判断。

关联 PRD-001 与 ADR-002、ADR-008、ADR-009、ADR-010、ADR-012。

#### Scenario: SC-107 旧工具及 Mem0 只读对照

- **WHEN** 旧摘要、过滤错配、缺字段、过期、异主记录及 Provider 故障
- **THEN** 请求绑定服务端作用域，返回前逐条复核，异常隔离且无写调用
- **验证** TEST-107，Invoke-AgentCheck knowledge/test/query/test_memory_shadow.py test_memory_shadow。

#### Scenario: SC-108 目标补全

- **WHEN** 新问题、单品指代、缺少扩展坞、补充型号、否认与切题
- **THEN** 只继承明确相关条件，重新检索并核验，故障和歧义不能沿用旧值
- **验证** TEST-108，Invoke-AgentCheck knowledge/test/query/test_memory_dialog.py test_memory_dialog。

#### Scenario: SC-109 写入和失效竞争

- **WHEN** 工具异常、存储故障、授权变化、重试或撤回与在途结果竞争
- **THEN** 失效后不发布旧结果，正常单轮可降级，重复与不合格响应不写成功记忆
- **验证** TEST-109，Invoke-AgentCheck knowledge/test/query/test_memory_dialog.py test_memory_delivery。

### Requirement: SPEC-037 体验和对照

候选系统 MUST 在隔离入口核对会话行为、接口结果、故障和副作用。

关联 PRD-001 与 ADR-002、ADR-008、ADR-009、ADR-010、ADR-012。

#### Scenario: SC-110 隔离聊天页

- **WHEN** 同步或流式提交、跨主体访问、刷新、新会话、清除和再次提问
- **THEN** 真实会话校验下连贯多轮，界面标注合成来源，匿名无跨会话记忆
- **验证** TEST-110，Invoke-AgentCheck knowledge/test/query/test_memory_preview.py test_memory_preview。

#### Scenario: SC-111 分组回放

- **WHEN** 相同初始状态对照无记忆、Session、只读候选和受控 User
- **THEN** 报告有效轮次、纠错、污染、遗忘、写入和时延，真实与替身分列
- **验证** TEST-111，Invoke-AgentCheck knowledge/test/query/test_memory_baseline.py test_memory_pairs。
