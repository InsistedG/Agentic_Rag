# Tasks

[启动单](../../../../docs/reviews/phase-6-start.md)。每项先观察行为失败，保留原断言和对照。

## 1. 功能与故障

- [x] 1.1 TASK-079 [SC-112 / TEST-112] 归属与快照。Invoke-AgentCheck knowledge/test/query/test_recovery_store.py test_recovery_scope。不复用会话号，未完成时不返回答案，异主和旧版本拒绝。

- [x] 1.2 TASK-080 [SC-113 / TEST-113] 租约接管。Invoke-AgentCheck knowledge/test/query/test_recovery_store.py test_recovery_lease。同一时刻只发一项有效租约，旧写入不能覆盖新进度。

- [x] 1.3 TASK-081 [SC-114 / TEST-114] 取消与终态。Invoke-AgentCheck knowledge/test/query/test_recovery_store.py test_recovery_terminal。仅一个不可覆盖终态，清理只影响到期线程。

- [x] 1.4 TASK-082 [SC-115 / TEST-115] 检查点访问。Invoke-AgentCheck knowledge/test/query/test_recovery_checkpoint.py test_recovery_fence。每次实际写入受数据库同事务校验，拒绝旧主、到期、异线程和取消。

- [x] 1.5 TASK-083 [SC-116 / TEST-116] 持久图接续。Invoke-AgentCheck knowledge/test/query/test_recovery_checkpoint.py test_recovery_graph。真实 StateGraph 接续仅执行剩余交付节点，无正文和异常持久化，不能接续时明确拒绝。

- [x] 1.6 TASK-084 [SC-117 / TEST-117] 核验与中断。Invoke-AgentCheck knowledge/test/query/test_recovery_manager.py test_recovery_delivery。只发布完整核验结果，未确认步骤禁止重跑，缺依赖明确中断。

- [x] 1.7 TASK-085 [SC-118 / TEST-118] 副作用补偿。Invoke-AgentCheck knowledge/test/query/test_recovery_manager.py test_recovery_effect。相同键重试只生效一次，不能覆盖更正和撤销。

- [x] 1.8 TASK-086 [SC-119 / TEST-119] 真实重启。Invoke-AgentCheck knowledge/test/query/test_recovery_manager.py test_recovery_restart。原工具不再启动，已完成不改变结果，核查剩余任务与容量。

- [x] 1.9 TASK-087 [SC-120 / TEST-120] 快照重连。Invoke-AgentCheck knowledge/test/query/test_recovery_api.py test_recovery_stream。只返回所属任务的最新快照，重复读取不增加工具与写入。

- [x] 1.10 TASK-088 [SC-121 / TEST-121] 体验与回退。Invoke-AgentCheck knowledge/test/query/test_recovery_preview.py test_recovery_page。展示原片和终态，模拟标识明确，无草稿和凭证，默认入口保持。

## 2. 验收

- [x] 2.1 TASK-089 [SC-112 / TEST-112 至 SC-121 / TEST-121] 复核全量、故障矩阵、页面、链接、编号、Git 范围和严格校验。更新阶段验收、交接与导航，受托验收后同步并逐条核对。
