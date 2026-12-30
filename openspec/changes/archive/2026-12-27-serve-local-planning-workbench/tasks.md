## 1. 实施及验证

- [x] 1.1 TASK-359 [SC-334 / TEST-334] knowledge/test/query/bge_live_preview.py、test_qwen_host.py。抽出共用装配，新增独立入口、限定问题和身份，核实对照、故障与恢复。
- [x] 1.2 TASK-360 [SC-335 / TEST-335] 同目录 qwen_page.py、test_qwen_page.py。复用原页面的核验结果和两种交付，提供五个固定选项，标注模型与数据范围，不改变旧模板。
- [x] 1.3 TASK-361 [SC-336 / TEST-336] 同目录 qwen_lite_preview.py、test_qwen_lite_preview.py。隔离进程与装配、受限准入、工作线程范围、退出释放。
- [x] 1.4 TASK-362 [SC-337 / TEST-337] 同目录 preview_launcher.py、preview_owner.py、workbench_catalog.py、test_qwen_launcher.py，根目录 start-qwen-preview.cmd。只认固定命令和本机目录，独占启动、校验页面与进程归属，复查旧入口。
- [x] 1.5 TASK-363 [SC-334 / TEST-334, SC-335 / TEST-335, SC-336 / TEST-336, SC-337 / TEST-337] 实机、浏览器与双目录回归。更新 docs/README.md、docs/STATUS.md、docs/architecture/local-agent-runtime.md、docs/engineering/agent-checks.md、阶段审查与规格，独立恢复。
