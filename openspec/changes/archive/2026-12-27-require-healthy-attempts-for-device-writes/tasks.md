## 1. 实施及验证

- [x] 1.1 TASK-500 [SC-441 / TEST-441] knowledge/processor/query_process/agent/service.py、knowledge/test/query/test_device_write_health.py。以原图和多渠道回执锁定资格，保留已有答案与来源核验。
- [x] 1.2 TASK-501 [SC-442 / TEST-442] 同专项。目录会话与单轮、同步与 SSE、重新询问、更正后从故障恢复。验证没有旧目标回流和新目标错误落库。
- [x] 1.3 TASK-502 [SC-443 / TEST-443] 同专项。恢复管理器、任务库、记忆及检查点回调。区分合格写入与故障前置拒绝，保留澄清和缺证对照。
- [x] 1.4 TASK-503 [SC-441 / TEST-441, SC-442 / TEST-442, SC-443 / TEST-443] docs/README.md、docs/STATUS.md、docs/evaluations/README.md、docs/evaluations/phase-7.97-write-health.md、验收单和空仓恢复。
