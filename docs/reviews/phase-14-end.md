# Phase 14 · 约束推理与确定性决策增强验收

**工程与本机页面受托验收通过。真实比较可复算，候选不通过采用门槛。** UTC 2026-12-29，Codex 按明确的 Phase 14 启动指令和[双节点委托](delegation-2026-12-27.md)代办，用户未亲测，无独立第三方审核。[启动与复审](phase-14-start.md) · [逐文件变更](../../openspec/changes/archive/2026-12-29-reason-over-manual-constraints/tasks.md) · [预定门槛](../../openspec/changes/archive/2026-12-29-reason-over-manual-constraints/design.md) · [结果及费用](../evaluations/phase-14-live.md)。

## 功能走查

[本机实验室](http://127.0.0.1:18786/)仅本机回环，预览自 UTC 2026-12-29 16:34 约 30 小时或进程停止前有效。[离线单文件](../../knowledge/evaluation/reports/phase14/index.html)无到期限制，脚本和样式带内容摘要，不发网络请求。合成边界演示调用已预计算的 Python 规则。实际模型数据在另外三个视图，不能联机提交自由文本。原[手册页](http://127.0.0.1:18781/front/chat.html)已恢复，使用默认策略，主动提问会实际调用模型。

| 操作 | 本次内置浏览器实见 |
|---|---|
| 10A 档从 31 秒改到 30 秒，切换反问，再改 45 秒 | 超时、符合时限、仍符合、超时 |
| 切 5A 和未指定 | 均无法确认，未将 10A 的上限跨档使用 |
| 所有型号、至少一种、手里这台 | 不能推广到全部、存在支持型号、无法确认 |
| 查看条件对照并切换筛选 | 5 个有退步的对照、3 个有改善的对照、8 对全通过，P10 的明确禁止可见 |
| 手册实测选择双商品、T04、第二轮、展开候选 | 4 道双商品，第一款初选有目标、复核为零，第二款保留 1 条，显示偏移和摘要 |
| 切换题型和验收页 | 限制 6、事实 8、缺证 4、澄清 2，候选有未通过 10 题，账本 120 个问答位置与 64 个条件位置 |

桌面 1280×720、窄屏 390×844 走查，四视图无整页横向溢出，明细表局部滚动，控制台无警告或错误。已复位视口，保留实验页。正式问答服务恢复后 HTTP 200，30 款、BGE、Mem0 与恢复目录就绪。未在浏览器创建真实对话或用户偏好。

## 范围与证据

PRD-001 B1、ADR-003、006、007、009、010、012、SPEC-154。工作树 codex/agentic-rag，基点 596291512。下表节点相对 knowledge/test/query/，均采用 test_constraint_ 前缀与 .py 后缀。按节点文件逐组运行 pytest。无新依赖、公共开关、迁移、提交、推送或外部发布。

| SC / TEST | TASK | 测试文件名中段与代表节点 | RED、GREEN 与结论 |
|---|---|---|---|
| 527 | 597 | values · test_exact_value | 精确数值、单位和开闭界先 24 失败、29 通过，修正后通过 |
| 528 | 598 | values · test_bound_target | 条件绑定先 26 失败、5 通过，畸形与限定追加 9 个失败后修正 |
| 529 | 599 | rules · test_action | 动作方向先 33 失败、11 通过，普通事实和问句立场分开 |
| 530 | 600 | rules · test_condition | 条件先 38 失败、6 通过，对抗再现 16 个失败，修复后数值和条件合计 216 通过 |
| 531 | 601 | review · test_rule_arbitration | 先 18 失败、15 通过，限制、初选反证和冲突保护通过 |
| 532 | 602 | agent · test_full_path | 图替身先 8 失败、5 通过，联合属性先 19 失败、9 通过。修复后为 290，追加既有保护 8 项。候选冻结前共 298 |
| 533 | 603 | cases · test_per_item_score、test_blind_judgment | 先 28 失败、5 通过，补历史原句及盲核验再现 28 个失败，最终 61 通过 |
| 534 | 604 | runner · test_cutoff、test_refuse_new_input | 预算和停派先 37 失败，指纹与入口再 16 失败。修正后 53 通过，付费前固定全部输入 |
| 535 | 605 | gate14 · test_action_gaps、test_bad_manifest | 判据先 72 失败，账本先 55 失败，再现 5 个停派核验缺口，2 项原有保护通过。修复后本组 134 通过 |
| 536 | 606 | page14 · test_decision_grid、test_distinct_missing_and_billing、test_recorded_results | 报告先 13 失败，发现字段重名后再现 1 个失败，修复并补独立实测锁定，15 通过 |

新代码、样本、测试路径见[任务清单](../../openspec/changes/archive/2026-12-29-reason-over-manual-constraints/tasks.md)。测试文件与历史重名的两项在创建前更名。报告目录新增协议、预检两份、两组各一套清单及逐行原件和只读页面。同步 README、docs 导航、评测、交接、启动单、验收单和 OpenSpec。旧 33 个业务与评测输入逐项校验，Phase 13、14 均能离线重建相同报告。

## 技术回归

Python 3.12 隔离环境、禁用 pytest 自动插件、自动读取配置和模型凭据，测试临时目录分开。根目录运行以下分组，计数有重叠。下列 PowerShell 操作只在隔离测试进程中运行。

```powershell
$cases = 'values rules review agent cases runner gate14 page14'.Split(' ') | ForEach-Object { "knowledge/test/query/test_constraint_$_.py" }
python -B -m pytest -p no:cacheprovider -q @cases
python -B -m knowledge.test.query.agent_acceptance
$entries = (Get-ChildItem knowledge/test/query/test_*launcher*.py).FullName
python -B -m pytest -p no:cacheprovider -q @entries
python -B -m knowledge.evaluation.bound_report
```

专项 561 通过。首次基础回归 13727 通过、2 失败。原因是模拟启动测试的临时空目录意外继承了首次真实评测后新增的原件登记，两例均独立复现 unsealed。只对临时目录配套临时空登记，保留真实启动校验，并增加现场原件独立锁定。定向复验 3 项通过。全量复验 13730 通过，LOCAL_CHECKS.passed 为 true，release 为 false。插件、恢复、观测等相关组 456 通过，10 个启动器 441 通过。已知 Starlette/AnyIO 和 langchain-community 弃用提示仍在。具体插件分组如下。

以原临时可选依赖 phase9、otel、sqlite 目录配置 PYTHONPATH 后，运行下列测试。

```powershell
$plugins = (Get-ChildItem knowledge/test/query/test_recovery*.py).FullName
python -B -m pytest -q -s -p no:cacheprovider @plugins knowledge/test/recovery knowledge/test/observability knowledge/test/query/test_agent_telemetry.py knowledge/test/query/test_agent_load.py knowledge/test/query/test_quality_gates.py knowledge/test/query/test_effect_delivery.py knowledge/test/query/test_checkpoint_expiry.py knowledge/test/query/test_store_expiry.py
```

## 效果与第二次审批

条件对照候选 8/16 对，低于 Phase 13 的 9/16 对。业务默认、Phase 13、候选各 24/40、30/40、20/40。候选两轮限制各 1/6，错误肯定为 0，20 次未完全通过复核。未满足每轮至少 18、限制全通过、双商品覆盖不降、无逐题退步和对照门槛。真实计量 425/425 完整，估算 0.045454044 美元，原片回查 116/116。保留冻结汇总中 unknown 同名字段的限制，报告由原始行重算题型并校验求和。结果见[实测说明](../evaluations/phase-14-live.md)。

**受托决定**　通过已约定的隔离工程、页面与实测交付，拒绝采用本候选。策略默认不变，生产开关关闭。按批准条件归档且保留原件。下一阶段按续授另行启动，优先修复过度拒答，禁止用原题重测替换首批分数。停止独立预览及候选调用即可回退。无用户数据待回滚。

## 归档复核

正式 [SPEC-154](../../openspec/specs/manual-constraint-decisions/spec.md) 与已批准增量正文一致。十组 SC/TASK/TEST 逐项对应，45 个相关链接可达，36 份本期文档和代码原件通过空白与凭据模式检查。OpenSpec 全量严格校验 123/123，累计 601/606。原有 TASK-065、528 至 531 未勾选。归档后状态含分支 1649 行，暂存区为空，git diff --check 通过。[接手位置](../STATUS.md)。
