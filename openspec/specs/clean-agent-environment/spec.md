# clean-agent-environment Specification

## Purpose

确保查询、恢复与观测的依赖清单在中文 Windows 默认编码下可读取，提供全新隔离环境复现证据，恢复页只信任指定插件目录内的 SQLite 实现。

## Requirements

### Requirement: SPEC-062 干净环境安装与恢复插件归属

候选系统 MUST 确保查询、恢复与观测的依赖清单在中文 Windows 默认编码下可读取，提供全新隔离环境复现证据，恢复页只信任指定插件目录内的 SQLite 实现。

关联 PRD-001、ADR-011、ADR-012。

#### Scenario: SC-203 清单编码与隔离安装

- **WHEN** Windows 未启用 Python UTF-8 模式，读取三份本地依赖清单
- **THEN** 均正确解码，按文档复建基础环境，恢复插件不重复安装基础图包，插件前后依赖校验通过
- **验证** TEST-203，Invoke-AgentCheck knowledge/test/query/test_offline_setup.py test_offline_setup。

#### Scenario: SC-204 插件归属检查

- **WHEN** 插件缺失、版本错位、元数据或导入来自指定目录之外
- **THEN** 拒绝使用意外来源，仅兼容来自指定目录的三个恢复插件及基础环境的图包，保留原有内存探针与多轮独立运行
- **验证** TEST-204，Invoke-AgentCheck knowledge/test/query/test_preview_plugin_origin.py test_preview_plugin_origin。
