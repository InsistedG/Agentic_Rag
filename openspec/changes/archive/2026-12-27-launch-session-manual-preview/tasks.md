## 1. 实施及验证

- [x] 1.1 TASK-449 [SC-402 / TEST-402] knowledge/test/query/manual_memory_preview.py、session_manual_page.py、preview_owner.py、test_session_manual_launcher.py。共享页面构造，逐字节核对预览归属与进程变化，锁定旧页面。
- [x] 1.2 TASK-450 [SC-403 / TEST-403] knowledge/test/query/preview_launcher.py、test_session_manual_launcher.py、start-session-preview.cmd。独立选项、锁、环境、期限、检查与打开，拒绝冲突和无效配置。
- [x] 1.3 TASK-451 [SC-404 / TEST-404] 同一测试、docs/engineering/agent-checks.md、docs/evaluations/phase-7.85-session-launcher.md。当前宿主无干扰复用及重放目录反例，文档记录本机条件和到期行为。
- [x] 1.4 TASK-452 [SC-402 / TEST-402, SC-403 / TEST-403, SC-404 / TEST-404] docs/README.md、docs/STATUS.md、受托验收、归档及本机恢复核对。
