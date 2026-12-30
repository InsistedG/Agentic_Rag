## 1. 实施及验证

- [x] 1.1 TASK-385 [SC-354 / TEST-354] knowledge/test/query 下 scoped_page.py、test_scoped_page.py。复用核验模板并验证交互、同会话切换和两种传输。
- [x] 1.2 TASK-386 [SC-355 / TEST-355] 同目录 bge_live_preview.py、test_scoped_preview.py。只为独立九题入口装配严格请求范围、页面、Cookie 与同源策略，验证两种传输。
- [x] 1.3 TASK-387 [SC-356 / TEST-356] 同目录 scoped_preview.py、test_scoped_preview.py。独立进程、环境、模型预热、整套启动检查、资源释放、失败注入与实机浏览器。
- [x] 1.4 TASK-388 [SC-354 / TEST-354, SC-355 / TEST-355, SC-356 / TEST-356] docs/README.md、docs/engineering/agent-checks.md、docs/STATUS.md、审批与正式规格，双目录回归与本机恢复。
