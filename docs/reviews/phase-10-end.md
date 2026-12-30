# Phase 10 · 真实效果评测与性能优化验收

2026-12-28　[启动依据](phase-10-start.md) · [受托流程](delegation-2026-12-27.md) · [方案](../../openspec/changes/archive/2026-12-28-measure-live-agent/design.md) · [任务](../../openspec/changes/archive/2026-12-28-measure-live-agent/tasks.md) · [实测及限制](../evaluations/phase-10-live.md)

**评测工程和本机页面受托验收通过，性能候选未通过采用门槛。** Codex 依本次用户明确委托执行审核和验收。未记录为用户亲测、独立人工盲标或第三方评审。保留当前智能问答，生产开关关闭。工作树 codex/agentic-rag，基点 596291512d501ca633f84f9c3893fff30e5e7056。未提交、推送、迁移、发布或修改主应用。

## 页面验收

[本机评测页](http://127.0.0.1:18782/)本次启动后开放八小时，仅回环地址根路径提供单份 HTML。进程退出或超时后使用[离线文件](../../knowledge/evaluation/reports/phase10/index.html)。静态报告内嵌此次冻结的合成题、参考答案和指标，筛选不派发模型请求。可继续使用[原手册问答](http://127.0.0.1:18781/front/chat.html)，真实提问按模型用量计费。

| 走查步骤 | 观察到的结果 |
|---|---|
| 选择退步，展开 H04 | 仅 H04，关键原片 2/2，候选复核未通过，11.23 秒 |
| 分别筛选有变化、改善、有故障 | 3、2、1 题。最后一项只有 H07 |
| 组合有故障与单商品，再解除筛选 | 显示 0/20 提示。四类各 8、6、4、2 题，恢复 20/20 |
| 原问答新标签选择默认模式，输入合成问候 | 目录 30 款，智能查询仍默认，直接回复。长期记忆未开启，没有保存选择 |

内置浏览器实测，报告恢复全部题目。原问答走查使用已在运行的预览进程，没有重启它，也不以该页面证明新代码已热加载。真实三组调用由新进程加载当前服务对象。候选不增加页面开关或 HTTP 参数。

## 按场景验收

PRD-001 B1，ADR-006 至 012，SPEC-043、044、148、149，增量 SPEC-150。下表的测试函数均在[本阶段离线专项](../../knowledge/test/query/test_live_benchmark.py)。每行工程检查均通过，业务采用判断另列。

| TASK / SC / TEST | 测试和文件 | 证据 |
|---|---|---|
| 562 / 492 / 492 | test_freeze、test_index_change。evaluation/data/live_manual_v1.json、evaluation/live_benchmark.py | 旧输入规范化对比。拒绝重复题、开发商品重合、数字片号和原片漂移。实机确认 190 个原片键 |
| 563 / 493 / 493 | test_sources、test_unknown、test_safe_error_category。evaluation/live_benchmark.py、test/live_phase10_probe.py | 逐字、偏移、极性、主体和故障。两批共 117/117 引文回查。H07 首次故障保留，原因未定 |
| 564 / 494 / 494 | test_order_metrics、test_failed_probe、test_meter_reconciliation。上述评测模块与探针 | 6 种顺序，留出 60/60，开发 9/9。189 次留出业务请求有计费记录，含失败组的两次。零调用与无回执区分 |
| 565 / 495 / 495 | test_compact_payload。processor/query_process/agent/model.py、services/live_agent.py | 替身核对语法空白外内容相同，内部空白保留，预算预留相同，拒绝非布尔开关。真实输入降低 10.20%，候选单独保留 |
| 566 / 496 / 496 | test_semantic_scope、test_bound_reports、test_judge_limits、test_attribution_control、test_judge_receipt_required。evaluation/live_semantic.py、test/live_phase10_probe.py | 仅还原已核对的预登记引文，拒绝调包和溢出。RAGAS 主评 24/24，附加诊断 8/8，总裁判请求 53/96 |
| 567 / 497 / 497 | test_pair_gate、test_invalid_measurements、test_actual_report_replay、test_read_only_report。evaluation/live_benchmark.py、evaluation/reports/phase10 | 配对缺失拒绝，失败和退化不被平均，页面数据与已冻结逐题记录、主评、诊断一致。离线重算保持两个阻断项 |

## 事前门槛和结果

| 采用条件 | 实测 | 判定 |
|---|---|---|
| 严格通过至少 85%，无逐题退步 | 18/20，改善 H05、H11，退步 H04 | 退步阻断 |
| 全组无故障、无错误归属或缺证题断言、调用不越界 | 原文 H07 失败，调用未超上限。没有错归属或缺证题断言。两版 Agent 各 0 次执行失败 | 对照故障阻断 |
| 语义三项全覆盖，每项均值退化不超过 0.03 | 各 4/4，无明显退化。两版忠实度主评均 0.125 | 相对指标通过，绝对质量未获证实 |
| 输入至少降 5%，终态 P95 增幅不超过 10% | 降 10.20%，P95 增 3.88% | 数值通过，未证明尾延迟改善 |

[机器判定](../../knowledge/evaluation/reports/phase10/judge/summary.json)为 incomplete_or_error、regression，recommend 和 release 均为 false。留出组只运行一轮。追加的商品归属诊断在同一裁判次数上限内进行，只读取原留出引文，没有重新生成业务答案、改题、改分或改变采用条件。

## TDD 和验证

- 实施时按 SC-492 至 497 拆分样本、查源、计量、序列化、语义和门槛。单独保留本次复核中的可重现失败，未另存每一次初期 RED 的完整控制台输出。实机指标不作为确定性替身测试的预期值。
- 审查阶段先在原门槛上注入时延空值、非数、负数、首进度倒置、用量缺失、次数越界、无穷费用和类型混淆等。11 个测试失败，包含裁判账单尚未参与推荐的情形。增加计量校验和裁判回执复核，连同原配对与冻结回放 13 项通过。
- 对异常分类、缓存计数、预留次数和价格注入再现 6 项失败。改为固定故障类型和回执交叉核对，专项 34 项恢复。未保存异常原文，未推断首批错误类别。新增报告时先验字段投影和禁止外联，首次没有报告，生成后 35 项通过。统一提取非峰值价格函数，未改已生成数据。
- 新增 35 项均在隔离 Python 3.12.8 运行。主套件先通过 12,400 项，完成上述加固与页面后 12,416 项，292.66 秒，LOCAL_CHECKS passed=true，release=false。基础门禁中的 holdout 和 semantic 仍为空，本次独立实测单独审计。关联插件组 456 项，60.21 秒，含恢复、故障、并发、隔离、观测和质量门槛，在最后的评测专用加固前通过。两组各 2 条上游弃用警告，计数不可相加。静态报告和账单复算子集 3/3。
- 服务侧真实集成使用本地 BGE、VMware 和 DeepSeek，裁判使用 RAGAS 0.4.3。只读复核原片和图谱归属，未修改存储。没有生产流量、真实用户问题或真实并发压力实验。实际调用和可复验口径见[实测报告](../evaluations/phase-10-live.md)。

按[离线检查说明](../engineering/agent-checks.md)准备既有隔离解释器，禁用 dotenv、外发追踪和自动插件。先在无插件覆盖环境运行基础套件，再在带插件环境运行扩展组。

~~~powershell
& $py -B -m pytest -p no:cacheprovider -q knowledge/test/query/test_live_benchmark.py
& $py -B -m knowledge.test.query.agent_acceptance
$env:RECOVERY_SQLITE_TEST = '1'
$env:PYTHONPATH = "$cryptoOverlay;$otelOverlay;$sqliteOverlay"
$cases = (Get-ChildItem knowledge/test/query/test_recovery*.py).FullName
$temp = Join-Path $env:TEMP ('rag-accept-'+[Guid]::NewGuid().ToString('N'))
& $py -B -m pytest -q -s -p no:cacheprovider --tb=short --show-capture=no --basetemp $temp @cases knowledge/test/recovery knowledge/test/observability knowledge/test/query/test_agent_telemetry.py knowledge/test/query/test_agent_load.py knowledge/test/query/test_quality_gates.py knowledge/test/query/test_effect_delivery.py knowledge/test/query/test_checkpoint_expiry.py knowledge/test/query/test_store_expiry.py
~~~

## 文件、偏差和回退

业务目录均相对 knowledge。新增上述题集、评测模块、专项、探针和 evaluation/reports/phase10 下的两组清单与逐题数据、裁判分数、诊断、汇总和离线 HTML。仅调整 agent/model.py 和 services/live_agent.py 的内部调用。额外的单页报告属于 TASK-567 的评测产物，未增加业务路由。新增启动、验收、实测记录与 OpenSpec 变更，更新交接和导航。未移除业务文件、升级原环境或替换旧评测。

默认关闭紧凑输入，维持原服务。回退无需删库、清理配置、恢复索引或改写运行数据。本次新增数据已揭晓，下次升级需换独立留出题。生产验证另行立项。

## 第二节点

Codex 依据用户启动指令和受托范围通过本地评测工程验收，否决本轮候选切换。未开启后续阶段或调整历史未决任务。

已同步 [SPEC-150](../../openspec/specs/live-agent-evaluation/spec.md) 并[归档](../../openspec/changes/archive/2026-12-28-measure-live-agent/proposal.md)。归档前后各 119 项严格检查通过。工具在归档时另提示 Why 段少于 50 字，不影响归档，原提案保留。归档后正式与增量 Requirement 正文一致，逐项核对六个场景、任务与测试编号，44 处相关相对链接均可达。初始工作树含分支行 1472 行，归档后 1493 行。历史 TASK-065、528 至 531 不在验收范围。
