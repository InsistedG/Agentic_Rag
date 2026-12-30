# Phase 11 · Agent 决策质量与推理效率验收

2026-12-29　[启动与预登记](phase-11-start.md) · [本次委托](delegation-2026-12-27.md) · [设计](../../openspec/changes/archive/2026-12-29-tune-live-decisions/design.md) · [任务](../../openspec/changes/archive/2026-12-29-tune-live-decisions/tasks.md) · [实测与复算](../evaluations/phase-11-live.md)

**工程与页面通过受托验收。候选未通过采用门槛，保留现有 Agent。** Codex 按用户明确启动及本次委托代验，未记为用户亲测或第三方审核。分支 codex/agentic-rag，基点 596291512d501ca633f84f9c3893fff30e5e7056，初始状态含分支行共 1493 行。未提交、推送、迁移或发布。

## 页面走查

[本机报告](http://127.0.0.1:18783/)仅回环访问，本次启动后开放约 8 小时。服务退出后可打开[单文件离线报告](../../knowledge/evaluation/reports/phase11/index.html)。报告以合成题展示冻结结果，不连接模型。另有[真实手册页](http://127.0.0.1:18781/front/chat.html)，手册页查询可能产生模型费用，候选没有 HTTP 或页面开关。

| 内置浏览器操作 | 实际结果 |
|---|---|
| 报告首屏查看全部，先后点改善、退步、两版均未通过 | 20/20，之后分别显示 N02、N12、N04 和 N06 |
| 筛选限制条件，切换第二轮，展开 N12 | 显示 3 题。展开后可见参考答案、两版均调用 3 次、现有明确限制、候选普通事实，以及逐商品的阶段数据 |
| 切回第一轮、全部并回到页首 | 恢复 20/20，首屏展示两版结论、调用、P95 与输入量 |
| 原问答页以默认智能模式、单款选择尝试双款对比 | 目录 30 款，提示在对比商品中选中第二款。未启用偏好或保存选择 |

## 范围、路径与证据

PRD-001 B1，ADR-003 至 012，SPEC-148 至 151。文件相对 knowledge。下表列代表性测试函数，完整节点见对应测试文件。逐场景工程检查通过，业务效果另按门槛判定。

| TASK / SC / TEST | 文件及验证示例 | 核对结果 |
|---|---|---|
| 568 / 498 / 498 | 新增 evaluation/data/live_manual_v2.json、evaluation/decision_benchmark.py 和 [test_decision_benchmark.py](../../knowledge/test/query/test_decision_benchmark.py) 的 test_new_cohort、test_snapshot | 题集隔离、指纹固定，拒绝重复、数字片号、缺失归属及原文漂移。实机 14 款、22 个必要证据位置 |
| 569 / 499 / 499 | 修改 services/live_manual_service.py，新增 [test_live_focus.py](../../knowledge/test/query/test_live_focus.py) 的 test_late_chinese_and_budgets、test_mixed_exact_token 等 | 双款长文、短型号、正反例行、去重、过滤及预算通过，默认逻辑保留 |
| 570 / 500 / 500 | 新增 services/live_decisions.py，修改 services/live_agent.py 和 services/live_evidence.py。新增 [test_live_decisions.py](../../knowledge/test/query/test_live_decisions.py) 的 test_dual_batch、test_invalid_batch_no_replay、test_slot_cache、test_fallback | 替身首轮 4 → 3 次，跨槽、重复、缺槽及截断不重派。窗口单侧改变仅更新对应槽，预留不足先回退 |
| 571 / 501 / 501 | 上述服务与 live_manual_service.py。test_explicit_review、test_partial_kept_partial、test_conflict_and_cancel、test_replan_only_one_choice、test_personalized_isolation | 独立核验明确商品，部分保留不能升格。保留取消、冲突和安全停止。拒绝把评测参数带入偏好路径 |
| 572 / 502 / 502 | services/live_evidence.py、新增 test/live_phase11_probe.py，复用 test/live_phase10_probe.py 的只读查询。test_decision_trace、test_trace_loss、test_observer_isolation | 六个阶段逐商品回查，未发生阶段留空。观察器异常退出不改变业务判定。诊断和留出共回查 149 条引文 |
| 573 / 503 / 503 | 新增 evaluation/live_calibration.py、test/live_phase11_judge.py 和 [test_live_calibration.py](../../knowledge/test/query/test_live_calibration.py)。test_verdict_is_strict、test_faults、test_exhaustion 及 test_decision_benchmark.py 的 test_immutable_judge_input、test_masked_transport | 拒绝错批次、越界偏移、重复位置、错误输出与重定向。正负控 11/12，正确阻止推荐 |
| 574 / 504 / 504 | 新增 evaluation/decision_metrics.py 和 [test_decision_metrics.py](../../knowledge/test/query/test_decision_metrics.py)。test_plan_and_meter、test_per_repeat_regression、test_precise_p95_limit、test_judge_audit | 80 个位置和计量均完整。缺失、重复、越界、错误分类及裁判不一致阻止推荐。实测触发两项阻断 |
| 575 / 505 / 505 | 新增 [reports/phase11](../../knowledge/evaluation/reports/phase11/) 下两份清单、两份逐题记录、裁判、汇总及页面。test_decision_benchmark.py 的 test_frozen_report 和上述浏览器检查 | 绑定留出批次，复算汇总与页面投影一致，HTML 禁止外联。用户可自行筛选复核 |

新增本阶段启动、验收、实测文档、OpenSpec 变更与正式规格，更新导航、评测索引和交接。任务实际分文件细化了裁判、汇总和关联测试，Phase 10 探针只抽取共享只读语料读取。未移除既有模块、改主应用、换依赖、改历史报告或放宽门槛。

## TDD 与受托复审

- 新题最初无加载入口，用旧校验可复现 invalid_case 和快照错误。新增 V2 校验并复核旧数据。中文长手册初始关键限制入模 0/2，另有 F8 与 F80 的区分以及重复限制行挤掉普通行。调整无关行长度令夹具确实覆盖截断，保留原断言。选行专项 9 项通过。
- 初选曾实测替身 4 次而预期 3 次，补查同样未合批。实现合批和局部复用后该组 12 项通过。复核输入商品为空的两个失败由逐行注明归属修复。取消夹具改用实际接口的 Event。观察器起初预期两行得到零行，接入后覆盖正常、丢失和故障。
- RAGAS 默认类型转换和非零判定会放行非法值。先用 2、负数、布尔、字符串、错断言、引文越界、空参考和超预算复现，再加严格解析、位置校验、计量和中止。裁判入口曾允许同时替换清单和数据、跟随重定向，改为硬绑定本次批次和禁止跳转。离线汇总曾放过错配裁判，另有恰好 5% 边界误差，改用精确十进制比较。页面初次缺失，生成后逐项比对嵌入数据。
- **冻结后的隔离修正**。复审发现 Python 内部 personalized 的 agent_options 允许带入候选或观察器。先复现 3 个失败，再在偏好召回之前仅允许 progress 和 cancelled。live_manual_service.py 的 SHA-256 前 16 位从 600ef55b69288d94 变为 0c89241d35c9a2aa。该处不在无记忆实测调用链，未改变选行、初选、核验、标注或评分，未重跑留出。其余启动单内的 7 个文件指纹与冻结记录一致。实测结论属于冻结时版本，隔离修正以离线回归验证。
- Codex 复查业务入口、偏好隔离、数据完整性及文档，另行只读复算两轮顺序、阻断项和 330 次请求。独立复算与原汇总一致。未保留每次 RED 的完整控制台记录。

## 测试与环境

Windows 隔离 Python 3.12，关闭插件自动发现、隐式配置与遥测。基础组和专项使用同一套离线环境，插件组另开进程叠加恢复、观测和 SQLite 测试依赖。各组有重叠，不能相加。

| 测试范围 | 结果 |
|---|---|
| 专项五个文件 | 6 + 9 + 24 + 58 + 55，共 152 项通过，8.44 秒 |
| 查询基础组 agent_acceptance | 12,568 项通过，324.87 秒。LOCAL_CHECKS passed=true，release=false。基础组 holdout、semantic 为空，真实评测独立核算 |
| 恢复、观测、并发与故障关联组 | 456 项通过，58.33 秒。没有对真实用户或生产环境压测 |
| 警告与限制 | 三组各 2 条上游弃用警告，涉及 langchain-community 和 Starlette 引用 AnyIO 的旧别名。未发现测试失败或跳过。没有验证生产并发、跨设备身份或长期运行漂移 |

下列命令的 $py 指向隔离解释器，三个 Overlay 变量为原有插件隔离目录。基础和插件分进程执行。

~~~powershell
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = '1'
$env:PYTHON_DOTENV_DISABLED = '1'
$env:HF_HUB_OFFLINE = '1'
$env:RAGAS_DO_NOT_TRACK = 'true'
$env:DEEPSEEK_API_KEY = $null
& $py -B -m pytest -p no:cacheprovider -q --tb=short --show-capture=no knowledge/test/query/test_live_decisions.py knowledge/test/query/test_live_focus.py knowledge/test/query/test_live_calibration.py knowledge/test/query/test_decision_benchmark.py knowledge/test/query/test_decision_metrics.py
& $py -B -m knowledge.test.query.agent_acceptance
$env:RECOVERY_SQLITE_TEST = '1'
$env:PYTHONPATH = "$cryptoOverlay;$otelOverlay;$sqliteOverlay"
$cases = (Get-ChildItem knowledge/test/query/test_recovery*.py).FullName
$temp = Join-Path $env:TEMP ('phase11-plugins-'+[Guid]::NewGuid().ToString('N'))
& $py -B -m pytest -q -s -p no:cacheprovider --tb=short --show-capture=no --basetemp $temp @cases knowledge/test/recovery knowledge/test/observability knowledge/test/query/test_agent_telemetry.py knowledge/test/query/test_agent_load.py knowledge/test/query/test_quality_gates.py knowledge/test/query/test_effect_delivery.py knowledge/test/query/test_checkpoint_expiry.py knowledge/test/query/test_store_expiry.py
~~~

## 采用条件及第二节点

| 预登记条件 | 实际证据 | 判定 |
|---|---|---|
| 每轮通过至少 85%，总通过与双品不降，逐题零退步 | 每轮各 17/20，双品 10/16 → 12/16。N12 两轮退步 | 不通过 |
| 配对完整，无故障、超额、错归属和缺证断言 | 80/80 个位置完整，违规为零 | 通过 |
| 校准全对且两版各 8 个语义位置完整，候选支持次数不降 | 各支持 8/8，H03 正确断言被拒，校准 11/12 | 不通过 |
| 调用减少至少 5%，总输入与估算费用不增加，终态 P95 增幅不超过 5% | 分别减少 15.94%、11.97%、8.06%、16.91% | 通过 |

受托第二节点通过本机评测工程与页面，拒绝候选切换。[机器判定](../../knowledge/evaluation/reports/phase11/judge/summary.json)为 regression、judge_incomplete，recommend 与 release 均为 false。保持 optimized=False，无需数据回滚。三道限制题、H03 裁判误拒与上阶段 H07 偶发故障仍需跟进。下一轮须使用独立新题。本次未改历史未决任务，也未启动下一阶段。

## 归档复核

已同步 [SPEC-151](../../openspec/specs/live-decision-quality/spec.md)，归档为 [2026-12-29-tune-live-decisions](../../openspec/changes/archive/2026-12-29-tune-live-decisions/proposal.md)，并更新[交接页](../STATUS.md)。归档前后分别运行 openspec validate --all --strict --no-interactive，均为 120/120。增量与正式 Requirement 正文一致。8 项任务和 8 个场景的测试编号均已反查。仓库累计 570/575，TASK-065、528 至 531 保留未决。交接时 git status --short --branch -uall 含分支行共 1520 行，包含历史未提交工作。阶段文档与导航新增区共 45 处相对链接可达。两页均返回 HTTP 200，报告响应与离线文件字节一致。
