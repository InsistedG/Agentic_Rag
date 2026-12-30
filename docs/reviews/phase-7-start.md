# Phase 7 · 安全观测与候选组合评测 启动单

2026-12-27，codex/agentic-rag 基点 5962915 加前序未提交差异。依据[本次委托](delegation-2026-12-27.md)单独代审。

[PRD-001](../prd/PRD-001-agentic-rag-product-assistant.md) B1，ADR-001、ADR-005、ADR-007、ADR-008、ADR-010、ADR-011、ADR-012 为已接受原则。

[提案](../../openspec/changes/archive/2026-12-27-evaluate-agent-candidates/proposal.md) · [设计](../../openspec/changes/archive/2026-12-27-evaluate-agent-candidates/design.md) · [规格](../../openspec/changes/archive/2026-12-27-evaluate-agent-candidates/specs/agent-evaluation/spec.md) · [任务](../../openspec/changes/archive/2026-12-27-evaluate-agent-candidates/tasks.md)

## 受托审议 v1.0

基础 1178 项及 SQLite 插件组合 183 项通过，Phase 4 独立页仍受策略限制。不存在经双人独立核定、去重分组、商品快照映射与封存的 B1 至 B3 保留集。以下只验收本地工程能力，发布闸门固定关闭。原 25 道混合题及三套开发样本指纹延续前序冻结。

固定路径与候选没有统一的观测与回归门槛。已有决策、路由和记忆题存在重叠，超时和采样也会扭曲分母。需要区分开发验证与准入结论。

为候选决策图增加默认关闭的安全观测。以冻结合成目录对照补查预算，核对每题动作、证据、调用和耗时，合并记忆、故障与系统验证。独立判定本地回归与真实质量门槛。

不得修改已冻结输入、路由、召回与排序算法或业务默认图，不采集问题、正文、原始标识、凭据、模型输入与异常明细。不发送请求到模型、遥测后端或生产服务。未批准部署、推送、数据迁移和默认启用。

## 实施与验收

观测、ID 评分与开发组基准可独立进行。先冻结与核对现状，后接入、测量、联合复验。仅导出合成汇总和逐题编号，无新业务页面。沿用已开放的独立多轮和恢复页检查默认关闭后的功能。已拒绝的页面保持待验。

|任务|规格及场景|验证|涉及文件|验收条件|
|---|---|---|---|---|
|TASK-090|SPEC-042 / SC-122|TEST-122|knowledge/processor/query_process/agent/telemetry.py、knowledge/test/query/test_agent_telemetry.py|test_telemetry_policy。仅采集受限结构化字段且故障隔离，无全局配置改动|
|TASK-091|SPEC-042 / SC-123|TEST-123|knowledge/processor/query_process/agent/service.py、knowledge/processor/query_process/agent/graph.py、knowledge/processor/query_process/agent/tools.py、knowledge/processor/query_process/agent/telemetry.py、knowledge/test/query/test_agent_telemetry.py、knowledge/test/query/agent_samples.py|test_telemetry_flow。同运行父子关系可核对，开启和关闭的结论、原片和调用相同|
|TASK-092|SPEC-042 / SC-124|TEST-124|knowledge/processor/query_process/agent/telemetry.py、knowledge/test/observability/test_otel.py、knowledge/test/observability/requirements.txt、knowledge/test/query/test_agent_telemetry.py|test_telemetry_export。独立 Provider 只导出安全字段，无后端依赖，异常不外传|
|TASK-093|SPEC-043 / SC-125|TEST-125|knowledge/evaluation/agent_benchmark.py、knowledge/test/query/test_agent_benchmark.py|test_benchmark_freeze。去重口径透明，原始样本不变，开发集不能冒充保留集|
|TASK-094|SPEC-043 / SC-126|TEST-126|knowledge/evaluation/agent_benchmark.py、docs/evaluations/phase-7-ablation.md、knowledge/test/query/test_agent_benchmark.py|test_benchmark_pairs。逐题保留分组、动作、出处、调用、补查和延迟，失败不得剔除|
|TASK-095|SPEC-043 / SC-127|TEST-127|knowledge/evaluation/agent_id_metrics.py、knowledge/test/observability/test_ragas.py、knowledge/test/query/test_agent_id_metrics.py|test_agent_id_metrics。无损字符串，固定分母和空值分列，真实 RAGAS ID 评分与语义验证分开|
|TASK-096|SPEC-044 / SC-128|TEST-128|knowledge/processor/query_process/base.py、knowledge/processor/query_process/retrieval/executor.py、knowledge/processor/query_process/agent/tools.py、knowledge/evaluation/agent_load.py、docs/evaluations/phase-7-system.md、knowledge/test/query/test_agent_load.py|test_agent_load。同一负载下统计终态、进度、正文分位、吞吐、调用和失败量|
|TASK-097|SPEC-044 / SC-129|TEST-129|knowledge/evaluation/quality_gates.py、knowledge/test/query/test_quality_gates.py|test_quality_gate。不漏失败，按硬条件拒绝，真实证据缺失时不得放量|
|TASK-098|SPEC-044 / SC-130|TEST-130|knowledge/evaluation/quality_gates.py、knowledge/test/query/agent_acceptance.py、docs/engineering/agent-checks.md、docs/evaluations/phase-7-summary.md、knowledge/test/query/test_quality_gates.py|test_quality_combined。分组复验和限制可追溯，默认入口兼容，未验证指标保持缺失|

TASK-099 [SC-122 / TEST-122 至 SC-130 / TEST-130] 复核全量、故障矩阵、页面、链接、编号、Git 范围和严格校验。更新阶段验收、交接与导航，受托验收后同步并逐条核对。

## 判据与回退

硬门槛为观测导致业务变化、敏感事件、越权、无依据肯定、伪造原片、重复生效、取消后发布和超过原上限均零。全部 36 个配对位置留痕，最终 12 项动作符合原标签，8 项 B1 不退化，调用上限每题 12，预期故障不能标为成功答案。记忆五组各 45 轮按原规则通过。系统负载 1 与 4 并发各至少 12 次，每组有预期故障，报告 p50、p95 和吞吐，不设置生产时延结论。真实保留集、外部观测与语义效果缺项均保持未验。

不注入观测器，关闭插件进程即可恢复前序行为。仅本地评测和回归检查，不依赖遥测服务。发现判定或来源回退、导出敏感信息即停用相应组件。

基础数据目录 knowledge/evaluation/data。复用[评测规则](../evaluations/evaluation-metrics.md)、[分组要求](../evaluations/benchmark-design.md)与[性能协议](../evaluations/performance-benchmark.md)。

## 受托决定

2026-12-27 Codex 按本次委托批准本地 v1.0。13 份既有规格和活动变更与本提案一起严格校验 14/14，材料 4/4，实施前 0/10，849 处链接有效，SPEC-042 至 044、SC/TEST-122 至 130、TASK-090 至 099 连续。仅授权合成数据和临时插件，完整生产效果门槛保留未验。内部接口采用 DecisionService(..., telemetry=...)，不注入时保持原行为。程序报告只保留合成样例代号、有限枚举和计数，禁止持久化查询正文。测试数据和既有约束不变。

## 受托补审 v1.1 · TASK-096

四并发关闭观测的首轮出现 71 次尝试、57 次向量与 13 次 HyDE 实际检索，未达到串行 72 次。先用 SC-128 四组各四项的屏障与执行回执核对原因。若证实为 12 个共享槽位瞬时饱和，仅允许候选子任务与其模型调用在调用线程内等待最多 100 ms，沿用原绝对截止时间，超时和取消须在真正调用前复核。保留 Phase 1 默认图与 Phase 2 固定四路的即时拒绝，不变更池大小、拒绝路径、业务算法和尝试总数。持续满载仍拒绝，不重试，不另建队列。对照 SC-052 至 054，并测释放、超时、取消和统计。可撤销候选等待参数回退。依据本次委托批准该可逆修复，硬门槛不变。

## 受托补审 v1.2 · 故障复核

SC-123 使用现有 progressive 目录另测补查第二轮。批准仅在 knowledge/test/query/agent_samples.py 的合成规划替身接受校验前提供的 allowed 清单，核对阶段工具、调用上限、答案与开关观测等价。SC-126 实测移除编码、重排次数和篡改停止原因未被识别。批准补充冻结夹具的真实调用与停止原因核对，SC-129 再独立复核整批。对照题集和门槛不变。替身重规划实验单列，不合并进配对分母，异常则撤回对应替身能力。

## 受托补审 v1.3 · SC-130 验收执行器

同意 TASK-098 的离线验收命令只收集 knowledge/test/query。以本次 pytest 运行真实回执检查默认入口、32 个路由位置、配对、记忆、恢复、负载和观测，任何测试失败、跨组缺项、跳过或重复均阻断本地结论。插件组另跑，发布不开放。命令退出即恢复原测试方式，未在业务入口注册钩子。SC-124 独立 Provider 同时纳入进程属性截断与全局关闭的注入复验。

## 受托补审 v1.4 · 硬门槛退回

04:06，专项复核发现异议因标点丢失、显示字段混入假引用、旧标签覆盖清空后会话、三位数刷新率页面拒绝和租约中断后按钮消失。原测试通过未覆盖这些边界。按本次委托退回相应能力，增加 SPEC-045，授权在 TASK-099 前先做四项修复。共 14 项，不修改原始题集、默认图和真实数据。仅隔离多轮宿主强制已知代次，旧接口保留原兼容行为，不引入外部模型或插件。先故障对照，再最小修改和正反回归，最后分别复验页面与离线总门槛。若修复未通过，关闭相应隔离入口和写入，不批准发布。

|任务|规格及场景|验证|涉及文件|验收条件|
|---|---|---|---|---|
|TASK-100|SPEC-045 / SC-131|TEST-131|knowledge/processor/query_process/agent/grading.py、knowledge/test/query/test_grading.py|test_grade_dissent。可疑异议不得被忽略后给出确定结论或写入，不把未经核验的片段当引文。仍按适用范围排除确实无关的材料|
|TASK-101|SPEC-045 / SC-132|TEST-132|knowledge/processor/query_process/agent/routing.py、knowledge/processor/query_process/agent/service.py、knowledge/test/query/test_agent_routes.py、knowledge/test/query/test_decision_service.py、knowledge/processor/query_process/agent/answer.py、knowledge/test/query/test_verified_answer.py|test_decision_service_constraints。不得因降级或错配条件发布单项确定答案。伪造的显示字段不能成为可见引文，已知不一致时派发为零|
|TASK-102|SPEC-045 / SC-133|TEST-133|knowledge/test/query/memory_lab.html、knowledge/test/query/memory_preview.py、knowledge/api/query_router.py、knowledge/test/query/test_memory_preview.py、knowledge/test/query/test_memory_dialog.py、knowledge/processor/query_process/memory/dialog.py|test_memory_preview_generation。页面能恢复有效目标，旧代次不得向新会话发起查询、覆盖记忆或读取新答案。默认入口及原调用者保持兼容|
|TASK-103|SPEC-045 / SC-134|TEST-134|knowledge/test/query/recovery_lab.html、knowledge/test/query/test_recovery_preview.py、knowledge/test/query/test_recovery_api.py|test_recovery_page_running。页面提供受控恢复操作。原租约有效时不得抢占，冲突时重读快照。过期后可完成且工具和副作用不重复|

### v1.5 · SC-132 同一草稿重验

受托批准 TASK-101 补测 knowledge/processor/query_process/agent/answer.py 和 knowledge/test/query/test_verified_answer.py。首次被独立语义核验否决、错引或超时，完全相同的正确结构不得再借修稿重判为肯定。保留一次结构修正，核验失败后不返回正文或写入资格。与 SC-096 联合回归。

### v1.6 · SC-133 代次和会话按钮

补审允许多轮页面按已确认的单品、待补、接法状态禁用不适用的引导按钮，避免用户顺手点错导致当前设备意外撤销。手工输入保留原规则。knowledge/processor/query_process/memory/dialog.py 仅补遗忘指令句末标点，禁止模糊匹配长文本或疑问句。测试在原批准的两个多轮测试文件。未改变存储或真实入口。
