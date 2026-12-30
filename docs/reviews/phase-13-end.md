# Phase 13 · 模型服务与决策质量验收

**2026-12-29 · 工程和页面受托验收通过。真实评测完成，候选未通过采用门槛，保留默认 Agent。**

Codex 依用户本阶段启动指令、[受托双节点](delegation-2026-12-27.md)及后续真实集成授权复查、修复和代验。此次没有用户亲测或独立第三方评审。[启动 v1 及两次复审](phase-13-start.md) · [任务映射](../../openspec/changes/archive/2026-12-29-harden-live-inference/tasks.md) · [预登记门槛](../../openspec/changes/archive/2026-12-29-harden-live-inference/design.md) · [实测、预算和离线复核](../evaluations/phase-13-live.md)。

**最终结论**　用户告知额度恢复后，按原协议完成 120/120 个真实问答位置。默认、Phase 12、Phase 13 各通过 26/40、34/40、36/40。内测候选 `scoped` 两轮均漏判 R02、R03，其中 R03 相对 Phase 12 退步。条件对照未过，校准有一条超时，缺独立新商品外验。三版可按本次问答样本比较，禁止据此切换默认或发布。详见下方[实测附录](#额度恢复后的实测附录)和[完整配对结果](../evaluations/phase-13-live.md)。

初验时首次预检遇到 HTTP 402，未收到计量，所有业务批次尚未开始。保留以下初验现场和归档记录。不能将首次拒绝解释为上一阶段全部故障的根因。

## 页面交付与首次工程验收

[验收页](http://127.0.0.1:18785/)只在本机展示已封存快照，预览进程从启动起最多运行约 30 小时。进程结束可直接打开[单文件报告](../../knowledge/evaluation/reports/phase13/index.html)，切换视图、筛选和搜索均不联网。单独的[手册问答](http://127.0.0.1:18781/front/chat.html)在服务进程运行时可访问。该页现已复验。主动发送真实问题会调用模型，可能产生费用，预览服务关闭后链接失效。

| 初验时的受托操作 | 额度恢复前的内置浏览器实见 |
|---|---|
| 首页切换全部、限制、常规、缺证和澄清，输入无匹配词再清空 | 20、6、8、4、2 题。无匹配时显示空状态，清空筛选恢复。缺证题与澄清提示分开 |
| 搜索 R01、466677542607937301 和预标片语 | 均能只定位这一题。两款商品的目标片号逐字保留，分别显示支持和受限，预标依据与模型结论分开 |
| 查看请求记录 | 09:29:09 UTC、402、609 ms，费用未知。开发、条件、校准、问答、裁判均未执行。本机 8 次回环单列 |
| 条件对照切换 C03、C07、C11 | 操作改变导致方向不同，否定反问仍为同一限制，原文冲突维持冲突。两版均显示待验证 |
| 决策评测展开门槛 | 每版 0/40，尚缺 120 个业务位置，未展示假正确率或省费结论。可见样本和外验限制 |
| 390 像素视口、页面复位、控制台 | 四视图实际内容宽 375，页面滚动宽同为 375。桌面也无整页横向溢出。测试后已复位。报告及手册页面未观察到控制台错误或告警 |
| 手册页默认智能查询，只选一款，输入“比较两款的接口” | 显示请选中第二款商品。长期记忆保持关闭，未记住选择。此步为本地澄清，未申请外部推理 |

## 逐项检查

PRD-001 B1、ADR-003 至 012、SPEC-153。各文件以 knowledge/ 为根。表内前列依次为任务、场景和测试编号。新增独立评测文件和候选，改动已存在的模型调用、服务构造和候选入口，不移除历史文件。

| TASK / SC / TEST | 实际文件与代表性测试 | 验收证据 |
|---|---|---|
| 586 / 516 / 516 | 新增 [live_transport.py](../../knowledge/services/live_transport.py)，调整 [live_manual.py](../../knowledge/api/live_manual.py) 及 [model.py](../../knowledge/processor/query_process/agent/model.py)。test_absolute_heartbeat、test_sdk_cancel_during_read | 14 秒与更短时限取小，取消关流，256 KiB 上限、固定地址、单发。独立 [live_phase13_loopback.py](../../knowledge/test/live_phase13_loopback.py) 验证真实 TCP |
| 587 / 517 / 517 | 同上，[test_live_transport.py](../../knowledge/test/query/test_live_transport.py) 的 test_status、test_errors、test_envelope、test_clock_resolution | 逐笔阶段和回执，未知费用不补零，不记录正文。高精度时钟捕获短连接 |
| 588 / 518 / 518 | 同上，test_breaker_and_recovery、test_half_open_and_late_success、test_no_trip、test_lifespan_shutdown | 连续服务失败两次或认证、额度、限流立即触发 30 秒保护，半开单请求，迟到响应不提前解锁。实例退出关池 |
| 589 / 519 / 519 | 新增 [live_scope.py](../../knowledge/services/live_scope.py) 和 [test_live_scope.py](../../knowledge/test/query/test_live_scope.py) | 替身经实际图验证反问、其他操作、能力与事实、条件不明、反证与冲突。真实模型仍有方向误判，见 R02、R03 |
| 590 / 520 / 520 | 调整 [live_agent.py](../../knowledge/services/live_agent.py)。test_mixed_targets、test_protected_strategy、test_no_public_switch | 双商品各自判定，限制不被反向改写。拒绝混搭，问答接口、恢复及偏好不透传 |
| 591 / 521 / 521 | 新增 [inference_run.py](../../knowledge/evaluation/inference_run.py)、[inference_pins.py](../../knowledge/evaluation/inference_pins.py)、[live_phase13_probe.py](../../knowledge/test/live_phase13_probe.py) 和 [test_inference_run.py](../../knowledge/test/query/test_inference_run.py) | 短、长、条件负载全过才放行。每次预留、冷却、最多两次恢复和现场停派。尾部快照、指纹、各笔费用、顺序和输出占用均核验 |
| 592 / 522 / 522 | 新增 [inference_judge.py](../../knowledge/evaluation/inference_judge.py)、[控制集](../../knowledge/evaluation/data/live_controls_v1.json) 和 [test_inference_judge.py](../../knowledge/test/query/test_inference_judge.py) | 固定标签回放 48 个位置。缺证不发裁判，错位、伪造片段、工具失败、错误编号均拒绝。真实条件 10/12 对，校准 11/12 有效且正确 |
| 593 / 523 / 523 | 新增 [inference_cases.py](../../knowledge/evaluation/inference_cases.py)、[新事实集](../../knowledge/evaluation/data/live_manual_v4.json) 和 [test_inference_cases.py](../../knowledge/test/query/test_inference_cases.py) | 历史暴露、近重复、归属、顺序及同槽相反方向核对。120 个位置先在隔离环境验证，随后对真实手册完成双轮 |
| 594 / 524 / 524 | 新增 [inference_metrics.py](../../knowledge/evaluation/inference_metrics.py)、[test_inference_metrics.py](../../knowledge/test/query/test_inference_metrics.py) 和[实测原件](../../knowledge/evaluation/reports/phase13/) | 校验各笔用量、同价及分时费用、完整性、逐题差异和不推荐门槛。整套离线正控也不得自动切换 |
| 595 / 525 / 525 | 新增 [inference_report.py](../../knowledge/evaluation/inference_report.py)、[模板](../../knowledge/evaluation/inference_view.html)、[交互脚本](../../knowledge/evaluation/inference_view.js)、[test_inference_report.py](../../knowledge/test/query/test_inference_report.py) 及文档 | 单文件、CSP、输入摘要、未知状态、反篡改测试和浏览器代验。导航与交接同步 |
| 596 / 526 / 526 | 新增 [live_phase13_retrieval.py](../../knowledge/test/live_phase13_retrieval.py) 和 [test_inference_retrieval.py](../../knowledge/test/query/test_inference_retrieval.py)。调整只读构造 | 加载本机 BGE 与 VMware 手册，未构造付费客户端。18 个目标均可见，2 个本地澄清。归属错误、缺证、离线故障独立验证 |

## 严格 TDD 与回归

初版按场景分别观察失败。持续心跳超过总时限、错误分类和缺回执、冷却和连接生命周期均先失败。初次传输复现为 9 失败 1 通过，计量 32 失败，熔断关池 9 失败。原反问和正问同样被拒，混合两款另有 2 项失败。预算、陈旧预检、异常余额值、评测方向、缺证冒充通过、空分母、门槛和页面分别复现后修正。未删旧断言或历史数据。

真实回环暴露 Windows 短请求计时可能为 0，改用 perf_counter 后复验。v1.2 对尾部手册变化、复读失败、清单删项和错误嵌套先见 4 项失败。离线验证又发现伪预检、跨批复用、错序计量、末行完成但批次异常、UTC 时段错位。裁判入口另有 3 项未拦截，统一用登记的原件和相同的账本检查。保留每个首批原件。附加合成全链路覆盖 120 个问答、48 个条件、12 个校准、48 个评分位置，校验调度、分母和展示逻辑，绝不写入正式结果目录。

Python 3.12.8，独立离线环境。以下为等效 PowerShell 命令，`$py` 为隔离解释器，插件覆盖目录只供最后一组。凭据隔离、禁止联网下载与遥测，临时目录按组独立。

~~~powershell
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD='1'
$env:PYTHON_DOTENV_DISABLED='1'
$env:HF_HUB_OFFLINE='1'
$env:DEEPSEEK_API_KEY=$null
$suite='live_transport live_scope inference_run inference_cases inference_retrieval inference_judge inference_metrics inference_report'.Split(' ') | ForEach-Object { "knowledge/test/query/test_$_.py" }
& $py -B -m pytest -p no:cacheprovider -q --tb=short --show-capture=no @suite
$launchers=(Get-ChildItem knowledge/test/query/test_*launcher*.py).FullName
& $py -B -m pytest -p no:cacheprovider -q @launchers
& $py -B -m knowledge.test.query.agent_acceptance
& $py -B -m knowledge.test.live_phase13_loopback --loopback-only
& $py -B -m knowledge.evaluation.inference_report
node --check knowledge/evaluation/inference_view.js
$env:RECOVERY_SQLITE_TEST='1'
$env:PYTHONPATH="$recoveryOverlay;$otelOverlay;$sqliteOverlay"
$cases=(Get-ChildItem knowledge/test/query/test_recovery*.py).FullName
& $py -B -m pytest -q -s -p no:cacheprovider --tb=short --show-capture=no @cases knowledge/test/recovery knowledge/test/observability knowledge/test/query/test_agent_telemetry.py knowledge/test/query/test_agent_load.py knowledge/test/query/test_quality_gates.py knowledge/test/query/test_effect_delivery.py knowledge/test/query/test_checkpoint_expiry.py knowledge/test/query/test_store_expiry.py
~~~

| 分组 | 结果 |
|---|---|
| 八个专项文件 | 传输 53、条件 43、运行 52、题集 24、取证 6、裁判 55、判据 35、报告 29，共 297 项通过，45.14 秒 |
| 十个启动器文件 | 441 通过，10.30 秒 |
| 完整基础 | 首轮 13132 通过，工程归档时 13167 通过，最终 13169 通过，373.65 秒。LOCAL_CHECKS 通过，release=false，holdout、semantic 为空 |
| 恢复、观测、并发、故障插件组 | 456 通过，最后一次 56.37 秒。各组存在重叠，不相加 |
| 警告和边界 | langchain-community 弃用、Starlette 使用 AnyIO 旧别名。未调整依赖。未验证多实例共享熔断、生产发布或真实模型持续可用性 |

## 第二节点与回退

2026-12-29，Codex 按委托通过 TASK-586 至 596 的工程和页面验收，同意仅就工程同步规格。真实评测随额度恢复完成，候选采用仍被阻断。未代签历史 TASK-065、528 至 531。没有启动新阶段、修改生产开关、迁移数据、清库、提交或推送。交接见 [STATUS](../STATUS.md)。

回退候选时保留公开默认并禁用内部 `scoped` 参数。若推理保护本身引入兼容问题，停止独立服务并仅撤回独立客户端构造、模型派发检查和绑定，恢复上一版独立服务，再跑同组回归。不得删除首批原件或清理用户在独立工作树中的历史变更。无数据库回滚。单机冷却可能阻止已恢复的请求，客户端中止也不能推断上游未计费。

## 工程归档时的复核

[正式规格](../../openspec/specs/live-inference-reliability/spec.md)与[归档增量](../../openspec/changes/archive/2026-12-29-harden-live-inference/specs/live-inference-reliability/spec.md)从 Requirement 标题起逐行相同。归档前后 `openspec validate --all --strict --no-interactive` 均为 122/122。TASK-586 至 596 对应 SC/TEST-516 至 526。全库任务 591/596，编号连续且唯一。保留原有两项活动变更和五项待办。

复核本阶段相关链接、行尾空白与凭据模式，独立重算真实取证位置、排名、计时和全部冻结指纹。HTML 离线重新生成的 SHA-256 为 `5651d9ac393cf9278ea144955b7f3485980296bebc2e92fb7d8a6f4238bf5c4f`，对应本次首条预检拒绝时的快照。独立开发工作树 codex/agentic-rag，HEAD 596291512d501ca633f84f9c3893fff30e5e7056，首次归档时 `git status --short --branch -uall` 含分支行 1593 行，暂存区为空。保留历史工作，无提交和推送。

## 额度恢复后的实测附录

以上初验操作和首次离线快照对应 09:29 UTC 的拒绝及工程验收。用户随后告知账户恢复，11:47 UTC 只读状态为真，按预登记方案继续先前未执行的评测。原有协议、业务逻辑、校准集、样本、阈值与全部初次记录均保留。开发诊断及条件对照分别用 002、003 通过，均未发生额外重试。004 长资料有回包但答案不符。005 在收到 HTTP 200 响应头后仍未收到完整正文，14 秒中止，无回执。这两组只做了短题和长题，均未创建校准目录或派出评分。

006 恢复后首次完成 12 个校准位置，C06+ 正文超时，11 个可判且正确，按 12 个全对的既定门槛仍未通过。007 在正式问答前短题超时。开发诊断的 25 条发布引文在真实目录中按归属、起止和摘要单独回查一致。在只读授权范围内复核评测器输出，不重新打分或重新请求旧评测。

按已通过的 SC-525 补充实测后的页面复审。新增的信息限于已揭晓诊断、校准状态、逐商品证据路径以及技术中断与未派位置的区别。仅调整冻结清单以外的报告模板、投影和报告测试，使用原始记录，业务实现、协议、提问顺序和评分保持不变。

### 完成正式批次

008 在短题响应头后正文超时，仍未启动正式问答。009 通过，12:14:14 至 12:23:33 完成[首次问答](../../knowledge/evaluation/reports/phase13/facts/manifest.json)。三版两轮均按预登记轮换。120 个位置包括 12 个本地澄清，365 次模型调用均有完整计量。技术、工具、来源和预算异常均为零。另按原目录逐条回查 111 条引文，归属、截取边界和摘要均相符。对其中 100 条命中目标片语的引文，85 条方向与预标相符。

010 在长资料定位中有完整回包但答案错误，未派出裁判。011 通过后，12:31:10 至 12:32:08 完成[参考陈述核验](../../knowledge/evaluation/reports/phase13/judge/manifest.json)。48 个位置有 45 次实际调用，3 个无证据位置按规则记 0。校准要求 12/12，实得 11/12，因此裁判得分仅作诊断。全部预检与五个批次共派发 557 次，552 次有用量，已知部分估算 0.055460880 美元，1 次 402 与 4 次正文超时费用未知。未补跑或删除任何已测位置。独立复算调度、终态、P95、费用和两轮配对结果一致。

### 最终页面与回归复核

| 复验操作 | 浏览器实见 |
|---|---|
| 打开报告首页及「决策评测」 | 已执行 120/120，回执 552/557。三版通过 26/40、34/40、36/40，P50、P95、输入和同价费用与离线统计一致 |
| 打开 R03 第 1 轮 Phase 13 引文 | 重排、归属、可见、选中、核验、发布均命中目标。原片 `466677542607933417` 的 11–46 标为支持，两轮 Phase 12 为受限且通过，Phase 13 均未通过 |
| 打开 C02、C07、已揭晓题和校准明细 | C02A、C07B 从受限误判为支持。Q07 三版均漏判，D07 仅新候选通过。C06+ 显示正文超时，计作技术异常 |
| 窄屏与控制台 | 390 像素视口下展开诊断，内容宽和滚动宽均为 375，已复位。报告和问答未见控制台错误或警告 |
| 默认智能查询，华为显示器 B3-241H，单商品，预置 HDMI 连接 | 长期记忆未开启，未保存选择。看到识别、规划、融合重排和条件核对，11.4 秒后显示 3 条带出处的原文，涵盖接线、HDMI 接口与输入源。原片为 `466677542607933983`、`466677542607933980`、`466677542607933986`。召回 16 片，核对通过 11 片，补查 0 轮，调用 3 次，4093 Token |

最后一项独立占用页面核实预算，连评测共 560/1900 次。页面只显示总 Token，未追加估价。此项验证用户入口和默认 Agent，未对外提供实验候选。手册原文保留原始标点和表格转写痕迹。

SC-525 的两次报告补测均先记录失败，再修正展示并回归。`test_actual_diagnostic_projection` 锁定无正式业务时仍能区分 Q07 与 D07、校准异常和条件退步。`test_complete_real_snapshot_and_drilldown` 锁定三版实测、R02/R03 逐题下钻、五项阻断和费用分母。仅变更报告展示及其测试，未修改冻结的 33 项。八个专项最终 297 项通过，完整基础 13169 项通过，只有上列两项既有依赖警告。基础验收的 holdout 和 semantic 字段为空，本次独立评测另有原始清单。

### 最终受托决定

保留本阶段工程验收和归档。正式问答数据支持同目录配对比较。Phase 13 的两轮通过数、双商品覆盖和合计资源指标达标，限制 4/6、R03 退步、条件对照 10/12 对且有退步、校准超时及缺少新商品外验分别构成阻断。P95 相对默认降低 18.23%，P50 增加 6.93%，第二轮同价费用高于默认。不能据本次结果承诺全面提速、持续节省、生产可用率或跨商品泛化。继续使用默认 Agent，`recommend=false`、`release=false`。建议在后续独立设计中区分「问句是否成立」与「操作是否允许」，纳入量词、适用型号、单位和边界值验证。本次未实施后续方案。

最终[单文件报告](../../knowledge/evaluation/reports/phase13/index.html)离线复算 SHA-256 为 `f618adf6b71f4922e27e29d1b440d91d4e9890add8f07aff2532200492c1c63f`。最终 OpenSpec 严格校验 122/122，正式规格和归档增量一致。独立树 codex/agentic-rag，HEAD 保持 596291512d501ca633f84f9c3893fff30e5e7056，`git status --short --branch -uall` 含分支行 1613 行，包含大量先前变更，暂存区为空。未提交、推送或启动下一阶段。
