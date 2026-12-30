# Phase 6 · 核验结果恢复、取消与重连 验收单

**2026-12-27 · 受托通过本地隔离交付恢复。**见[启动范围](phase-6-start.md)、[委托](delegation-2026-12-27.md)、[离线检查](../engineering/agent-checks.md)。

## 审核记录

|任务|规格|场景与测试|选择器|证据|
|---|---|---|---|---|
|TASK-079|SPEC-038|SC-112 / TEST-112|test_recovery_scope|2 failed → 2 passed，含会话与线程隔离、重开和过期。|
|TASK-080|SPEC-038|SC-113 / TEST-113|test_recovery_lease|2 failed / 1 passed → 3 passed，六个连接仅一个领取。SC-112/113 补测 corrupt or lease_type，未知文本期限和布尔租约 5 failed → 5 passed。|
|TASK-081|SPEC-038|SC-114 / TEST-114|test_recovery_terminal|取消、迟到完成、同版覆盖和清理事务 6 failed → 6 passed。存储共 16 项。|
|TASK-082|SPEC-039|SC-115 / TEST-115|test_recovery_fence|原生写入在换主等情况下未阻止，24 failed → 24 passed。|
|TASK-083|SPEC-039|SC-116 / TEST-116|test_recovery_graph|原单轮图无持久入口对照 9 failed，插件缺失拒绝和真实图接续 9 passed。损坏和泄漏 9 failed / 7 passed → 16 passed，不一致与租约 8 failed / 9 passed → 17 passed。读权限与上下文 4 failed / 1 passed → 5 passed。一次误拒最新收据造成 9 项回归，纠正后基础 26 与插件 45 共 71 passed。|
|TASK-084|SPEC-040|SC-117 / TEST-117|test_recovery_delivery|6 failed / 6 passed → 12 passed，真实核验和同主体恢复，插件在该组为替身。|
|TASK-085|SPEC-040|SC-118 / TEST-118|test_recovery_effect|5 failed / 1 passed → 6 passed，核验发布与待办一并提交，回执丢失、并发重试、失效和更正。|
|TASK-086|SPEC-040|SC-119 / TEST-119|test_recovery_restart|旧字典对照已实测丢失。管理器重开组合 3 passed，独立进程 4 passed，详见[实测矩阵](../evaluations/phase-6-recovery.md)。|
|TASK-087|SPEC-041|SC-120 / TEST-120|test_recovery_stream|原宿主 12 项 404，新增同源独立宿主后 12 passed。并发取消与依赖错误追加 5 failed / 9 passed → 14 passed。|
|TASK-088|SPEC-041|SC-121 / TEST-121|test_recovery_page|原多轮模板缺少恢复行为，4 failed / 1 passed → 5 passed。JS 语法和 46 项模拟交互与宽度估算通过。|

### 受托浏览器检查

12 月 27 日 03:45，真实插件宿主仅监听回环。D1 启动后暂停 v2 无正文，刷新保留同一运行与版本，恢复成 v4 否决，4 条原片，重读不变。D2 暂停后取消 v3，刷新不再给出答案。T1 失败无内部异常，关闭暂停后 A1 查参可用，D2 直接完成肯定结论并显示 4 条原片。TestClient 与真实插件联合核对 5 项任务，15 个检查点、27 条写入、3 项完成且补偿成功、1 取消和 1 失败，各终态重复读取无额外工具调用。

基础全量首次 1138 passed，1 条已知警告。插件组合 143 passed。两次结果有重叠，执行命令见[复验说明](../evaluations/phase-6-recovery.md)。

## TASK-089 补充复审与受托决定

- 通过 `Invoke-AgentCheck knowledge/test/query 'recovery and (rollback or at_expiry)'` 复现跨连接回拨后读、恢复、补偿、旧租约写和到期前读取待办但到期后写入，5 failed → 5 passed。Task Store 保存数据库时间水位，业务冲突单独回滚。重开校验损坏水位，test_recovery_scope_watermark 4 failed / 1 passed → 5 passed。检查点连接增加已观察时钟，local_clock or committed_clock 24 failed → 24 passed。检查点含真实插件 95 项通过。
- SC-120。test_recovery_stream_http_details or revoked_after_read 2 failed / 1 passed → 3 passed，依赖异常或撤销不得携带原头与正文。test_recovery_stream_lost_ack 3 failed → 3 passed。暂停、完成与失败均能在同一租约内读回丢失确认的已提交收据，原会话能凭返回的任务号重连。独立临时故障探针曾因测试连接没关闭产生一个临时合成数据库，清理被自动审批拒绝。正式探针已使用连接关闭保护。
- 03:50 启动修正后宿主，原浏览器身份不能接续，显示状态未确认。移除本页关联后重试。D2 暂停 v2、刷新仍为同一任务、恢复 v4 给出 4 条原片；新任务取消 v3 重读不变。T1 失败后可正常查询 D1。已保留新的空白体验页。页面仅确认本次进程内浏览器重连。
- 按[复验命令](../evaluations/phase-6-recovery.md)运行基础全量 1178 passed、0 failed、0 skipped、1 条已知警告，30.37 秒。RECOVERY_SQLITE_TEST=1 的插件组合 183 passed、0 failed、0 skipped，22.21 秒。143 项首次插件组合中 API 使用替身，最终 183 项已将普通 API 流程接上真实检查点，可控竞态仍用屏障。额外的时间水位表使单任务小库实测 36864 字节。

Codex 按委托受托通过 TASK-079 至 089，批准同步 run-recovery。范围仅限核验后持久交付、独立测试库、单机恢复及合成页面。用户未亲测。未开放真实账号、MongoDB 检查点、旧图重放、线上恢复、历史数据、正式接口或发布。不同存储之间的补偿在写入授权点复核有效期，无分布式原子保证。过期逻辑失效和物理清理为两个动作，临时预览库正常退出时释放，异常退出可能留下合成文件。跨进程审批仍需持久身份与生产数据治理。关闭独立入口即可回退。
