# Tasks

## 1. 隔离启动

- [x] 1.1 TASK-104 [SC-135 / TEST-135] 进程与页面归属。Invoke-AgentCheck knowledge/test/query/test_preview_owner.py test_preview_owner。只认回环、预期启动命令、解释器和工作目录，同一进程返回本版模板才可打开。陌生占用和重定向都不得跟随，无法确认时拒绝。

- [x] 1.2 TASK-105 [SC-136 / TEST-136] 同机启动与复用。Invoke-AgentCheck knowledge/test/query/test_preview_launcher.py test_preview_launcher。只从固定入口开多轮与恢复，子进程独立、隐藏、限时。插件缺失不影响多轮，复用时不能再次启动，无外部连接。

- [x] 1.3 TASK-106 [SC-137 / TEST-137] 双击交付与并发。Invoke-AgentCheck knowledge/test/query/test_preview_launcher.py test_preview_command。同时只有一个启动者，检查模式不启动服务或浏览器。正常入口只打开确认可用的页，失败提示不展示异常正文。

## 2. 受托验收

- [x] 2.1 TASK-107 [SC-135 / TEST-135 至 SC-137 / TEST-137] 实测本地命令、复用和回归，核对链接、编号、规格与范围，验收后归档。
