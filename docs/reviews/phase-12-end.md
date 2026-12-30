# Phase 12 · 语义决策与反证推理验收单

2026-12-29　[启动、冻结与故障复审](phase-12-start.md) · [本次委托](delegation-2026-12-27.md) · [变更设计](../../openspec/changes/archive/2026-12-29-verify-live-constraints/design.md) · [逐文件任务](../../openspec/changes/archive/2026-12-29-verify-live-constraints/tasks.md) · [效果和费用](../evaluations/phase-12-live.md)

**工程与页面受托验收通过。候选未通过采用门槛，保留原 Agent。** 用户明确进入 Phase 12，并已委托本次启动和验收。由 Codex 代验，不代表用户亲测或第三方独立评审。开发工作树 codex/agentic-rag，基点 596291512d501ca633f84f9c3893fff30e5e7056。开始时 git status --short --branch -uall 含分支行 1520 行，既有未提交和未跟踪内容保留。无提交、推送、生产切换、数据迁移或新依赖。

## 页面验收

[本机交互报告](http://127.0.0.1:18784/)约在北京时间 2026-12-29 16:00 启动，限本机回环，开放约 8 小时。退出后可直接使用[单文件报告](../../knowledge/evaluation/reports/phase12/index.html)。仅提供根页面，访问原始结果及其它路径返回 404。报告不请求网络或模型，不含直接引用的手册正文、调用原文、模型原始回复、凭据或用户对话。

[智能手册问答](http://127.0.0.1:18781/front/chat.html)仍走原入口，当前进程运行期间可用。加载 VMware 30 款商品目录、本机 BGE、Mem0 与 SQLite 恢复组件。普通真实问答按服务实际模型用量计费。语义候选仅在内部评测启用，页面没有候选切换开关。

| 内置浏览器操作 | 核实内容 |
|---|---|
| 旧题诊断，点击限制、改善、未通过、搜索 N12 | 分别 4、5、1 题。N12 三版同一原片，方向依次一致、不符、一致。N02 有故障和核验拒绝，未按成功记录 |
| 首批记录，切换两轮和 Q01 | 三组只有本地澄清成功。两轮同题发起顺序相反，分商品列出预期支持与限制。第二轮单独查缺证 4 题、故障 18 题 |
| 独立复验第一轮，筛选改善、展开同题配对和逐商品证据轨迹 | 两组对照各 7 个技术有效位置，均为 Q02、Q03 改善。Q02 同一原片在两条对照方向不符，在候选一致。Q07 目标句已发布但方向仍不符 |
| 独立复验第二轮 | 全部缺失。初版严格得分显示 0/20，补测修正为已记录 0/20、严格得分“未执行”。实测第二轮未执行筛出 20 题，故障和未通过各 0 题。第一轮未执行筛出 12 题，故障 2 题，Q09 因一版未执行和另一版故障而同时出现。判据与分母不变 |
| 清空、无匹配、裁判、窄屏 | 无匹配可清除筛选，正负控展开显示 18 项和条件错误。390 像素视口实测横向只滚动表格和列表，页面整体无横向溢出，已复位 |
| 单商品智能查询，提问“对比这两款的接口” | 正确提示在对比商品中选第二款。未打开长期记忆或保存选择。此步走本地澄清分支，不代表外部推理稳定 |

## 技术决定

三版旧题严格通过 5/10、6/10、9/10，原文回查 35/35，校准 18/18。新题首批有 108 次模型派发无计量，仅 12 个本地澄清成功。两次短探针恢复后只另做一次技术复验，26/120 个位置后触发停派，33/33 条发布引文回查一致。未采样处保留缺失。首批 48 个预设语义位置均不可评，短批未执行裁判。没有有效的双轮质量、时延和费用对比，禁止把故障耗时解释为加速。两个批次不补题、不混并、不挑选替换。

工程范围包含在服务不可用或计量缺失时严格阻断采用，验证方法与结果均保留。候选尚有否定提问下的限制漏判。保留 semantic=False、optimized=False 即回退，不改配置、索引、权限或历史路径。优先验证完整响应的可靠性，并为后续另行审批准备新的标注与商品来源。未启动下一阶段。

## 覆盖关系和文件

PRD-001 B1、ADR-003 至 012、SPEC-148 至 152。路径相对 knowledge。下表的场景号与测试号一一对应。旧功能的额外测试隔离使用原编号。

| TASK / SC / TEST | 实现与代表性测试 | 验收结果 |
|---|---|---|
| 576 / 506 / 506 | 新增 [services/live_constraints.py](../../knowledge/services/live_constraints.py) 和 [test_live_constraints.py](../../knowledge/test/query/test_live_constraints.py) 的 test_condition_direction | 明确限制、能力成立、普通步骤、条件不符和否定疑问分别处理 |
| 577 / 507 / 507 | 修改 services/live_agent.py、live_evidence.py，新增独立复核。test_review_blind、test_bad_reference | 复核不给初选极性，使用原调用位置，错行、跨槽和重复结果拒绝 |
| 578 / 508 / 508 | 同上。test_preserve_counterevidence、test_discovered_conflict、test_neutral_is_not_opposition、test_omitted、test_direction_invariants | 原反证、冲突、背景、截断、缺证、取消及引文重绑。单商品 1 至 3 行的 4368 种初选和复核组合逐一核对 |
| 579 / 509 / 509 | services/live_agent.py 与同组 test_bad_mode、test_http_and_profile、test_controls_unchanged | 非布尔和混合策略拒绝，旧版复核沿用原语义，偏好和 HTTP 不透传评测选项。恢复流程独立回归 |
| 580 / 510 / 510 | 新增 evaluation/constraint_judge.py、test/live_phase12_judge.py、[test_constraint_judge.py](../../knowledge/test/query/test_constraint_judge.py) | 原 12 个控制断言及 6 个条件控。test_anchor、test_untrusted_prefix、test_source_only、test_unevaluable、test_binding 核验来源、上下文、错位与回执 |
| 581 / 511 / 511 | 新增 evaluation/data/live_manual_v3.json、evaluation/constraint_benchmark.py 和 [test_constraint_benchmark.py](../../knowledge/test/query/test_constraint_benchmark.py) | test_holdout、test_v3_snapshot、test_split_exposure 校验题集、片号、归属及已用商品。冻结后没有根据新题调整候选 |
| 582 / 512 / 512 | 新增 test/live_phase12_probe.py，修改 test/live_phase10_probe.py 增加可选计分回调。test_three_way、test_failure_row、test_each_direction | 保留请求计量、三版轮换、逐商品方向和技术失败，实机回查 68 条引文。两个新题批次均不能用于完整效果对比 |
| 583 / 513 / 513 | 新增 evaluation/constraint_metrics.py、[test_constraint_metrics.py](../../knowledge/test/query/test_constraint_metrics.py) | test_integrity、test_trace_audit、test_round_floor、test_p95_and_cost、test_semantic_regression 等验证缺失、退步、费用与临界值。实测和复验均阻断 |
| 584 / 514 / 514 | 新增 evaluation/constraint_report.py、[test_constraint_report.py](../../knowledge/test/query/test_constraint_report.py)、[报告产物](../../knowledge/evaluation/reports/phase12/) | 固定输入、脱敏投影、配对、禁外联、时段价、缺失与页面一致性。按复审调整 test/query/test_bge_launcher.py 的测试隔离，不修改启动器 |
| 585 / 515 / 515 | 新增 test/live_phase12_health.py、[test_constraint_health.py](../../knowledge/test/query/test_constraint_health.py)，补充业务与裁判探针 | test_health_probe、test_recheck_guard、test_judge_replica_identity、test_judge_circuit、test_cli_destination 覆盖限时、跳转、异常、预算、错批次和重复停派。实机停派已发生 |

另新增本阶段启动、验收和实测文档、轻量 OpenSpec 变更，更新工程导航、评测索引与状态页。沿用既有 ADR。严格测试与真实测量采用不同进程和输入，统一在独立树完成。

## 测试先行和复验记录

- 旧方向复核先有 4 个失败，最小接入后 7 项通过。错行号、重复、冲突及反证先失败 15 项，背景和跨商品隔离再失败 2 项，修复后与旧策略合测 61 项通过。策略混用先失败 8 项，关联 194 项通过。
- 相邻前文和条件控制不足先失败 2 项，隐私和类型混淆再失败 10 项。校准联测 82 项通过。混合方向及顺序 2 项、派发计量 3 项、新样本与快照 2 项先分别复现。三组正控、数据完整性和判据错位等问题修复后，指标 80 项全部通过。裁判对实际引文、空证据、错误批次和旧协议先分别复现 6、7、1 项失败。
- 保护措施初期未停派，预期 2、3、4 个位置的测试都派发了 30 个。预检缺失仍可执行、余量不够也继续派发。补充错批次、替换路径和裁判停派后，57 项保护测试通过。短批核对中曾能替换清单和预检，封存后对照摘要、汇总和顺序均不可静默替换。
- 页面投影先暴露逐版时段价和同题配对缺失、预检和短批汇总未绑定。补足后页面实测又发现第二轮空值显示问题。原始判据未改。新增穷举仅作冻结后特征验证，4368 个组合中 3784 个结构不合法、584 个合法。它们是一个测试中的确定性输入，不计作新增业务题。
- 初次完整回归 12847 项通过、1 项失败。TEST-337 的 365 秒预热用例在 360 秒应超时却返回成功。原样单跑两例通过。模拟 359.75 秒时另一个线程请求 5 秒等待，发现全局 time.sleep 会推进夹具时钟到 365 秒。新增 TEST-318 隔离断言先观察到 0.01 秒污染，随后只给启动器注入独立时间对象，未改变旧超时、轮询、断言或业务代码。相同模拟现为 360 秒超时，7 项边界测试通过。首次失败的线程身份未知。
- 失败原因和重跑结果按阶段保留，未保存所有 RED 控制台全文。没有以测试套件通过替代真实质量结论。

## 运行与复算

Windows Python 3.12，关闭插件自动加载、隐式配置及遥测。以下 $py 是隔离解释器。插件组单独设置恢复、观测和 SQLite 隔离目录。各组有重叠，不相加。

~~~powershell
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = '1'
$env:PYTHON_DOTENV_DISABLED = '1'
$env:HF_HUB_OFFLINE = '1'
$env:RAGAS_DO_NOT_TRACK = 'true'
$env:DEEPSEEK_API_KEY = $null
& $py -B -m pytest -p no:cacheprovider -q knowledge/test/query/test_live_constraints.py knowledge/test/query/test_constraint_benchmark.py knowledge/test/query/test_constraint_judge.py knowledge/test/query/test_constraint_metrics.py knowledge/test/query/test_constraint_health.py knowledge/test/query/test_constraint_report.py
$launchers = (Get-ChildItem knowledge/test/query/test_*launcher*.py).FullName
& $py -B -m pytest -p no:cacheprovider -q @launchers
& $py -B -m knowledge.test.query.agent_acceptance
& $py -B -m knowledge.evaluation.constraint_report
~~~

以下为独立插件进程。Overlay 路径指向既有的本地隔离依赖。

~~~powershell
$env:RECOVERY_SQLITE_TEST = '1'
$env:PYTHONPATH = "$recoveryOverlay;$otelOverlay;$sqliteOverlay"
$cases = (Get-ChildItem knowledge/test/query/test_recovery*.py).FullName
& $py -B -m pytest -p no:cacheprovider -q -s @cases knowledge/test/recovery knowledge/test/observability knowledge/test/query/test_agent_telemetry.py knowledge/test/query/test_agent_load.py knowledge/test/query/test_quality_gates.py knowledge/test/query/test_effect_delivery.py knowledge/test/query/test_checkpoint_expiry.py knowledge/test/query/test_store_expiry.py
~~~

| 分组 | 结果 |
|---|---|
| Phase 12 专项 | 53、34、38、80、57、41，共 303 项通过，12.46 秒 |
| 十个启动器测试文件 | 441 项通过，9.78 秒 |
| 恢复、观测、并发及故障关联组 | 456 项通过，67.10 秒 |
| 完整基础回归 | 时钟隔离后 12870 项通过，页面修正后 12871 项通过，增补穷举后 12872 项全部通过，326.57 秒，退出码为 0。LOCAL_CHECKS passed=true，release=false，holdout 与 semantic 为空，实机结果独立核算 |
| 警告 | langchain-community 弃用，以及 Starlette 使用 AnyIO 旧别名。未引入依赖变更 |

## 第二节点

2026-12-29 由 Codex 按委托通过工程及页面验收，批准按 SPEC-152 归档上述十项工程工作。真实效果采用不通过，生产发布仍关闭。两次技术故障及残缺结果永久保留在本次记录中。恢复和各测试分组不作为新增生产能力的证明。未代签历史任务。

复核未调用业务评分器，另行从原始文件重建轮换表，确认首批 120 个位置、复验前缀 26 个位置。按已知 Token 数独立复算 311 次模型派发中的 193 次计量，已知时段价 0.040772922 美元。三组旧题、首批和复验的严格计数与页面投影一致。启动单中五个业务服务、原两版探针、计分、裁判及题集的冻结指纹均一致。受托复审后的实机探针、健康探针、裁判入口与离线报告生成器 SHA-256 前 16 位依次为 127d9f532810793a、b53530e4108ce0f8、195bcfc4732ed596、eb5e110660ebc94a。


## 归档复核

[正式 SPEC-152](../../openspec/specs/live-constraint-verification/spec.md) 已与[归档增量](../../openspec/changes/archive/2026-12-29-verify-live-constraints/specs/live-constraint-verification/spec.md)逐行核对。CLI 合并时折叠了 SC-515 前的空行，正式规格已按原文还原。归档前后 openspec validate --all --strict --no-interactive 均为 121/121。SC 和 TEST 506 至 515 一一对应，TASK-576 至 585 已完成。总数 580/585，TASK-065、528 至 531 保留。复核了[交接页](../STATUS.md)、链接、报告完整性以及本阶段产物的凭据模式和行尾空白。收尾时 git status --short --branch -uall 含分支行 1556 行，暂存区为空，基点未变。
