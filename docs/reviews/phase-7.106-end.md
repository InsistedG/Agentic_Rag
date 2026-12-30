# Phase 7.106 · 手册页 Mem0 长期商品偏好验收

2026-12-28 · [启动范围](phase-7.106-start.md) · [受托审核依据](delegation-2026-12-27.md) · [完整复验记录](../evaluations/phase-7.106-memory.md)

**受托通过独立手册页的显式商品偏好。** 用户本次指定接入最新 Mem0。Codex 执行技术验证与浏览器操作，未记为用户亲测。分支 codex/agentic-rag，工作树基点 596291512d501ca633f84f9c3893fff30e5e7056。保留此前未提交工作。不迁移旧记忆、不改默认查询、不向远端提交或发布。

## 打开页面

[本机手册页](http://127.0.0.1:18781/front/chat.html)在本次前台进程运行期间可用，30 款真实商品。可选 B3-241H 与 B3-211H，点击「记住选择」，刷新后查看两款型号。改为「只查一款」并点「更新选择」，再刷新只恢复一款。点「忘记」后再刷新不再沿用偏好。查询会调用付费模型，记忆动作不调用。已清除验收用商品选择。

## 对照与证据

PRD-001 B1、ADR-008、009、010、012、SPEC-146。生命周期只比较当前选择、归属、版本和撤销状态。手册规划、问答提示及排序保持 Phase 7.105 基线。用一题真实集成检查记忆恢复后的目标与引文，不从一题推断语义质量改善。

| 任务 | 实际交付 | 验收依据 |
|---|---|---|
| TASK-536 · SC-468 / TEST-468 | 新增 [DeviceMemory](../../knowledge/processor/query_process/memory/device_memory.py) 和[专项](../../knowledge/test/query/test_mem0_device_preferences.py) | test_lifecycle、test_concurrent_save、test_expiry_and_rollback、test_revoke_before_cleanup、test_lost_write_confirmation。并发同版本只有一次写入，授权目录以外的数据不采用，旧版撤销后清理重试不误删新版 |
| TASK-537 · SC-469 / TEST-469 | 新增 [Mem0 适配器](../../knowledge/processor/query_process/memory/mem0_devices.py)、[插件清单](../../knowledge/test/memory/requirements.txt)、[进程探测](../../knowledge/test/memory/mem0_devices_probe.py) | test_mem0_owner_verification、test_mem0_never_receives_query_model。真实 SDK 四进程保存、更正、遗忘与重开。另核对真实 SDK 精确到期、时钟回拨与目录下架。文件探测只检查合成明文 |
| TASK-538 · SC-470 / TEST-470 | 修改[服务](../../knowledge/api/live_manual.py)、[前端](../../knowledge/front/live_manual.html)和[启动器](../../start-deepseek-preview.ps1) | test_server_issued_profile_only、test_browser_reopen、test_unavailable_keeps_query_path、test_query_never_writes、test_forget_keeps_question_and_current_selection。双 Cookie 实测、浏览器刷新和整个服务重启后恢复、真实 HDMI 问答及更正遗忘均通过 |
| TASK-539 · SC-468 至 SC-470 | 新增本记录和[实测说明](../evaluations/phase-7.106-memory.md)，同步[导航](../README.md)、[交接](../STATUS.md)、[评测入口](../evaluations/README.md)和[上阶段启动说明](../evaluations/phase-7.105-live.md) | 联合专项、组合回归、插件组、OpenSpec 严格校验和本次编号检查。相关范围有重叠，分别计数 |

## 缺陷复现和回归

- 新增测试曾与原文件重名，导致 7 个测试模块加载失败。恢复既有内容，将新测试移入独立文件。此收集错误不计为业务 RED。修复后基础组 12237 通过。
- test_server_issued_profile_only 对伪造凭据期望 403，初值 200。补签名和有效期检查，原断言、篡改、过期与服务重开通过。
- test_mem0_never_receives_query_model 发现 SDK 初始化参数里持有真实问答客户端。已去除该参数，增加误触发推断即拒绝的本地模型，并复跑真实 SDK。未观察到记忆写入需要模型请求。
- test_forget_keeps_question_and_current_selection 直接执行页面脚本，初次得到空串，预期草稿仍在。去掉遗忘时清空表单的处理后通过，并在真实页面复验。
- 按[离线环境与插件组](../engineering/agent-checks.md)执行 `python -B -m pytest -q -p no:cacheprovider knowledge/test/query/test_mem0_device_preferences.py knowledge/test/query/test_live_manual.py`，66 通过。最终 `python -B -m knowledge.test.query.agent_acceptance` 12241 通过，307.11 秒，七组必检均通过，release=false，holdout、semantic 为空。插件组 426 通过，52.59 秒。两组均有原有的 langchain-community、AnyIO 弃用提示。旧模型环境有四项原有依赖冲突，未在本次升级无关包。
- OpenSpec 2.4.1 规划材料 4/4，归档前严格校验 115/115，本次编号无冲突。批准同步 [SPEC-146](../../openspec/specs/manual-device-memory/spec.md) 与[归档任务](../../openspec/changes/archive/2026-12-28-remember-manual-devices/tasks.md)。

归档后再次执行 OpenSpec 严格校验，115/115 通过。正式规格与归档的需求正文及三个场景逐字一致。本次关联的 36 个本地链接可达，8 个源码、依赖及测试文件检查通过，git diff --check 无错误，暂存区为空。

## 限制和回退

本阶段只适用于受信任本机的浏览器商品偏好。主机账户能接触本地文件。无登录身份，不提供跨设备同步或对话自动画像。服务启用时仅主动保存写入选择，过期清理由记忆请求触发，文件检索未命中不能证明物理擦除。回退用 `-NoMemory` 启动，保留问答及原有存储，不迁移、不清库。生产准入继续关闭。Phase 4 的 TASK-065 与 Phase 7.104 的 TASK-528 至 531 保留原状态。
