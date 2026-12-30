# Phase 9 · 真实执行恢复与系统可靠性验收

2026-12-28 · [启动记录](phase-9-start.md) · [受托范围](delegation-2026-12-27.md) · [实现与实测](../evaluations/phase-9-recovery.md) · [变更](../../openspec/changes/archive/2026-12-28-recover-live-agent/design.md) · [任务](../../openspec/changes/archive/2026-12-28-recover-live-agent/tasks.md)

**本机单实例范围受托验收通过。生产准入仍关闭。** Codex 依据本次委托执行技术和页面验收，未记为用户亲测或第三方审查。工作树 codex/agentic-rag，基点 596291512d501ca633f84f9c3893fff30e5e7056，沿用初始未提交工作。未合并到原应用、迁移、提交或推送。

## 体验页

[打开智能手册问答](http://127.0.0.1:18781/front/chat.html)。服务在本机进程运行且虚拟机可用时提供 30 款商品。调用真实 DeepSeek，会发送问题、商品、所选偏好与相关手册原文，按实际请求计费。任务加密保留 30 分钟，长期记忆独立授权。请勿输入个人信息或密钥。

| 操作 | 已验收的页面结果 |
|---|---|
| 选「可恢复查询 · Agent」，勾选「规划后暂停，确认再检索」，选 HDMI 连接并提交 | 规划已保存。原标签刷新仍为暂停，继续后显示取证、复核及原文 |
| 取消暂停选项，选调节亮度，运行中刷新 | 自动接回任务并显示结果。常用商品和长期偏好面板恢复，不覆盖查询商品 |
| 暂停或运行中点「取消任务」 | 取消成功后不显示旧结果。已发模型请求不能撤销 |
| 切回「智能查询 · Agent」并提交 | 旧接口仍可独立查询，默认不持久化整轮问答 |

## 需求与证据

PRD-001 B1，ADR-002、008 至 012，SPEC-149。[专项测试](../../knowledge/test/recovery/test_live_runs.py)中的模型及检索边界用替身，其余使用真实图、SQLite 和本机子进程。真实网络结果单列。每行均按阶段范围通过。

| TASK / SC / TEST | 行为和主要证据 |
|---|---|
| 553 / 483 / 483 | test_capacity_owner_expiry。主体、容量、租约接管、旧持有者拒绝、取消、到期清理、任务库不出现样例明文 |
| 554 / 484 / 484 | test_checkpoint_graph、test_fail_closed、test_first_checkpoint_with_concurrent_reader、test_saver_setup_during_snapshot。三个可暂停边界、缺失、损坏、在途和首次并发读 |
| 555 / 485 / 485 | test_plan_and_retrieve。双商品一次规划，恢复后两路取证。目录发生变化时阻断 |
| 556 / 486 / 486 | test_live_verify。补查、缺证、归属丢失、快速路径、问候。已完成阶段没有重跑，模型预留有界 |
| 557 / 487 / 487 | test_effect_once、test_stale_pause、test_cancel_race、test_profile_expires_during_delivery、test_unavailable_preference_after_pause。确认丢失、版本变化、取消竞争、到期和偏好故障 |
| 558 / 488 / 488 | test_api、test_busy_cancel。匿名与授权两类入口、跨身份与跨源拒绝、只读订阅、重复派发、繁忙时取消 |
| 559 / 489 / 489 | test_health_no_private、test_store_fault_isolated。故障分类无正文，模拟编码和任务库异常，普通入口可用，无任务库时不开放新接口 |
| 560 / 490 / 490 | test_run_page、test_reload_preferences_after_busy。Node 执行真实页面脚本，拒绝断尾、乱序、串号和重复终态。另走查真实浏览器 |
| 561 / 491 / 491 | test_crash。三个隔离进程使用 os._exit，分别验证阶段接续、在途不重放和取消不可复活。另做真实重启、固定题、双库回查与 MongoDB 实验 |

## 失败、修正与原样复验

- 运行中刷新能接回答案，但两个偏好入口在工作槽繁忙时返回 429，记住选择仍禁用。浏览器复现后新增脚本测试，原断言得到 true 而期望 false。任务回到稳定状态再只读重取，保持选品及答案，原断言与浏览器复验通过。
- 任务在向量写入期间到期仍将版本 1 提到 2，暂停后偏好读取故障仍得到 completed。补充两个失败测试，在提交前后检查任务有效性，无法复核偏好就停止。原用例与写入竞争组通过。
- 初次基础回归 12380 通过、1 失败。旧预览探针固定五项依赖，加密包导致其阳性测试变阴性。恢复旧清单，另建 requirements-live.txt，原检查 27/27 通过，未放宽来源或版本检查。
- 存储故障注入发现任务领取占用事件循环。将阻塞的领取和派发失败收尾移到工作线程，返回无敏感信息的 503，故障按 storage 计数。未取得任务不启动模型。释放后普通和可恢复路径均可再查。
- 插件组一次 453 通过、1 失败。test_api[True] 在第一次暂停前进入失败态。隔离库为 DELETE 日志模式且无检查点表。原现场无异常堆栈，不能唯一归因。两项新测试在持有读取快照时分别于任务事务和 Saver.setup 复现 database is locked。启动时预置并核对 WAL，原断言恢复。用独立夹具参数化重复原入口 32/32，随后完整插件组通过。曾直接复用 pytest 收集对象导致夹具 KeyError，此次装配失败不计入产品结果。

## 验证方式与范围

按[离线说明](../engineering/agent-checks.md)使用独立 Python 3.12 环境，禁用自动插件、dotenv、外发追踪及外网模型。基础套件和插件组有重叠，以下数字不得相加。

~~~powershell
& $py -B -m knowledge.test.query.agent_acceptance
$env:RECOVERY_SQLITE_TEST = '1'
$env:PYTHONPATH = "$cryptoOverlay;$otelOverlay;$sqliteOverlay"
& $py -B -m pytest -p no:cacheprovider -q knowledge/test/recovery/test_live_runs.py
$cases = (Get-ChildItem knowledge/test/query/test_recovery*.py).FullName
$temp = Join-Path $env:TEMP ('rag-accept-'+[Guid]::NewGuid().ToString('N'))
& $py -B -m pytest -q -s -p no:cacheprovider --tb=short --show-capture=no --basetemp $temp @cases knowledge/test/recovery knowledge/test/observability knowledge/test/query/test_agent_telemetry.py knowledge/test/query/test_agent_load.py knowledge/test/query/test_quality_gates.py knowledge/test/query/test_effect_delivery.py knowledge/test/query/test_checkpoint_expiry.py knowledge/test/query/test_store_expiry.py
& $mongoPython -I -B -X utf8 knowledge/test/recovery/mongo_lab.py --mongod $mongod
~~~

基础回归两次通过 12381 项，最新一次 326.32 秒。专项 30/30，13.99 秒。插件组 456/456，65.92 秒，包含专项。两组完整套件各有 2 条上游弃用警告。插件组覆盖最终 WAL 修正。基础门禁为 release=false，holdout、semantic 均为空。真实开发题最终 3/3，原文 8/8，细节见[实测](../evaluations/phase-9-recovery.md)。临时 Mongo 实验完成并保持 release=false。未验证断电耐久、长时间高并发、主从切换、独立保留集或生产费用。

## 文件与回退

- 新增 recovery/live_store.py、recovery/live_graph.py、services/live_steps.py、services/live_runs.py、services/live_health.py、api/live_runs.py。恢复和记忆子目录位于 knowledge/processor/query_process，其余业务路径相对 knowledge。
- 调整 services/live_agent.py、agent/controller.py、memory/profile_memory.py、api/live_manual.py、front/live_manual.html 和根目录 start-deepseek-preview.ps1。新增 test/recovery/test_live_runs.py、test/recovery/requirements-live.txt、test/live_phase9_probe.py。新增诊断、独立清单和实测脚本均服务于现有 SC-489/491，未新增外部依赖服务或替换旧探针。
- 更新阶段启动与验收、评测、导航、交接与 OpenSpec。无业务文件移除。恢复功能需要的可选包放在隔离路径，无原虚拟环境升级。切回默认查询或按[回退说明](../evaluations/phase-9-recovery.md)关闭新入口。已有在途任务不能在回退后自动从头开始。

## 第二节点

Codex 依据用户委托通过以上本机范围，保留生产阻断，下一阶段独立立项。已同步 [SPEC-149](../../openspec/specs/live-run-recovery/spec.md) 并[归档](../../openspec/changes/archive/2026-12-28-recover-live-agent/proposal.md)。TASK-553 至 561 已完成。工作树状态含分支行 1472 行，原有未提交内容未清理。归档前后分别核对全部 118 项、9 个场景、任务、相对链接及正式条文。
