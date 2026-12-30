# 独立 MongoDB 副本集检查点实测

## Why

Phase 6 的 MongoDB 探针只验证内存集合，不能判断真实唯一索引、TTL 延迟、分批写入与任务租约事务。单机 SQLite 的验收不能作为 MongoDB 准入依据。

## What Changes

为 ADR-011 提供可复跑的单机 MongoDB 副本集隔离实验，实际检查官方 Saver 的暂停接续、归属边界、TTL、唯一索引与跨集合原子性，记录不满足的准入条件。

## Capabilities

### New Capabilities

- `local-mongo-probe` — 独立 MongoDB 副本集检查点实测。

### Modified Capabilities

无。

## Impact

[审批单](../../../../docs/reviews/phase-7.20-start.md)。禁止指定现有连接、服务、端口或数据库。不触碰 VMware、生产集合、用户资料、原部署与默认依赖。不迁移、不替换 SQLite，不将验证结果当成生产适配通过。
