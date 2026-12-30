## 1. 启动和复验

- [x] 1.1 TASK-336 [SC-317 / TEST-317] 在 knowledge/test/query 下修改 workbench_catalog.py、preview_owner.py、test_bge_preview_owner.py，共享命令与模板，核对本机实例。
- [x] 1.2 TASK-337 [SC-318 / TEST-318] 更新 preview_launcher.py、新增 test_bge_launcher.py 及根目录 start-bge-preview.cmd，覆盖环境选择、检查、启动、复用与错误。
- [x] 1.3 TASK-338 [SC-319 / TEST-319] 在 bge_live_preview.py 与 test_bge_start_lock.py 复用页面构建并为模型加载全程加锁，核对启动失败与重新进入。
- [x] 1.4 TASK-339 [SC-317 / TEST-317, SC-318 / TEST-318, SC-319 / TEST-319] 本机回环冷启、复用、浏览器和两套目录回归。更新 README.md、docs/README.md、docs/STATUS.md、docs/engineering/agent-checks.md、docs/architecture/local-agent-runtime.md、阶段验收与正式规格。
