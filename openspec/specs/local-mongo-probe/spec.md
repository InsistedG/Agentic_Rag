# local-mongo-probe Specification

## Purpose

为 ADR-011 提供可复跑的单机 MongoDB 副本集隔离实验，实际检查官方 Saver 的暂停接续、归属边界、TTL、唯一索引与跨集合原子性，记录不满足的准入条件。

## Requirements

### Requirement: SPEC-065 独立 MongoDB 副本集检查点实测

候选系统 MUST 为 ADR-011 提供可复跑的单机 MongoDB 副本集隔离实验，实际检查官方 Saver 的暂停接续、归属边界、TTL、唯一索引与跨集合原子性，记录不满足的准入条件。

关联 PRD-001、ADR-011、ADR-012。

#### Scenario: SC-213 隔离实验入口

- **WHEN** 未指定或错误的程序、绑定非本机、错误数据库路径、PID、配置、端口、版本和副本集
- **THEN** 默认检查零数据库访问。二进制、子进程或回环归属不明即拒绝，不连接现有环境。只允许固定程序及新建目录，实验不依赖项目私有配置
- **验证** TEST-213，Invoke-AgentCheck knowledge/test/query/test_mongo_lab_guard.py test_mongo_lab_guard。

#### Scenario: SC-214 恢复候选判据

- **WHEN** 真实单机副本集测得检查点、事务、租约、重试、到期与归属结果，或缺失必要实证
- **THEN** 实测报告区分原生能力与额外事务控制，失败事实或不完整证据不得批准切换。使用合成标记，实测官方包与服务版本并保留复验步骤
- **验证** TEST-214，Invoke-AgentCheck knowledge/test/query/test_mongo_measurement.py test_mongo_measurement。
