# run-recovery Specification

## Purpose

在隔离入口为单次核验任务分配独立运行与线程，持久记录终态和取消。真实 LangGraph 保存交付阶段的检查点，授权后从最新进度接续。最终结果与待补偿记忆同事务记录，在确定完成后按原版本重试。SSE 每次返回最新快照。

## Requirements

### Requirement: SPEC-038 任务生命周期

系统 MUST 对每次运行独立授权并在并发状态转换时维护唯一终态。

关联 PRD-001 与 ADR-002、ADR-008、ADR-010、ADR-011、ADR-012。

#### Scenario: SC-112 归属与快照

- **WHEN** 分配多次任务或另一代会话读取
- **THEN** 不复用会话号，未完成时不返回答案，异主和旧版本拒绝
- **验证** TEST-112，Invoke-AgentCheck knowledge/test/query/test_recovery_store.py test_recovery_scope。

#### Scenario: SC-113 租约接管

- **WHEN** 并行抢占、到期接管与旧执行者迟到
- **THEN** 同一时刻只发一项有效租约，旧写入不能覆盖新进度
- **验证** TEST-113，Invoke-AgentCheck knowledge/test/query/test_recovery_store.py test_recovery_lease。

#### Scenario: SC-114 取消与终态

- **WHEN** 取消与完成竞争、重复取消或过期清理
- **THEN** 仅一个不可覆盖终态，清理只影响到期线程
- **验证** TEST-114，Invoke-AgentCheck knowledge/test/query/test_recovery_store.py test_recovery_terminal。

### Requirement: SPEC-039 持久检查点

系统 MUST 只允许当前有效执行者为所属线程读写受限检查点。

关联 PRD-001 与 ADR-002、ADR-008、ADR-010、ADR-011、ADR-012。

#### Scenario: SC-115 检查点访问

- **WHEN** 原生检查点写入、pending writes 与失效竞态
- **THEN** 每次实际写入受数据库同事务校验，拒绝旧主、到期、异线程和取消
- **验证** TEST-115，Invoke-AgentCheck knowledge/test/query/test_recovery_checkpoint.py test_recovery_fence。

#### Scenario: SC-116 持久图接续

- **WHEN** 同库重开、丢失检查点、非法恢复配置或插件缺失
- **THEN** 真实 StateGraph 接续仅执行剩余交付节点，无正文和异常持久化，不能接续时明确拒绝
- **验证** TEST-116，Invoke-AgentCheck knowledge/test/query/test_recovery_checkpoint.py test_recovery_graph。

### Requirement: SPEC-040 恢复与补偿

系统 MUST 区分可接续进度、已核验结果和幂等副作用。

关联 PRD-001 与 ADR-002、ADR-008、ADR-010、ADR-011、ADR-012。

#### Scenario: SC-117 核验与中断

- **WHEN** 核验成功、评估失败或写入检查点前后中断
- **THEN** 只发布完整核验结果，未确认步骤禁止重跑，缺依赖明确中断
- **验证** TEST-117，Invoke-AgentCheck knowledge/test/query/test_recovery_manager.py test_recovery_delivery。

#### Scenario: SC-118 副作用补偿

- **WHEN** 完成后写入超时、收据丢失、旧版本重放或撤销
- **THEN** 相同键重试只生效一次，不能覆盖更正和撤销
- **验证** TEST-118，Invoke-AgentCheck knowledge/test/query/test_recovery_manager.py test_recovery_effect。

#### Scenario: SC-119 真实重启

- **WHEN** 独立进程退出后重新打开存储接续
- **THEN** 原工具不再启动，已完成不改变结果，核查剩余任务与容量
- **验证** TEST-119，Invoke-AgentCheck knowledge/test/query/test_recovery_manager.py test_recovery_restart。

### Requirement: SPEC-041 重连与体验

系统 MUST 在隔离宿主中按任务提供已授权状态、取消和接续。

关联 PRD-001 与 ADR-002、ADR-008、ADR-010、ADR-011、ADR-012。

#### Scenario: SC-120 快照重连

- **WHEN** 跨会话、重连、取消和迟到结果
- **THEN** 只返回所属任务的最新快照，重复读取不增加工具与写入
- **验证** TEST-120，Invoke-AgentCheck knowledge/test/query/test_recovery_api.py test_recovery_stream。

#### Scenario: SC-121 体验与回退

- **WHEN** 点击样例、暂停、刷新、取消、恢复与关闭候选
- **THEN** 展示原片和终态，模拟标识明确，无草稿和凭证，默认入口保持
- **验证** TEST-121，Invoke-AgentCheck knowledge/test/query/test_recovery_preview.py test_recovery_page。
