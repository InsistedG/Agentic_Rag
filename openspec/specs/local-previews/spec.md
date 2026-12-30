# local-previews Specification

## Purpose

让用户在本机回环服务退出后双击一次重新体验多轮和恢复。只服务于原合成页面，不接真实客户、模型或数据库。

## Requirements

### Requirement: SPEC-046 本地合成预览生命周期

系统 MUST 仅启动或打开本工作树的两个独立合成页面，保留原有使用期限与身份边界。

关联 PRD-001 和 ADR-008、ADR-010、ADR-011、ADR-012。

#### Scenario: SC-135 进程与页面归属

- **WHEN** 本机指定端口为空、已有同工作树预览、外来占用、进程变更、重定向或错误页面
- **THEN** 只认回环、预期启动命令、解释器和工作目录，同一进程返回本版模板才可打开。陌生占用和重定向都不得跟随，无法确认时拒绝
- **验证** TEST-135，Invoke-AgentCheck knowledge/test/query/test_preview_owner.py test_preview_owner。

#### Scenario: SC-136 同机启动与复用

- **WHEN** 中文空格目录、首次启动、重复打开、启动超时、配置缺失或恢复插件不可用
- **THEN** 只从固定入口开多轮与恢复，子进程独立、隐藏、限时。插件缺失不影响多轮，复用时不能再次启动，无外部连接
- **验证** TEST-136，Invoke-AgentCheck knowledge/test/query/test_preview_launcher.py test_preview_launcher。

#### Scenario: SC-137 双击交付与并发

- **WHEN** 重复双击、旧标签重启后失效、检查模式与人工打开
- **THEN** 同时只有一个启动者，检查模式不启动服务或浏览器。正常入口只打开确认可用的页，失败提示不展示异常正文
- **验证** TEST-137，Invoke-AgentCheck knowledge/test/query/test_preview_launcher.py test_preview_command。
