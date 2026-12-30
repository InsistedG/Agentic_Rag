# Tasks

## 1. 严格 TDD

- [x] 1.1 TASK-136 [SC-161 / TEST-161] 模型延迟导入。Invoke-AgentCheck knowledge/test/query/test_offline_models.py test_offline_models。静态导入和替身路径不需要 FlagEmbedding 或 pymilvus.model，真实调用按原参数构造和复用，失败保留旧上层语义。

- [x] 1.2 TASK-137 [SC-162 / TEST-162] 直接依赖契约。Invoke-AgentCheck knowledge/test/query/test_offline_setup.py test_offline_setup。提供独立离线直接依赖清单，声明必要运行时和已使用的固定接口版本，避免默认引入模型包、恢复与观测插件。示例命令可跨工作树使用。

## 2. 验收

- [x] 2.1 TASK-138 [SC-161 / TEST-161、SC-162 / TEST-162] 原样回归和插件均无失败跳过。另在阻止模型包导入的进程实测查询回归、检查当前解释器版本和可解析依赖，确认实际端口冷启动和两页可用。核对 Git 与规格归档。
