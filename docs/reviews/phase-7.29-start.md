# Phase 7.29 · 单轮服务的可信手册版本绑定

[委托](delegation-2026-12-27.md) · [PRD-001](../prd/PRD-001-agentic-rag-product-assistant.md) · [提案](../../openspec/changes/archive/2026-12-27-bind-trusted-manual-editions/proposal.md) · [设计](../../openspec/changes/archive/2026-12-27-bind-trusted-manual-editions/design.md) · [增量](../../openspec/changes/archive/2026-12-27-bind-trusted-manual-editions/specs/trusted-manual-editions/spec.md) · [任务](../../openspec/changes/archive/2026-12-27-bind-trusted-manual-editions/tasks.md)

2026-12-27，codex/agentic-rag 5962915 既有工作树，保留原有差异。7.28 在未指定版本时已排除另版原片。现有 grade 支持版本映射，单轮宿主、排序和来源核验尚不能统一使用。只有带版手册的商品会缺证。PRD-001 要求 B1 核实适用版本。

ADR-002、ADR-005、ADR-006、ADR-007、ADR-010、ADR-012 已接受。只允许可信单轮服务在构造时按目录型号绑定手册版本，运行内冻结。截断、评分、补查和引用反查须使用同一版本与快照。缺少所需版本不能改用其他资料。保持未配置行为，禁止客户端、规划器或手册自行切换版本。

基线为 7.28 的 4996 项和扩展 426 项。仅单轮 Agent 服务端 Python 装配增加可选参数，绑定的是手册发布版本，不能替代用户对设备硬件版本的确认。不开放任意版本输入，不选择最新版，不读取生产数据，不切换默认入口或默认演示目录，不改多轮记忆与持久化格式。撤销参数并重建隔离服务即返回 7.28 默认语义。

|任务|规格和验证|实现与验证文件|通过条件|
|---|---|---|---|
|TASK-237|SPEC-073 / SC-241 / TEST-241|knowledge/services/agent_query_service.py、knowledge/processor/query_process/agent/tools.py、knowledge/test/query/test_manual_binding.py|只收 None 或原生字典。键严格匹配目录，值为 1 至 128 位 ASCII 字母数字及 _ . : - ，无空白。非法配置提前拒绝，不回显。每次运行使用与外部可变输入隔离的只读副本，旧配置仍可用。|
|TASK-238|SPEC-073 / SC-242 / TEST-242|knowledge/processor/query_process/agent/{graph,controller,service,origins}.py、knowledge/test/query/test_manual_binding_flow.py|仅符合当前型号绑定、快照和归属的命中进入排名与评分。补查不能改变版本。可选来源反查使用相同映射，未绑定的设备仍只采信无版本资料。|
|TASK-239|SPEC-073 / SC-243 / TEST-243|knowledge/test/query/test_manual_binding_delivery.py、docs/evaluations/phase-7.29-comparison.md、docs/engineering/agent-checks.md|A1 精确取回各自绑定版，默认只取无版本。缺所需版时缺证，不错引、不泄露内部标签。客户端传入其他版本不得改变结论。页面和默认入口契约不变。|

TASK-240。按[离线检查](../engineering/agent-checks.md)逐组先观察预期失败，再原样复跑并检查既有回归。独立 SQLite 与观测插件组不得跳过。按同一数据和原有门槛复核，不修改样本、断言或发布开关。

使用可选关键字 manual_versions，不改 HTTP、Intent、计划或目录的公开字段。不在原有目录、任务和日志中持久化。每轮只传入服务端指定的只读版本映射。

只传入服务端冻结的映射。默认仍排除非空版本。当前版的反证和完整性冲突不被忽略，未授权版本不能用来支持、反驳或显示来源。

固定单槽 A1 查询，A1 手册三条依次为无版本、edition-1、edition-2。分别绑定两个版本、一个不存在的版本、默认无绑定、绑定版只存在于异快照共 5 组。两种模式各 5/5，保留开关与引用。补两品局部证据或并发隔离。对照 7.28 的未绑定行为，预先说明无版本选项，仅验证合成覆盖，不宣称线上提升。

## 启动决定

2026-12-27，Codex 依据本次委托批准上述本机隔离范围。OpenSpec 严格 42/42，新增三个场景尚无实现。接口为 AgentQueryService(..., manual_versions=None)，按服务端目录检查后复制，ToolRun(..., manual_versions=None) 再冻结为只读 manual_versions 属性。引用仅对已核验原片反查，不对外增加版本字段。旧实例继续使用无绑定模式。

## 并行实例与无快照复审

SC-241 补充内部调用的快照校验。单轮服务已要求合法快照，独立 ToolRun 在显式绑定版本时也必须有可标识的快照，防止无快照的影子排序混入版本绑定决策。无版本影子图不变。SC-243 对两个版本与默认实例追加并行交错测试，固定在进入 AgentGraph 时汇合，核对每一项实际交付。Codex 受托批准在上述测试和运行对象范围补充。

## SC-140 与 SC-242 的兼容性核对

同一原片号在不同版本有不同内容属于可区分的来源。另一版本自身同一快照、同一版本及同一原片号却有不同正文，属于来源完整性失败。原 SC-140 明确要求停用相应目标，受托保留该保护。SC-242 约束的是事实判定和对外引用，不能以另版内容支持或反驳。增加两条保守退出特征测试，不更改原判据。
