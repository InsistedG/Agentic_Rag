## 1. 实施及验证

- [x] 1.1 TASK-476 [SC-423 / TEST-423] knowledge/test/query/paired_display_preview.py、catalog_session_preview.py、test_paired_display_preview.py、paired_display_lab.html。复用目录与隔离环境，校验输入、任务、投影和异常回收。复审追加 knowledge/api/query_access.py，一次性会话退出时按原对象释放席位，复测并发和同号复用。
- [x] 1.2 TASK-477 [SC-424 / TEST-424] 同目录 paired_display_lab.html、test_paired_display_page.py。两列条件与原句、缺项和同片反证；窄屏、改选、无障碍、延迟与错误。
- [x] 1.3 TASK-478 [SC-425 / TEST-425] 同目录 preview_owner.py、preview_launcher.py、test_paired_display_launcher.py。固定站点、进程与页面指纹、互斥选项和复用。
- [x] 1.4 TASK-479 [SC-423 / TEST-423, SC-424 / TEST-424, SC-425 / TEST-425] docs/README.md、docs/STATUS.md、docs/engineering/agent-checks.md、docs/evaluations/phase-7.91-paired-preview.md、验收单、空仓恢复和本机核验。
