# Tasks

## 1. 严格 TDD

- [x] 1.1 TASK-188 [SC-203 / TEST-203] 清单编码与隔离安装。Invoke-AgentCheck knowledge/test/query/test_offline_setup.py test_offline_setup。均正确解码，按文档复建基础环境，恢复插件不重复安装基础图包，插件前后依赖校验通过。

- [x] 1.2 TASK-189 [SC-204 / TEST-204] 插件归属检查。Invoke-AgentCheck knowledge/test/query/test_preview_plugin_origin.py test_preview_plugin_origin。拒绝使用意外来源，仅兼容来自指定目录的三个恢复插件及基础环境的图包，保留原有内存探针与多轮独立运行。

## 2. 验收

- [x] 2.1 TASK-190 [SC-203 / TEST-203、SC-204 / TEST-204] 复验定向红绿与预览启动旧契约。在新建隔离环境分别运行 pip check、基础入口、插件组合和真实 sqlite_ok 内存探针，不切换已有服务。
