# Phase 6 · 核验结果恢复、取消与重连 启动单

2026-12-27，codex/agentic-rag 基点 5962915 加前序未提交差异。依据[本次委托](delegation-2026-12-27.md)单独代审。

[PRD-001](../prd/PRD-001-agentic-rag-product-assistant.md) B1，ADR-002、ADR-008、ADR-010、ADR-011、ADR-012 为已接受原则。

[提案](../../openspec/changes/archive/2026-12-27-recover-verified-runs/proposal.md) · [设计](../../openspec/changes/archive/2026-12-27-recover-verified-runs/design.md) · [规格](../../openspec/changes/archive/2026-12-27-recover-verified-runs/specs/run-recovery/spec.md) · [任务](../../openspec/changes/archive/2026-12-27-recover-verified-runs/tasks.md)

## 受托审议 v1.0

Phase 4 与 Phase 5 的组合基线为 1008 项通过。独立核验页仍受策略限制，多轮页已复验窄屏，补充撤销测试仍在修正。先独立验收租约、存储、检查点，不依赖上述页面通过。组合测试须复跑失效及重放。未解除的门槛保持关闭。

核验完成与用户看到结果之间存在中断窗口。当前任务字典、一次性队列在进程消失后不能重连，直接重跑会重复调用工具或覆盖更新后的设备。

在隔离入口为单次核验任务分配独立运行与线程，持久记录终态和取消。真实 LangGraph 保存交付阶段的检查点，授权后从最新进度接续。最终结果与待补偿记忆同事务记录，在确定完成后按原版本重试。SSE 每次返回最新快照。

只允许回环、合成资料、每次独立临时库。不开放任意文本存盘，不保存身份凭证、用户问题、草稿或原始异常。不恢复检索中间步骤，不改变默认图、已有端点、生产依赖、真实历史和长期画像。不对外提交或发布。

## 实施与验收

按表从上到下。存储和检查点接口冻结后可并行验证，组合依赖两者。独立页展示双屏核验、暂停后刷新、恢复、重复取消。测试环境沿用离线检查，插件仅在专用进程启用，真实插件矩阵额外运行，基础环境仍执行无插件降级检查。

|任务|规格及场景|验证|涉及文件|验收条件|
|---|---|---|---|---|
|TASK-079|SPEC-038 / SC-112|TEST-112|knowledge/processor/query_process/recovery/store.py、knowledge/processor/query_process/recovery/__init__.py、knowledge/test/query/test_recovery_store.py|test_recovery_scope。不复用会话号，未完成时不返回答案，异主和旧版本拒绝|
|TASK-080|SPEC-038 / SC-113|TEST-113|knowledge/processor/query_process/recovery/store.py、knowledge/test/query/test_recovery_store.py|test_recovery_lease。同一时刻只发一项有效租约，旧写入不能覆盖新进度|
|TASK-081|SPEC-038 / SC-114|TEST-114|knowledge/processor/query_process/recovery/store.py、knowledge/test/query/test_recovery_store.py|test_recovery_terminal。仅一个不可覆盖终态，清理只影响到期线程|
|TASK-082|SPEC-039 / SC-115|TEST-115|knowledge/processor/query_process/recovery/checkpoint.py、knowledge/test/recovery/requirements.txt、knowledge/test/query/test_recovery_checkpoint.py|test_recovery_fence。每次实际写入受数据库同事务校验，拒绝旧主、到期、异线程和取消|
|TASK-083|SPEC-039 / SC-116|TEST-116|knowledge/processor/query_process/recovery/checkpoint.py、knowledge/test/recovery/test_sqlite.py、knowledge/test/query/test_recovery_checkpoint.py|test_recovery_graph。真实 StateGraph 接续仅执行剩余交付节点，无正文和异常持久化，不能接续时明确拒绝|
|TASK-084|SPEC-040 / SC-117|TEST-117|knowledge/processor/query_process/recovery/manager.py、knowledge/processor/query_process/recovery/store.py、knowledge/test/query/test_recovery_manager.py|test_recovery_delivery。只发布完整核验结果，未确认步骤禁止重跑，缺依赖明确中断|
|TASK-085|SPEC-040 / SC-118|TEST-118|knowledge/processor/query_process/recovery/manager.py、knowledge/processor/query_process/recovery/store.py、knowledge/test/query/test_recovery_manager.py|test_recovery_effect。相同键重试只生效一次，不能覆盖更正和撤销|
|TASK-086|SPEC-040 / SC-119|TEST-119|knowledge/test/recovery/test_restart.py、docs/evaluations/phase-6-recovery.md、knowledge/test/query/test_recovery_manager.py|test_recovery_restart。原工具不再启动，已完成不改变结果，核查剩余任务与容量|
|TASK-087|SPEC-041 / SC-120|TEST-120|knowledge/test/query/recovery_preview.py、knowledge/test/query/test_recovery_api.py|test_recovery_stream。只返回所属任务的最新快照，重复读取不增加工具与写入|
|TASK-088|SPEC-041 / SC-121|TEST-121|knowledge/test/query/recovery_preview.py、knowledge/test/query/recovery_lab.html、knowledge/test/query/test_recovery_preview.py|test_recovery_page。展示原片和终态，模拟标识明确，无草稿和凭证，默认入口保持|

TASK-089 [SC-112 / TEST-112 至 SC-121 / TEST-121] 复核全量、故障矩阵、页面、链接、编号、Git 范围和严格校验。更新阶段验收、交接与导航，受托验收后同步并逐条核对。

## 判据与回退

硬门槛为越权结果、重复生效、取消后发布、无条件重跑、覆盖终态、检查点含业务原文均零。核验两个连接与独立进程，旧格式和迟到恢复必须拒绝。确认页只含合成资料，报告保留期和容量。真实时延、生产恢复与 MongoDB 待验证。

停止独立服务、移除当前进程的插件目录即可回到旧入口。隔离库不用于正式数据。实际许可、网络、外部部署和持久身份未评审时不得放量。

见任务文件的单项命令和阶段验收单。启动前先检查严格校验及编号。

## 启动决定

2026-12-27，Codex 按委托受托批准 v1.0 隔离开发。启动时 OpenSpec 严格校验 13/13、材料 4/4、实施 0/11，既有 102 组业务场景有测试说明，新增 10 组待实施。790 处本地路径有效，SPEC-038 至 041、SC/TEST-112 至 121、TASK-079 至 089 连续。补充测试模块与同名实现对应，插件集成测试在 knowledge/test/recovery/ 单独运行。仅启用独立临时目录中的 SQLite 插件。

TASK-087 的路由与集成断言单列 knowledge/test/query/test_recovery_api.py，TASK-088 的页面断言保留在 test_recovery_preview.py。SC-120 的命令同步替换。任务库里的合成结果只接受可信 DecisionService 产出，使用内容指纹检测意外损坏，持久图仍只有不透明标记。TASK-084 至 086 的插件组合测试可增补至 knowledge/test/recovery/test_restart.py，范围和门槛不变。

SC-112、113 增补 SQLite 损坏输入，范围限定 store.py 和 test_recovery_store.py。拒绝文本时钟、非整数租约和越界版本。SC-117 增加核验结果与任务绑定校验。冻结撤销断言不变。

### TASK-089 · 受托退回修复

独立复核观察到已拒绝的到期任务和租约可在时钟回拨后复活。补偿读取待办与实际写入之间也可能跨过任务到期线。2026-12-27 受托批准在 recovery/store.py、manager.py、checkpoint.py、test_recovery_manager.py、test_recovery_store.py 和 test_recovery_checkpoint.py 内补测修复 SC-112、113、115、118。以数据库已观察到的最大时间为准，拒绝不能撤销失效水位。跨库补偿在写入授权点复验，不承诺分布式原子提交。隔离预览不改公开接口。检查点测试用无时钟表的独立夹具，不能因此绕过实际宿主的时间水位。

SC-117、120 追加提交后确认丢失。仅在 manager.py、test_recovery_api.py 内按原租约与授权复核已提交的暂停或终态。无可核对状态不得假报成功。禁止重跑取证或覆盖取消。

提交确认的查询由同一受托范围内的 store.py 提供，复核 run、thread、scope、epoch 和目标状态。SC-112 追加水位表缺失、负数和额外行重开测试。保持匿名预览单进程边界。
