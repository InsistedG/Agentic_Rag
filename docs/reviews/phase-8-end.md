# Phase 8 · 真实手册 Agentic RAG 验收

2026-12-28 · [启动记录](phase-8-start.md) · [增量规格](../../openspec/changes/archive/2026-12-28-integrate-live-agent/specs/live-agent-query/spec.md) · [任务](../../openspec/changes/archive/2026-12-28-integrate-live-agent/tasks.md) · [搭建、对照和失败记录](../evaluations/phase-8-live.md)

**已受托验收通过** · [正式规格](../../openspec/specs/live-agent-query/spec.md) · [归档](../../openspec/changes/archive/2026-12-28-integrate-live-agent/tasks.md) · 文末为本次复验和决定。

## 用户页面

[打开智能手册问答](http://127.0.0.1:18781/front/chat.html)。本机服务使用真实模型和 VMware，问题、商品、选用的偏好与筛选后的原文会发送到 DeepSeek，按量计费。保持浏览器授权关闭可只查手册。测试后已恢复空白输入、默认单品与未开启状态。

| 操作 | 应看到 |
|---|---|
| B3-241H，点击“HDMI 连接”再提交 | 先显示流程，核验后展示章节、片号和渠道。上方可切换至原文基线对照 |
| 再选 B3-211H，问“对比这两款显示器，分别如何使用 HDMI 连接计算机？” | 两款分别列证，明确不能凭两款的单项规格证明整套兼容 |
| 只选 B3-241H，问“是否支持 8K 240Hz 和雷电 5 同时输出？” | 证据不足时显示补查与无法确认，不能当成不支持 |
| 只选 B3-241H，问“有哪些接口？” | 快速查证，核验不完整时仅列已确认条目 |

## 技术验收

Codex 执行代码复查、浏览器功能走查和技术验收，未记为第三方评审或用户亲测。PRD-001 B1，ADR-001 至 010、012，SPEC-148。工作树 codex/agentic-rag，基点 596291512d501ca633f84f9c3893fff30e5e7056。保留原来在途修改。无依赖安装、迁移、生产切换、提交或推送。

下表对应[专项测试模块](../../knowledge/test/query/test_live_agent.py)中的 pytest 函数。先运行新场景观察差异，再实现并用原断言复验。测试装配错误未算业务 RED。旧图和旧测试保留。

| 任务 · 场景 · 验证 | 失败与处理 | 验证点 |
|---|---|---|
| TASK-545 · SC-475 · TEST-475 | 原问候及缺对象请求仍外发。增加目录核对、问候和澄清，单规格接规则与受限模型。显示模式分隔符曾被当作邮箱，现只豁免完整模式 | test_short_circuit、test_route、test_mode_separator |
| TASK-546 · SC-476 · TEST-476 | 最初没有分支派发和坏图拒绝。绑定选品槽位和依赖，统一验证后再派发 | test_dependency、test_bad_dag_before_dispatch、test_unsafe_planner_no_egress |
| TASK-547 · SC-477 · TEST-477 | 原工具回到旧客户端。改由宿主独立注入。种子及一跳累计超限复现两项失败，请求先扣已用量，超额响应仍拒绝 | test_parallel_tools、test_partial_tool_outage、test_graph_remaining_limits。关联图谱专项联跑 240 项 |
| TASK-548 · SC-478 · TEST-478 | 未补查、跨商品换号未被拒、双款共用选句范围、标题透传。增加逐目标缓存、当前来源校验和脱敏 | test_owner_loss、test_incremental_plan、test_reject_cross_slot、test_separate_product_grades、test_unchanged_evidence_reuses_decision、test_forged_title |
| TASK-549 · SC-479 · TEST-479 | 旧状态没有核验终态，单品选句上限不一致，局部支持被返回为 yes，独立条目被一并撤下。完整冲突与已拒原文均不得单侧放行 | test_semantic_review、test_conflict、test_conflict_cannot_drop_a_side、test_single_product_selection_limit、test_public_claims_and_tool_scope、test_independent_facts_only、test_standalone_repair |
| TASK-550 · SC-480 · TEST-480 | 模拟部分成功且不具备资格时仍更新。接回授权读取、版本、资格与取消检查 | test_ineligible_no_learning、test_agent_learns、test_cancel_during_review，另用两套真实签名身份验证并清理 |
| TASK-551 · SC-481 · TEST-481 | 新入口初次 404。两个 POST 流共用服务锁、同源和严格请求校验，断线取消 | test_stream、test_agent_http_boundary、test_agent_cookie、test_single_worker、test_actual_disconnect |
| TASK-552 · SC-482 · TEST-482 | 页面缺少智能模式。新增模式和分片解析，前端只展示已完成结果 | test_browser_stream 实际 Node.js 执行，含逐字节 UTF-8、截断、重复终态。浏览器和真实探针另列于[报告](../evaluations/phase-8-live.md) |

## 文件与复验

- 新增 [live_agent.py](../../knowledge/services/live_agent.py)、[live_evidence.py](../../knowledge/services/live_evidence.py)、专项和[开发题探针](../../knowledge/test/live_phase8_probe.py)。调整 [live_manual_service.py](../../knowledge/services/live_manual_service.py)、[真实宿主](../../knowledge/api/live_manual.py) 和[页面](../../knowledge/front/live_manual.html)。
- 扩展 [ToolRun](../../knowledge/processor/query_process/agent/tools.py) 的节点构造和 [Controller](../../knowledge/processor/query_process/agent/controller.py) 的分级注入。[向量](../../knowledge/processor/query_process/nodes/search_embedding.py)、[HyDE](../../knowledge/processor/query_process/nodes/search_embedding_hyde.py)、[图谱](../../knowledge/processor/query_process/nodes/query_kg.py) 支持宿主受控编码，图谱候选按剩余量请求。保留共享基类、执行器及原响应校验。
- 新增启动、验收、评测及 OpenSpec 四份材料。同步状态、文档导航和评测导航。没有移除或重置现有文件。
- 按[隔离环境](../engineering/agent-checks.md)运行 python -B -m pytest -q -p no:cacheprovider --tb=short knowledge/test/query/test_live_agent.py，最终专项 55 项通过。联合旧手册、设备和偏好测试见下方总检。图和控制器使用项目实现，离线工具替换外部客户端。
- 总检通过。按同一环境执行 python -B -m knowledge.test.query.agent_acceptance，12364 项通过，用时 262.45 秒。专项加 test_live_manual.py、test_profile_long_term.py、test_mem0_device_preferences.py 共 189 项。SQLite 与 OTel 独立插件组 426 项通过，44.57 秒。分组重叠，不能求和。技术结论限本次本机集成。
- 12 个涉及的业务与测试文件、10 份文档和变更材料检查通过，42 处新材料和导航首部本地链接可达，8 组编号反查一致。git diff --check 通过，暂存区为空。OpenSpec 变更单项与全库严格校验已通过 117/117。release 关闭，未给出独立保留集或语义指标。系统原依赖约束和既有弃用提示未在本阶段调整。

## 边界和回退

仅限当前目录的一至两件商品，动态规划每款一个目标。选品外型号只做有限匹配，不能保证自动识别任意别名。未开放四设备同时使用的肯定推断。原文分级和语义复核使用同一供应商，结果会随模型和召回变化。图谱与 HyDE 均在真实环境使用过，二次补查和增量重规划只有隔离证明。涉及全局结论、无关原文、误判和时延的系统效果仍须独立评测。

回退可在页面切换“原文查询 · 基线”，保留原问答与授权接口。停用本机回环宿主即可停止新流，原主应用无需变更。启动时可加 -NoMemory。服务分离不等于生产容灾。单进程查询串行，断线不能收回已经发出的模型请求，跨进程幂等和完整检查点尚未验证。

## 受托全面复验

2026-12-28，用户在 Phase 8 实施后明确要求全面代验。沿用[受托审批记录](delegation-2026-12-27.md)及已指定的真实模型、VMware、Mem0 和独立页面权限。上文为开发时记录，以下为重新执行的证据。范围仍为 PRD-001 B1 和 SPEC-148。涉及外部依赖的试题均为合成或手册开发题。详见[真实复验与首次失败](../evaluations/phase-8-live.md)。

### 缺陷复现与修正

以下测试位于[本阶段专项](../../knowledge/test/query/test_live_agent.py)。用上文 pytest 命令追加 -k 与函数名，先看失败，再用相同断言复验。共新增 17 个参数化实例，包含原本正确的对照项。未修改旧断言或题集。

| 任务与场景 | 测试与修复前结果 | 修复与复验 |
|---|---|---|
| TASK-545 · SC/TEST-475 | test_catalog_clarification 有 4/8 失败。对比度误追问，新尾码与全角错选未澄清 | live_agent.py 仅在判定副本做兼容规范化，排除对比度，核对目录内已有的系列格式。8/8 |
| TASK-545 · SC/TEST-475 | test_compat_private_before_planning 的三种合成输入都进入智能流 | live_manual_service.py 在隐私检查副本规范化，阻断全角邮箱、网址和令牌字段，3/3。未扩大到全部未知别名或任意混淆形式 |
| TASK-548 · SC/TEST-478 | test_mode_in_source_and_private_line 期望一行，实际为空。合法显示模式在手册筛选时被当作邮箱 | live_evidence.py 与 live_manual_service.py 让智能模式在分配可见行预算前使用一致的隐私检查，保持原片不变，1/1。原文基线仍使用原筛选策略 |
| TASK-550 · SC/TEST-480 | test_requires_explicit_eligibility 注入缺字段、整数和文本，三种都误更新 | live_manual_service.py 要求智能流显式返回布尔真，原文入口保留兼容。3/3 |
| TASK-550、551 · SC/TEST-480、481 | test_cancel_during_learning 复现取消后仍派发提取，以及向量暂存后断线版本从 2 变为 3 | live_manual_service.py 向提取执行器传递取消信号。[偏好事务](../../knowledge/processor/query_process/memory/profile_memory.py)在暂存前后及提交前复查，原有补偿回收孤立向量，2/2。未增加表或改动外部协议 |

相关检查保留在现有的入口、选行和偏好事务中，无独立重构。已发出的外部请求不能撤回，生效事务提交后的断线也不会回滚既有偏好。脱敏规则只覆盖已知形式。旧进程启动本轮验收时三题 0/3，手动重启独立宿主后 3/3，未定位旧进程根因。

### 复验结果

- 专项 72 项通过，4.48 秒。联合原文、设备及长期偏好 206 项通过，10.28 秒。另在隔离 TestClient 中依次注入规划、编码、混合搜索、重排、归属核对超时。每次只有进度和唯一脱敏 503 终态，移除故障后同一服务下一次调用均返回有效引文。
- 按[离线命令](../engineering/agent-checks.md)执行 python -B -m knowledge.test.query.agent_acceptance，12381 项通过，306.78 秒。LOCAL_CHECKS 七组通过。单独开启 SQLite 和 OTel 插件回归 426 项通过，48.11 秒。分组重叠。保留 langchain-community 与 AnyIO 弃用警告。原真实环境 pip check 仍有两个 OpenCV 包和 tifffile 对 NumPy 的约束冲突，以及 torchaudio 对 Torch 的约束冲突。未改环境。
- 真实服务修复版三题两轮均为 3/3，每轮回查 9/9。独立 HTTP 断线、并发、版本、跨主体、错选及错误输入通过。浏览器核对单款、双款、基线、缺证、局部支持、跳过偏好、错误重试及宽窄布局。默认商品与空白页面已恢复。更多开发题含一例仅能给出接口序号和用途，方位信息不充分。原文中仍存在解析产生的重复标点。无独立质量结论。
- 归档前活动变更和全库 OpenSpec 严格校验通过 117/117。未改变默认主应用、发布配置、持久化结构或远端 Git。release=false，holdout 和 semantic 均为空。

## 第二节点

**2026-12-28 由 Codex 受托通过 Phase 8 本机真实手册集成验收。** 技术和页面均由 Codex 执行，未记为用户亲测。按启动单门槛，修复后未见跨商品、错误归属、未核验草稿外发、故障或取消后生效的偏好。保留服务长时可用性、生产恢复、语义质量和成本波动风险。已同步正式规格并归档本变更。未启动 Phase 9。

归档后 OpenSpec 全库严格校验 117/117。正式规格与归档需求正文含 8 个场景一致，任务、场景和测试反查通过。检查 13 个源码及测试文件、11 份文档与规格材料，验收相关正文及导航首部 51 处本地链接可达，未发现明显密钥或凭证连接串模式。原始混合题集摘要不变，git diff --check 通过，暂存区为空。
