# Phase 15 · 手册复核误拒修复与独立条件对照验收

**受托验收通过工程、首次实测与本机页面，候选未获采用。** 2026-12-29 UTC。按[委托](delegation-2026-12-27.md)及后续真实模型授权办理两次独立审核。用户未亲测，非第三方审核。[启动和冻结](phase-15-start.md) · [任务](../../openspec/changes/archive/2026-12-29-reduce-manual-overrefusal/tasks.md) · [预设判据](../../openspec/changes/archive/2026-12-29-reduce-manual-overrefusal/design.md) · [实测和费用](../evaluations/phase-15-live.md)。

## 功能验收

[本机报告](http://127.0.0.1:18787/) 只绑定回环地址，服务从 17:46 UTC 起最多约 30 小时，进程或电脑关闭后可直接打开[离线单文件](../../knowledge/evaluation/reports/phase15/index.html)。合成原句，真实 DeepSeek Flash。只比较已选原句的复核，不访问真实用户、VMware、BGE 或长记忆。无网络脚本和在线操作入口。

| 操作 | 观察与核对 |
|---|---|
| 总览点击查看 K20B，切换到问法 A | B 预期未知，候选误判支持，旧版均正确。切换 A 时提示同对另一问未命中当前过滤 |
| 三版逐一切换 9 种筛选，切换六类及下一对 | 正确 43、32、43 问，非正确 5、16、5 问。每类 4 对 8 问，空结果有重置入口，K22B 桌面模式证据不足 |
| 点击 Phase 15 K12 色块、全部 5 问、费用与摘要 | 定位短按问题，显示原句、模型与规则，147 条回执、费用和登记摘要一致 |

内置浏览器桌面内容宽 1265、手机覆盖设置 390×844，三视图无页面横向溢出，手机题目列表内部横滑。控制台未见错误和警告，已恢复视口。预览文件和最终文件逐字节相同，SHA-256 `ffc812179cb8808db4467e05580b8b5aff04782ac43e97b376d2fa30871931df`。Phase 14 和 15 报告离线重建一致。

## 技术证据

PRD-001 B1，已接受 ADR-003、006、007、009、010、012，SPEC-155。[逐文件表](../../openspec/changes/archive/2026-12-29-reduce-manual-overrefusal/tasks.md)以 knowledge/ 为根，下面的测试路径均为 `test/query/test_clause_<中段>.py`。按原断言复验，保留旧版。新行为均局限于新增内部模块，未删除原文件。只调整 README、docs 导航和交接，补充本阶段规格、审批、评测与原件。

| SC / TEST | TASK | 中段与代表测试 | 初始差异、修复与复核 |
|---|---|---|---|
| 537 | 607 | policy · test_fact_request | 先 77 失败、48 通过，区分事实和带立场操作后 125 通过 |
| 538 | 608 | limits · test_duration_role | 先 57 失败、58 通过。复审区分配对、可连接与同时连接，补 2 项同动作检查。另有 6 个范围错误，修后与意图共 261 通过 |
| 539 | 609 | policy · test_scope_family | 量词先 39 失败、67 通过，合计 367 通过。旧开发题交叉检查再现 7 失败、7 通过，合计 381 通过 |
| 540 | 610 | review · test_reconcile | 初始 35 失败、24 通过。前提检查追加 15 失败、19 通过。修后累计 474 通过 |
| 541 | 611 | agent · test_real_graph | 先 11 失败、7 通过，修后 18 通过。真实编排模拟外部服务，验证分槽、取消、冲突、反证及非法标签。交叉检查 6 失败、74 通过，按键身份 4 失败、3 通过，修复后冻结前累计 579 |
| 542 | 612 | cases · test_same_inputs_no_answers_and_deterministic_replay | 原对照 16 对、无三版逐问轮换和可复算票据，4 项核验失败。按冻结样本实现后 51 通过 |
| 543 | 613 | runner · test_fifth_preflight_refused_before_send | 原执行器 4 失败、6 通过。预算、重入和预检收紧。按真实 SDK 的 max_completion_tokens 校验 128/1024，模拟连续 402 会触发熔断，另用错误结构单测预算并单测熔断。有效答案缺回执 3 次误作业务结果，修后 49 通过 |
| 544 | 614 | metrics · test_invalid_records_even_if_reregistered | 原评分器对三版均返回空，先复现再补对照、费用、时序和审计重放。另复现超时仍保留结论 1 项，修后 98 通过 |
| 545 | 615 | report · test_scope_and_controls | 旧页缺本期视图，先失败。三视图、转义、白名单和不覆盖原件共 19 通过，另做浏览器验收 |

离线历史开发规则回放 154 组，152 同。两处保守差异见启动单。冻结前复查移除了对其他模块内部导入符号的多余依赖，终态未改旧程序、旧题、主 Agent 入口、配置、账单与原始语料。明确不将发布复核器的结构验证等同于语义安全保证。

## 复验命令

独立工作树 codex/agentic-rag，HEAD 596291512d501ca633f84f9c3893fff30e5e7056。测试使用隔离 Python 3.12，停用外部插件自动加载、dotenv 和远程追踪，移除进程模型凭据。真实运行另在本机原有环境按首批授权执行。下列各组有交叠，不累计为不同用例。

```powershell
$cases = (Get-ChildItem knowledge/test/query/test_clause_*.py).FullName
python -B -m pytest -p no:cacheprovider -q --tb=short --show-capture=no @cases
python -B -m knowledge.test.query.agent_acceptance
$launchers = (Get-ChildItem knowledge/test/query/test_*launcher*.py).FullName
python -B -m pytest -p no:cacheprovider -q --tb=short --show-capture=no @launchers
```

专项 796 通过。基础 14526 通过，348.79 秒，LOCAL_CHECKS 通过。release 为 false，holdout、semantic 为空，保留 langchain-community 和 Starlette 依赖弃用提示。启动器 10 文件 441 通过。恢复、可观测性及相关插件 456 通过，设置 RECOVERY_SQLITE_TEST=1。

以原临时可选依赖 phase9、otel、sqlite 目录配置 PYTHONPATH 后，运行下列测试。

```powershell
$plugins = (Get-ChildItem knowledge/test/query/test_recovery*.py).FullName
python -B -m pytest -q -s -p no:cacheprovider @plugins knowledge/test/recovery knowledge/test/observability knowledge/test/query/test_agent_telemetry.py knowledge/test/query/test_agent_load.py knowledge/test/query/test_quality_gates.py knowledge/test/query/test_effect_delivery.py knowledge/test/query/test_checkpoint_expiry.py knowledge/test/query/test_store_expiry.py
```

## 第二次审批

**Codex 受托决定**　工程与页面验收通过，保留首批对照和负面结果。Phase 15 正确 43/48，整对 19/24，误拒从 Phase 14 的 15 降到 4，错误肯定 1，输入 91.88%，同价成本 133.58%。未达到采用要求，拒绝切换。调用 147/147 有回执，估算 0.006515916 美元。主链路、其他候选和生产关闭状态不变。停止独立调用和预览即可回退，无持久化业务数据变化，无新增核心依赖、提交、推送或发布。后续单独复审属性充分性、精确换算和动作分句，使用新题或注明已见的开发回放。

## 归档复核

正式 [SPEC-155](../../openspec/specs/manual-clause-review/spec.md) 与增量正文一致。[项目交接](../STATUS.md)已更新。9 项全部勾选，615 个任务编号连续唯一，610 项完成，TASK-065 与 528 至 531 沿用既有状态。严格 OpenSpec 124/124。本期 32 份文件的空白和凭据模式检查通过，44 个相关链接可达。git diff --check 通过，工作树状态含分支 1681 行，暂存为空。
