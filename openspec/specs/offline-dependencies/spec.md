# offline-dependencies Specification

## Purpose

让本地合成测试和预览无需导入真实 BGE 模型包即可启动，提供可核对的离线直接依赖清单与重建命令，保留正式调用的加载、缓存、失败和日志约定。

## Requirements

### Requirement: SPEC-052 离线环境复现与模型按需加载

候选系统 MUST 让本地合成测试和预览无需导入真实 BGE 模型包即可启动，提供可核对的离线直接依赖清单与重建命令，保留正式调用的加载、缓存、失败和日志约定。

关联 PRD-001、ADR-005、ADR-006、ADR-012。

#### Scenario: SC-161 模型延迟导入

- **WHEN** 真实模型包缺失、无路径、合成服务装配、首次调用和缓存命中
- **THEN** 静态导入和替身路径不需要 FlagEmbedding 或 pymilvus.model，真实调用按原参数构造和复用，失败保留旧上层语义
- **验证** TEST-161，Invoke-AgentCheck knowledge/test/query/test_offline_models.py test_offline_models。

#### Scenario: SC-162 直接依赖契约

- **WHEN** 复建合成预览、查询回归、RAGAS 及恢复插件验证环境
- **THEN** 提供独立离线直接依赖清单，声明必要运行时和已使用的固定接口版本，避免默认引入模型包、恢复与观测插件。示例命令可跨工作树使用
- **验证** TEST-162，Invoke-AgentCheck knowledge/test/query/test_offline_setup.py test_offline_setup。
