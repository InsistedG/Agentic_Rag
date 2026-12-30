# Tasks

## 1. 严格 TDD

- [x] 1.1 TASK-201 [SC-213 / TEST-213] 隔离实验入口。Invoke-AgentCheck knowledge/test/query/test_mongo_lab_guard.py test_mongo_lab_guard。默认检查零数据库访问。二进制、子进程或回环归属不明即拒绝，不连接现有环境。只允许固定程序及新建目录，实验不依赖项目私有配置。

- [x] 1.2 TASK-202 [SC-214 / TEST-214] 恢复候选判据。Invoke-AgentCheck knowledge/test/query/test_mongo_measurement.py test_mongo_measurement。实测报告区分原生能力与额外事务控制，失败事实或不完整证据不得批准切换。使用合成标记，实测官方包与服务版本并保留复验步骤。

## 2. 验收

- [x] 2.1 TASK-203 [SC-213 / TEST-213、SC-214 / TEST-214] 先做离线红绿，再用全新临时进程运行固定版本实验，重开复测，检查进程退出与自有目录清理、离线回归和既有插件。
