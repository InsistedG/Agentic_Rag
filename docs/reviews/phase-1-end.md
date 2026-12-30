# Phase 1 验收单 · 可靠四路 RAG 基线

**状态　已通过页面功能验收和离线技术验收 · 2026-12-27 · 启动版本 v1.1**

用户试用入口和体验说明见第七节。原 4 项阻断问题的复验见第六节。页面交付新增 20 项自动化用例，离线回归共 104 项通过。保留第五节的原始失败证据。

[启动批准与边界](phase-1-start.md) · [PRD-001](../prd/PRD-001-agentic-rag-product-assistant.md) · [变更提案](../../openspec/changes/archive/2026-12-27-establish-reliable-rag-baseline/proposal.md) · [逐文件设计](../../openspec/changes/archive/2026-12-27-establish-reliable-rag-baseline/design.md) · [任务](../../openspec/changes/archive/2026-12-27-establish-reliable-rag-baseline/tasks.md) · [配对证据](../evaluations/phase-1-baseline.md) · [交接](../STATUS.md)

## 首次交付记录（复验前）

首次交付时建议验收**本地实现和隔离工程行为**。TASK-009 至 TASK-023 全部有交付，4 组增量、10 条需求、30 个场景均有对应验证。原有 10 项和新增 59 项测试共 69 项通过，未跳过。真实模型、实际业务库权限、检索与回答质量、时延和上线资格均待验证。保留原图节点、两条路径和四路并行边。未实现动态规划、ReAct、Mem0、持久化恢复或完整事实核验。

| 重点 | 观察结果 | 验收边界 |
|---|---|---|
| 清空重试 | 同一键与原代次只重试原目标，即使丢响应后出现新消息也不会删除它 | 仅用控制表、历史、摘要与向量存储替身，未操作存量数据 |
| 迟到订阅 | 独立 task_id 绑定主体、会话和代次。上一轮的首次订阅无法接入下一轮 | 单进程内存队列，无跨进程恢复保证 |
| 确定性回放 | 两侧各 25/25 题完成。每题本地片段 1→1，重复网页片段 2→1，成功路径与调用次数可比 | 固定商品、召回、重排降级及生成结果，无法据此判断真实召回率或 B1 推理能力 |
| 故障与隔离 | 所测越权读写、未获准 Web 调用、撤销后旧数据可见、错误成功、重复成功写入和诊断标记泄漏均为 0 | 限定下表的威胁、故障与捕获通道。已授权的 VMware 健康探针单列 |

## 一、从场景反查实现和测试

全部关联 PRD-001，ADR 对照、依赖顺序和批准判据沿用[启动单第三、四节](phase-1-start.md)。ADR-001、002、003、005 至 012 仅实施启动矩阵中的本阶段部分。ADR-004 不在实施范围。每行末列仅记录首次交付时已测用例的结果。补充检查以第五节为准。表中“旧”包括阶段中首次复现的中间版本，原图复核范围另列于第二节。

| 代号 | 测试源文件 | 规格 |
|---|---|---|
| B | [test_query_baseline.py](../../knowledge/test/query/test_query_baseline.py) | 两路径、HTTP 特征与回放 |
| E | [test_evaluation_baseline.py](../../knowledge/test/query/test_evaluation_baseline.py) | [评测](../../openspec/changes/archive/2026-12-27-establish-reliable-rag-baseline/specs/evaluation-baseline/spec.md) |
| R | [test_retrieval_baseline.py](../../knowledge/test/query/test_retrieval_baseline.py) | [检索](../../openspec/changes/archive/2026-12-27-establish-reliable-rag-baseline/specs/retrieval-baseline/spec.md) |
| P | [test_product_resolution.py](../../knowledge/test/query/test_product_resolution.py) | 检索中的多对象与追问 |
| S | [test_session_isolation.py](../../knowledge/test/query/test_session_isolation.py) | [会话](../../openspec/changes/archive/2026-12-27-establish-reliable-rag-baseline/specs/session-isolation/spec.md) |
| D | [test_query_delivery.py](../../knowledge/test/query/test_query_delivery.py) | [交付](../../openspec/changes/archive/2026-12-27-establish-reliable-rag-baseline/specs/query-delivery/spec.md) |

| 场景与检查 | 规格与主任务 | 文件与用例 | 基线或 RED | GREEN 与回归 |
|---|---|---|---|---|
| SC-010 / TEST-010 | SPEC-004 · TASK-009 | B · `test_paths`、`test_paired_replay` | 原图特征测试，无需造失败。两条路径、题集及提示指纹已冻结 | 原图和候选各 2 项通过，25 对同一观察器回放。见配对表 |
| SC-011 / TEST-011 | SPEC-004 · TASK-010 | E · `test_isolated_runs`、`test_tracing_off` | 旧图 3 次同题只得 1 个会话键。追加追踪探针对 3 个入口均读到未显式禁用 | 3 个不同键，历史和记忆调用为零，3 个追踪上下文均为 false |
| SC-012 / TEST-012 | SPEC-004 · TASK-010 | E · `test_snapshot_ids` | 旧加载器返回整数，跨 JSON 可能失真 | 35 个十进制串、32 个不同值、10 组双片，Node BigInt 往返无损。浮点拒绝，映射错配未认证 |
| SC-013 / TEST-013 | SPEC-005 · TASK-011 | E · `test_actual_input`、`test_no_visible_body`、`test_report_boundary` | 旧评测把 A、W、W 交给裁判，实际只有 A。预算过小时仍用无原片的关系生成 | 实际输入仅 A，省略可追。没有可见正文时零生成。逐题含来源、各路状态和用时 |
| SC-014 / TEST-014 | SPEC-005 · TASK-011 | E · `test_judge_rows`、`test_real_aggregation_path` | 旧裁判适配层提前聚合，2 题中 1 项有效却没有分母 | 两组均值 0.8，对应 25/25 与 5/25。全缺失均值为空。替换 SDK 的旧聚合路径验证 1/2 |
| SC-015 / TEST-015 | SPEC-005 · TASK-011 | E · `test_trial_never_changes_service`、`test_parallel_trials` | 旧调参执行中服务 k 从 60 变为 61 | 异常与并发试验中服务不变，实际 K 分别为 7/13 和 9/15。保留 6 个顶层字段 |
| SC-016 / TEST-016 | SPEC-006 · TASK-012 | R · `test_limits` | 旧版启用 7/13 后两层调用仍为 10 | 向量与 HyDE 的 ANN 和返回限制一致，默认 10/10，指定 7/13，非法 K 无新增调用 |
| SC-017 / TEST-017 | SPEC-006 · TASK-012 | R · `test_identity`、`test_rank_positions_and_schema` | 旧图把两个快照合成一个。前导零曾多出一条候选 | 整数与十进制串统一。不同快照独立。旧集合没有 title 时仍能执行 |
| SC-018 / TEST-018 | SPEC-006 · TASK-012 | R · `test_invalid_kg_refs` | 旧图遇到坏引用整批 int 转换失败 | 仅回查 41、42，返回 41，非法 4 条、缺失 1 条，无虚构引用 |
| SC-019 / TEST-019 | SPEC-007 · TASK-013 | R · `test_rrf_votes`、`test_rank_positions_and_schema` | 旧结果缺少可审计总分和渠道贡献，空行提前了后续位次 | 单路只计一票，得分为 1/61 + 0.5/62。改变 Web 权重不改变 KG。原始位次保留 |
| SC-020 / TEST-020 | SPEC-007 · TASK-013 | R · `test_web_keys` | 旧网页缺少统一重排正文，空地址不能区分不同摘要 | 重复 URL 只留一次，两个无地址摘要独立，空正文丢弃 |
| SC-021 / TEST-021 | SPEC-007 · TASK-013 | R · `test_only_fused`、`test_rerank_boundary` | 旧重排重新读到截断的 W 两次。短分数列表曾静默丢掉第二条 | 模型只接收融合保留项。无模型、分数不完整时按融合序降级，保留来源和分数 |
| SC-022 / TEST-022 | SPEC-008 · TASK-014 | P · `test_ask_only_b`、`test_partial_graph` | 已确认 A 时，旧图没有只追问 B | 缺失与歧义分别验证。真实图走追问边，检索和事实生成均 0 次，助手保存一次 |
| SC-023 / TEST-023 | SPEC-008 · TASK-014 | P · `test_related_only`、`test_follow_up_preserves_objects` | 旧回填触及更早记录。仅补 B 时曾丢失 A 和配件 | 相邻问答键和作用域匹配才更新。A、B 和配件保留。无关联不回填 |
| SC-024 / TEST-024 | SPEC-008 · TASK-014 | P · `test_extraction_failure` | 对齐异常没有技术失败动作 | 异常返回 failed，正常零命中返回 clarification，技术失败无助手写入 |
| SC-025 / TEST-025 | SPEC-009 · TASK-015 | R · `test_timeout_keeps_local`、`test_mcp_cleanup`、`test_branch_deadline_and_cleanup` | 旧图等到迟到分支结束，连接超时无独立状态 | 受限等待保留本地答案，迟到结果不改变输出。截止已到零调用。成功和异常均清理 |
| SC-026 / TEST-026 | SPEC-009 · TASK-015 | R · `test_empty_matrix`、`test_unbacked_relation` | 旧图五组矩阵缺业务动作。无回查依据的关系仍可进入提示 | 正常空返回不足，全错、全跳过或空伴失败不生成。仅本地有效时不拼无原片关系 |
| SC-027 / TEST-027 | SPEC-009 · TASK-015 | R · `test_web_policy`、`test_branch_deadline_and_cleanup` | 未许可分支曾调用替身。跳过时缺原因 | 默认与私有输入零外发，显式允许仅送公开查询及数量。记录 web_not_allowed |
| SC-028 / TEST-028 | SPEC-010 · TASK-016 | S · `test_identity` | 原接口没有签发 Cookie | 新主体与会话分离。签名篡改、过期和伪造主体均无法接续，密钥缺失 503 |
| SC-029 / TEST-029 | SPEC-010 · TASK-016 | S · `test_private_endpoints` | 他人读取共享状态得到 200 | 跨主体五个入口均 404，无额外读删写、队列未变。合法导入状态可读且无回答泄漏 |
| SC-030 / TEST-030 | SPEC-010 · TASK-016 | S · `test_origin_and_legacy` | 跨站写返回 200 | 两入口拒绝未授权旧号与跨站写。UI 仅采用服务端会话，显式确认重建 |
| SC-031 / TEST-031 | SPEC-011 · TASK-017 | S · `test_window_and_role` | 旧实现从较早记录起取，首项 2，角色重复 | 并列时间按稳定 ID 取 7–16，前后端兼容旧成对字段，更新受作用域约束，拒绝非法 limit |
| SC-032 / TEST-032 | SPEC-011 · TASK-017 | S · `test_memory_cursor` | 助手真实 ID 未返回，原实现使用正文代替键 | 四组消息各一条片段。6、12、18 更新并合并旧摘要，14 及重放不更新。缺键跳过并记录原因 |
| SC-033 / TEST-033 | SPEC-011 · TASK-018 | S · `test_clear_replay`、`test_clear_client` | 历史无代次，客户端清空没有稳定键 | 先撤销，片段失败返回 202，旧写拒绝。两次重试仍保留新消息，其他域完整。旧代次或换键冲突 409 |
| SC-034 / TEST-034 | SPEC-012 · TASK-019 | D · `test_concurrent` | 并发提交原本返回 200 | 同会话第二个同步、流式请求及同任务第二订阅均 409，原队列不变，其他会话正常 |
| SC-035 / TEST-035 | SPEC-012 · TASK-020 | D · `test_explicit_result` | 末节点空更新覆盖明确答案 | 同步图工作线程与事件循环不同，后继空更新保留答案，状态与唯一 final 一致，running 清空 |
| SC-036 / TEST-036 | SPEC-012 · TASK-020 | D · `test_generation_failure`、`test_failed_questions_excluded`、`test_no_sdk_retry` | 旧图把异常文本或残稿当成功，空答触发记忆。429 时 SDK 发出 3 个请求 | 四组故障 failed，成功助手、摘要和片段写入为 0。失败提问不进摘要。内存 HTTP 429 仅一次且共享客户端配置不变 |
| SC-037 / TEST-037 | SPEC-012 · TASK-019 | D · `test_queue_lifecycle` | final 后仍等下一条事件，2 秒探针超时 | 旧轮延迟订阅仅得到该轮追问，禁止以会话号订阅。断开、实例替换、终态与到期回收通过 |
| SC-038 / TEST-038 | SPEC-013 · TASK-021 | D · `test_diagnostics`、`test_client_diagnostics`、`test_history_error` | 合成标记进入存储连接、模型加载和客户端日志，历史异常曾冒泡 | 指定日志、进度、异常、评测诊断和前端控制台未见合成标记。历史异常安全返回 503，授权响应保留 session_id |
| SC-039 / TEST-039 | SPEC-013 · TASK-021 | B、D · `test_api_fields`、`test_compatibility` | 既有成功字段特征测试，非缺陷断言 | 两入口的成功字段、同步与流式动作保留，ready 首发、final 唯一且末发。澄清无 delta。清空计数另见 TEST-033 |

TASK-009 同时锁定 SC-039。TASK-022 对应 SC-010 至 SC-015，见配对表和第二节。TASK-023 对应 SC-010、SC-039，证据为本单、移交和第三节结构检查。

## 二、执行与复核

执行和自审为 Codex，未进行独立人工代码审查。工作目录为 GitHub 独立工作树 `codex/agentic-rag`，HEAD 为 `596291512d501ca633f84f9c3893fff30e5e7056`。PowerShell 在该工作树根运行。Python 解释器由原副本提供，模块来自独立工作树，未载入业务配置。复查时请先确认工作树和解释器路径。

```powershell
$py = 'E:\AI+Py\shopkeeper_brain - 副本\knowledge\.venv\Scripts\python.exe'
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD='1'
$env:PYTHON_DOTENV_DISABLED='1'
$env:LANGSMITH_TRACING='false'
$env:LANGCHAIN_TRACING_V2='false'
$env:LANGCHAIN_TRACING='false'
$env:HF_HUB_OFFLINE='1'
$env:PYTHONIOENCODING='utf-8'
& $py -B -m pytest -q -p no:cacheprovider --tb=short knowledge/test/query --show-capture=no
# 单项复测示例。按第一节替换文件与函数名。
& $py -B -m pytest -q -p no:cacheprovider --tb=short knowledge/test/query/test_session_isolation.py -k 'clear_replay' --show-capture=no
```

| 证据 | 命令与实际结果 |
|---|---|
| 启动基线 | 第一次执行旧测试 10 passed in 7.70s。两条原图路径和 HTTP 特征 2 passed in 8.45s。均退出 0 |
| 逐项 TDD | 上表测试文件或函数以同一 pytest 参数执行。应变行为先失败，退出 1，按表修正后原目标重跑退出 0。早已成立的特征、并发配置复核和仅补覆盖的用例直接记录通过。未修改原有 10 项测试和原题 |
| 旧版本独立复核 | 使用[回放加载器](../evaluations/phase-1-baseline.md)额外从同一提交读取 retrieval_evaluator 与 recall_optimizer。以本节下方选择器运行 E、P、R。旧版 26 failed，退出 1。候选 26 passed，退出 0。旧版 3 个 judge_rows 参数因列表与旧接口不匹配报 AttributeError，不作为有效业务 RED。另以 real_aggregation_path 替换 SDK 并直接复现旧版分母缺失 |
| 异常与夹具修订 | Windows 事件循环的内部 socketpair 被首次断网夹具误拦。复跑曾在清理阶段拦到 LangSmith 自动追踪，38 passed、5 errors，未判通过。保留网络拒绝断言，限定内部唤醒通道，提前关闭自动追踪，并验证 API、评测、工作线程的作用域。未把环境失败计算为 RED |
| 断言复核 | 随机 DOM 元素 ID 与会话号无关，改查会话变量的全部赋值。授权响应中的 session_id 独立断言与原值一致，随后扫描其余诊断字段。未移除正式契约要求 |
| 前端与精度 | Node 24.14.1 的 vm 执行聊天页实际内联脚本，DOM、fetch、localStorage 与弹窗为替身。首次提交不传旧号，验证存储返回值、响应丢失 → 202 → 完成三次请求键及 If-Match 不变，处理 401/403/404/409。另将 Python 无损读取的 35 个字符串送入 JS，以 BigInt 逐项往返并核对 32 个唯一值。退出 0。未启动真实浏览器或请求 CDN |
| 最终回归 | 69 passed，0 failed，0 skipped，10.89s，退出 0。1 条既有 langchain-community 弃用警告来自 knowledge/evaluation/__init__.py:31。配置隔离、重排分数条数校验、无效关系隔离和去掉多余捕获后均纳入回归 |
| 配对与真实验证 | [逐题结果](../evaluations/phase-1-baseline.md)列出条件、指纹、两侧用时与缺失项。只做获授权的 VMware 可达性检查。无实际业务库读写、付费模型、真实 MCP、外部裁判或生产链路追踪 |

旧版复核沿用回放命令中同一加载器，将模块选择范围加上 `knowledge.evaluation.retrieval_evaluator` 和 `knowledge.evaluation.recall_optimizer`，并将末尾 pytest 调用的测试文件改为 E、P、R，使用以下 `-k` 表达式。旧图仅可配合已核对的离线夹具执行。

```text
isolated_runs or snapshot_ids or actual_input or judge_rows or real_aggregation or trial_never or limits or identity or invalid_kg_refs or rrf_votes or web_keys or only_fused or ask_only_b or related_only or extraction_failure or timeout_keeps_local or empty_matrix or web_policy or mcp_cleanup
```

## 三、实际变更与结构检查

阶段开始已有架构与审批文件改动，不能把相对 HEAD 的文档总量算作本阶段新增。业务和测试共 33 个文件，25 个已有文件修改，8 个新增，未删除。对这 33 个相对路径按字典序分别拼接 UTF-8 路径、零字节及文件原始字节的 SHA-256 二进制摘要，再对整体计算 SHA-256，结果为 `ee6536d0701fd999c6a944609c458bf9e880e0544ac1673b7b92c9907e40c6ce`。

| 目录 | 文件与实际处理 |
|---|---|
| knowledge/api | 新增 query_access.py。修改 app.py、query_router.py、import_file_router.py，接入匿名凭证、同源检查、共享状态分域和清理回执 |
| knowledge/services、knowledge/utils、knowledge/front | 修改 task_service.py、task_utils.py、sse_util.py、chat.html，处理在途互斥、事件、界面和回收 |
| knowledge/processor/query_process | 修改 base.py、config.py、state.py、prompt.py，新增字段可选，加入限时、配置、模型与进度控制 |
| 上述目录下 nodes | 修改 item_name_confirm.py、search_embedding.py、search_embedding_hyde.py、query_kg.py、web_search_mcp.py、rrf.py、rerank.py、answer_output.py，按第一节分路验证 |
| knowledge/tools | 修改 milvus_utils.py、reranker_utils.py、mongo_history_utils.py、chat_memory_utils.py，处理字段适配、时间限制、诊断、历史、摘要、片段与清理 |
| knowledge/evaluation | 修改 retrieval_evaluator.py、recall_optimizer.py，隔离试验、核对 ID、可见上下文和逐题有效分母 |
| knowledge/test/query | 新增 [conftest.py](../../knowledge/test/query/conftest.py) 和第一节 6 个测试文件 |
| 文档、OpenSpec | 新增本单与[配对记录](../evaluations/phase-1-baseline.md)。同步[启动记录](phase-1-start.md)、[状态](../STATUS.md)、[查询图](../architecture/agent-query-graph.md)、[安全边界](../architecture/security-and-privacy.md)、[评测导航](../evaluations/README.md)。活动提案、设计、会话和交付增量包含两条获批补充，任务按证据勾选 |

代码范围以 `git status --short --branch --untracked-files=all`、`git rev-parse HEAD`、`git diff --check HEAD` 及未跟踪文本检查为准。Python 源码 AST 解析、业务文件集合、增量编号、测试引用、本地链接与 OpenSpec CLI 结构检查见[交接](../STATUS.md)。原始工作树、独立工作树暂存区、查询图定义、导入流程、原始测试、题集、历史评测、正式规格及归档未改。未提交或推送。

## 四、限制、偏差和回退

- 按批准的单进程范围实现。匿名凭证有效 24 小时，密钥来自本地部署。客户端升级须遵循[会话和清理契约](../architecture/security-and-privacy.md)，旧无绑定 ID 无法恢复。仅共享状态的查询部分受查询授权约束，导入权限策略未扩展。
- 选择 12 个检索工作线程和 12 个实际执行名额，检索总上限 25 秒，分支默认向量 15、HyDE 20、KG 15、Web 8 秒。超时结果丢弃，同步底层调用可能继续持有名额。生成等非检索调用设置 SDK 超时 60 秒。SDK、GPU、Neo4j 事务内部行为和真实慢调用尚未验证，不能宣称硬取消或整图时延上限。
- 队列 512 个位置，终态保留一位。未订阅及终态过期约 300 秒，每 30 秒回收一次。连接断开后未投递事件可能丢失，正文在核验前可见。单进程任务和锁不能用于多实例承诺。控制记录的清理回执依赖持久存储，需在部署前约定保留期。跨库物理清除非原子，待处理项按原键重试。
- 真实身份、密钥轮换、跨进程并发、数据库一致性、代理日志、前端富文本与远程图片、真实模型提示变化、知识快照、RAGAS、成本和 B1 多商品结论仍需另行验证。工作树外的旧部署资料可能含敏感配置，不纳入交付。没有新增包、服务部署、业务索引迁移或未批准的阶段变更。
- 回退仅撤销本阶段可识别改动。融合和重排成对还原。流式异常先关闭流式入口并保留受保护同步路径。出现身份、代次或清除不确定性时先拒绝受影响访问，保留清理回执及审计证据。保留冻结题集、对照报告和用户工作，禁止全树重置、清库和恢复无鉴权读取。

## 五、受托技术验收 · 2026-12-26（修正前）

**结论　未通过。** 用户委托 Codex 执行本次及后续阶段的验收检查。此处记录技术判断，用户未作正式通过决定。本次保留原有业务代码和测试，只更新验收证据、任务勾选与交接。项目不归档，不进入下一阶段。

本次先复核交付版本，再用独立输入和故障时序检验。执行者仍为 Codex，未引入外部审查者。33 个文件的聚合指纹与第三节一致，HEAD 未变。第二节的全量命令得到 69 passed、0 skipped、1 条既有弃用警告，10.22 秒，退出 0。重跑原图和候选的配对观察器，两侧各 2 项通过、25/25 对符合预期，耗时分别为 9.13 秒和 8.66 秒。固定片段 A 仍出现一次，W 从两次变为一次。真实检索与付费评判未运行。

在此基础上运行下方 4 组补充检查，共 11 种输入或故障组合。对照符合预期，4 组均出现违反原判据的情况，合并检查退出 1。这些检查单独计数，未加入 pytest 目录。将本节脚本从文档提取并重跑，仍得到相同 4 组失败。按启动单第四节，撤销后可见、错误成功和成功记忆重复写任一项即可阻断。

补充输入用于检查原有要求的边界。SC-036 原列举抛错、超时和空正文，本次另测模型明确标记的长度截断，依据 SPEC-012 对残稿的限制判定。SC-016 从整个评测入口核对启动单 TASK-012 的“非法 K 零调用”，同时记录非法分支自身和另一路的调用情况。

| 关联场景 | 独立复现与实际影响 | 修复位置及下次复验要求 |
|---|---|---|
| SC-033 / TEST-033 · TASK-018 | 持有已发 ready 的旧流，模拟控制表已写入代次 2 但首次更新确认超时。DELETE 首次 503，同键同代次重试 200。旧任务状态已 404，已打开的旧流仍收到 1 个 delta 和 1 个 final。正常对照两者均为 0。原测试覆盖客户端丢响应，未覆盖控制表写入成功后确认丢失 | [query_access.py](../../knowledge/api/query_access.py) 149–167 行只在创建回执且收到确认时撤销队列。[sse_util.py](../../knowledge/utils/sse_util.py) 72–87 行发包前只核对队列实例。对不确定提交先停发旧流，重试按回执原代次再执行幂等撤销。测试原代次不再发出正文或终态，当前代次消息与新流不受影响 |
| SC-036 / TEST-036 · TASK-020 | 真实 ChatOpenAI 客户端接内存 HTTP 响应。正常 stop 对照成功。非空内容带 finish_reason=length 时，同步和流式均 completed，各写入 1 次助手消息并调用 1 次记忆更新。记忆使用计数替身，未写真实库 | [answer_output.py](../../knowledge/processor/query_process/nodes/answer_output.py) 45–58、186–199 行仅保留正文。同步和流式都应在写入前检查模型明确给出的异常结束原因，包括空正文尾块携带的截断标记。复验要求 failed、成功写入 0、流式仅一次 final，正常 stop 与旧兼容路径继续通过 |
| SC-032 / TEST-032 · TASK-017 | 6 条成功配对消息原样重放，第二次摘要读取超时。相同水位调用摘要模型 2 次并执行 2 次持久化更新。正常对照各 1 次。此检查只统计摘要，未据此推断片段重复 | [chat_memory_utils.py](../../knowledge/tools/chat_memory_utils.py) 92–145 行把读取故障与查无摘要统一返回空字典。[answer_output.py](../../knowledge/processor/query_process/nodes/answer_output.py) 256–259、303–310 行随即从头汇总。写入路径须区分未找到与读取失败，后者暂停更新。以水位条件防止重复写，复验故障后恢复读取，再重放同批数据仍只写一次 |
| SC-016 / TEST-016 · TASK-012 | 从 evaluate 入口注入 K=0/13、7/0。非法分支自身没有调用 SDK，但两组各先触发另一分支 1 次向量化、1 次混合检索，另触发 2 次和 1 次模型替身，再报参数错误。7/13 对照执行两路检索 | [retrieval_evaluator.py](../../knowledge/evaluation/retrieval_evaluator.py) 67、168、194、292–300 行在入图后才核对完整参数。应在整次执行开始前一次性校验两路实际配置，保留节点防御校验。复验两组非法值时图、模型及检索均零调用，默认 10/10 和指定 7/13 继续生效 |

### 整改与重新验收

原先 15 项均做过实施。重新打开 TASK-012、017、018、020，TASK-022 和 TASK-023 需要在修正后重跑回归并重交。其余 9 项保留勾选。优先处理撤销和失败发布，再处理水位与参数预检。修正时按现有场景在对应测试文件先锁定 RED，逐项 GREEN，并按 TDD 规则回归。保留旧样本和旧断言。下方脚本是这次技术验收的证据，不能代替后续正式回归测试。

<details>
<summary>展开查看隔离复现脚本及运行方法</summary>

在独立工作树根目录沿用第二节的 PowerShell 环境设置和 Python 解释器。以下脚本复用已核实的离线夹具、FastAPI TestClient 与内存替身，输出状态和计数。检查脚本内容后可复制 Python 代码经标准输入交给 `& $py -B -`。本次执行未连接 VMware 或外部模型。

```python
import os,sys,asyncio, json, socket, logging, pytest, httpx
from types import SimpleNamespace as NS
from contextlib import contextmanager
from unittest.mock import patch
from knowledge.test.query import conftest as cf
from fastapi.testclient import TestClient
from knowledge.tools import chat_memory_utils as memory,mongo_history_utils as history,llm_utils
from knowledge.api import query_router as router,query_access
from knowledge.api.app import app
from knowledge.utils import task_utils, sse_util
from knowledge.processor.query_process.nodes.answer_output import AnswerOutputNode
from knowledge.processor.query_process.config import QueryConfig
from knowledge.evaluation.retrieval_evaluator import RetrievalEvaluator
@contextmanager
def fixture(use_replay=True):
    with pytest.MonkeyPatch.context() as m:
        isolated=cf.isolated.__wrapped__(m)
        next(isolated)
        store=cf.controls.__wrapped__(None,m)
        log=cf.replay.__wrapped__(None,m) if use_replay else None
        try:
            yield m,store,log
        finally:
            assert next(isolated,"end")=="end"
def browser():
    return TestClient(app,base_url="https://testserver",headers={"Origin":"https://testserver"})
def submit(c,stream):
    res=c.post("/query",json={"query":"D","is_stream":stream})
    assert res.status_code==200
    return res.json()

failures=set()
def require(case, condition):
    if not condition:
        failures.add(case)

from starlette.requests import Request
async def fake_connected():
    return False
async def check_revoke(fail, c, m, store):
    row=submit(c,True)
    sid,tid=row["session_id"],row["task_id"]
    path="/history/"+sid
    headers={"Idempotency-Key":"clear-a","If-Match":"1"}
    m.setattr(router,"clear_history",lambda scope:1)
    m.setattr(router,"get_recent_messages",lambda *a,**kw:[])
    m.setattr(memory,"clear_summary",lambda *a:None)
    m.setattr(memory,"clear_fragments",lambda *a:None)
    req=Request({"type":"http","method":"GET","path":"/stream/"+tid,"headers":[(b"cookie", ("; ".join(k+"="+v for k,v in c.cookies.items())).encode())]})
    req.is_disconnected=fake_connected
    stream_endpoint=next(r.endpoint for r in router.app.routes if getattr(r,"path","")=="/stream/{task_id}")
    gen=stream_endpoint(tid,req).body_iterator
    assert (await anext(gen)).startswith("event: ready")
    update=store.update_one
    count=[]
    def write_then_timeout(where,change):
        result=update(where,change)
        count.append(result.matched_count)
        if fail and len(count)==1:
            raise TimeoutError("synthetic_lost_ack")
        return result
    m.setattr(store,"update_one",write_then_timeout)
    first=c.delete(path,headers=headers)
    again=c.delete(path,headers=headers)
    assert again.status_code==200 and again.json()["generation"]==2
    old_status=c.get("/status/"+tid).status_code
    events=[v.splitlines()[0].split(": ")[1] async for v in gen]
    require("SC-033", old_status == 404 and "delta" not in events and "final" not in events)
    print("SC033", "ack_lost" if fail else "normal","DELETE",first.status_code,again.status_code,"generation",again.json()["generation"],"old_status",old_status,"post_clear_delta",events.count("delta"),"post_clear_final",events.count("final"))
for fail in (False,True):
    with fixture() as (m,store,log),browser() as c:
        asyncio.run(check_revoke(fail,c,m,store))

for reason in ["stop","length"]:
    for stream in [False,True]:
        with fixture() as (m,store,log), browser() as c:
            def mockapi(req):
                common=dict(id="fixture",created=123456,model="fixture")
                if not stream:
                    obj=dict(**common,object="chat.completion",choices=[dict(index=0,message=dict(role="assistant", content="synthetic"), finish_reason=reason)])
                    return httpx.Response(200,json=obj)
                rows=[dict(**common,object="chat.completion.chunk", choices=[dict(index=0,delta=d,finish_reason=r)]) for d,r in [({"role":"assistant","content":"synthetic"},None),({},reason)]]
                body="".join("data: "+json.dumps(obj)+"\n\n" for obj in rows)+"data: [DONE]\n\n"
                return httpx.Response(200,headers={"Content-Type":"text/event-stream"}, content=body.encode())
            with httpx.Client(transport=httpx.MockTransport(mockapi)) as http:
                shared=llm_utils.ChatOpenAI(model="fixture",api_key="fixture-only",base_url="https://example.invalid/v1",http_client=http)
                m.setattr(llm_utils,"get_llm_client",lambda *a,**kw:shared)
                mem=[]
                m.setattr(AnswerOutputNode, "_update_long_term_memory",lambda *a:mem.append(1))
                row=submit(c,stream)
                terminal=row if not stream else c.get("/status/"+row["task_id"]).json()
                if stream:
                    resp=c.get("/stream/"+row["task_id"])
                    final=[json.loads(b.splitlines()[1][6:]) for b in resp.text.strip().split("\n\n") if b.startswith("event: final")]
                    assert len(final)==1 and final[0]["status"]==terminal["status"]
                require("SC-036", (terminal["status"],log.writes.count("assistant"),len(mem)) == (("completed",1,1) if reason=="stop" else ("failed",0,0)))
                print("SC036", reason, "SSE" if stream else "SYNC", terminal["status"],"assistant_writes",log.writes.count("assistant"),"memory_calls",len(mem))

from bson import ObjectId
from copy import deepcopy
class Table:
    def __init__(self,fail):
        self.doc=None; self.reads=0; self.updates=[]; self.fail=fail
    def find_one(self,where):
        self.reads+=1
        if self.fail and self.reads==2: raise TimeoutError("synthetic_mongo_timeout")
        return deepcopy(self.doc)
    def update_one(self,where,update,upsert):
        self.doc={"_id": ObjectId(),**update["$set"]}
        self.updates.append((self.doc["message_count"],self.doc["source_message_ids"][-1]))
class Msg:
    def __init__(self):
        self.rows=[]
        for i in range(3):
            u=ObjectId()
            self.rows.extend([dict(_id=u,role="user", text="q"),dict(_id=ObjectId(),role="assistant",text="a",reply_to=str(u))])
    def find(self,where):
        assert where["session_id"]=="fixture"
        items=[deepcopy(r) for r in self.rows if "_id" not in where or r["_id"]>where["_id"]["$gt"]]
        return NS(sort=lambda *a:items)
for fail in (False,True):
    with fixture(False) as (m,store,log):
        table=Table(fail); messages=Msg(); calls=[]
        m.setattr(history, "_get_collection",lambda:messages)
        m.setattr(memory, "_get_summary_collection",lambda:table)
        m.setattr(memory, "save_memory_snippet",lambda *a, **kw: True)
        def fake_summarize(prompt):
            calls.append(1)
            return NS(content=json.dumps(dict(summary="synthetic"+str(len(calls)))))
        m.setattr(llm_utils,"get_llm_client",lambda *a,**kw:NS(invoke=fake_summarize))
        node=AnswerOutputNode(QueryConfig(memory_summary_every_n_messages=6,long_term_memory_enabled=True))
        state=dict(session_id="fixture",original_query="D",answer="ok",message_id=str(messages.rows[-2]["_id"]),assistant_message_id=str(messages.rows[-1]["_id"]))
        node._update_long_term_memory(state)
        node._update_long_term_memory(state)
        require("SC-032",len(table.updates)==1 and len(calls)==1)
        print("SC032","read_timeout" if fail else "normal","rows",len(messages.rows),"summary_writes",len(table.updates),"watermarks",len(set(table.updates)),"llm_calls",len(calls))

from knowledge.processor.query_process.nodes.item_name_confirm import ItemNameConfirmNode
from knowledge.tools import embedding_utils as enc, milvus_utils as mv, reranker_utils as rr
from collections import Counter
for vector,hyde in ((7,13),(0,13),(7,0)):
    with fixture(False) as (m,store,log):
        m.setenv("EVAL_ISOLATED","1")
        m.setattr(rr, "get_reranker_model",lambda:None)
        runner=RetrievalEvaluator(overrides={"use_search_limits":True,"embedding_search_limit":vector,"hyde_search_limit":hyde,"web_public_queries":()})
        runner.snapshot="synthetic"
        hits=Counter()
        def encode(*args,**kw):
            hits["embedding"]+=1
            return {"dense":[[]],"sparse":[{}]}
        def search(**kw):
            hits["hybrid"]+=1
            return [[{"entity":{"content":"synthetic","chunk_id":41}}]]
        def generate(prompt):
            hits["llm"]+=1
            return NS(content="synthetic")
        m.setattr(llm_utils,"get_llm_client",lambda *a,**kw:NS(invoke=generate))
        m.setattr(runner,"_load_testset",lambda path:[dict(query="D",query_id="synthetic")])
        m.setattr(runner,"_run_ragas_evaluate",lambda rows:[])
        m.setattr(ItemNameConfirmNode, "_extract_item_names", lambda *args,**kw:{"item_names":["D"],"rewritten_query":"D"})
        m.setattr(ItemNameConfirmNode,"_vector_search",lambda self,names:[{"extracted_name":"D","matches":[{"item_name":"D","score":0.97}]}])
        m.setattr(enc,"generate_hybrid_embeddings",encode)
        m.setattr(mv,"get_milvus_client",lambda:object())
        m.setattr(mv,"build_hybrid_search_requests",lambda **kw:[])
        m.setattr(mv,"execute_hybrid_search",search)
        try:
            report=runner.evaluate("knowledge/evaluation/data/testset_mixed.json")
            outcome="accepted"
        except ValueError:
            outcome="rejected"
        require("SC-016", (outcome=="accepted" and hits["hybrid"]==2) if vector and hyde else (outcome=="rejected" and sum(hits.values())==0))
        print("SC016","K",vector,hyde,outcome,"embeddings",hits["embedding"],"retrievals",hits["hybrid"],"llm",hits["llm"])

print("Unmet checks",sorted(failures))
sys.exit(1 if failures else 0)
```

</details>

## 六、退回修正与技术复验 · 2026-12-26

**技术复验通过，建议验收 Phase 1 的本地实现和隔离行为。** 用户在第五节结论后明确要求修复四个问题。范围沿用启动单 v1.1、PRD-001 和原场景，未变更公共接口、依赖或验收门槛。第五节保留修正前证据与原复现脚本。

### 逐项 TDD 证据

沿用第二节的环境和 pytest 选项。下表每项的复现命令均为 `& $py -B -m pytest -q -p no:cacheprovider --tb=short --show-capture=no knowledge/test/query/文件名::函数名`，文件名对应第一节代号。失败均为业务断言退出 1，通过均退出 0。修正前后使用相同预期。

| 场景与任务 | 文件与测试函数 | RED 观察 | GREEN 与回归 |
|---|---|---|---|
| SC-033 / TEST-033 · SPEC-011 · TASK-018 | S · `test_clear_ack_loss` | 确认丢失后旧状态 404，旧流仍发出 26 个事件。1 failed | query_access.py 在校验通过后、持久化前按原代次停发，重试时再次撤销。旧流立即结束，迟建旧队列被清除，保留新消息和新流。1 passed |
| SC-033 / TEST-033 · SPEC-011 · TASK-018 | S · `test_clear_during_pack` | 事件打包过程中撤销，打包后仍返回正文。1 failed | sse_util.py 在交给订阅者前复查队列实例。1 passed。清空、权限、并发与队列相关回归 9 passed |
| SC-036 / TEST-036 · SPEC-012 · TASK-020 | D · `test_finish_reason` | 真实 ChatOpenAI 经内存 HTTP 接收 length 或 content_filter，两个入口均误报成功，写助手消息及调用记忆各一次。4 failed、2 passed | answer_output.py 让同步消息和所有流式块共用结束原因检查。两个 stop 对照成功，余下四例失败终态、空答案、成功写入和记忆调用均为零，流式 final 一次。6 passed |
| SC-032 / TEST-032 · SPEC-011 · TASK-017 | S · `test_summary_read_timeout` | 第二次读超时后从头汇总。生成两次、同一水位写两次。1 failed | chat_memory_utils.py 保留查询降级，answer_output.py 在更新时严格读取，失败暂停本次摘要。恢复后重放只生成和写入一次。更新已有 test_memory_cursor 的读取替身以核对严格模式，保留全部原断言。连同水位及原始记忆测试共 12 passed |
| SC-032 / TEST-032 · SPEC-011 · TASK-017 | S · `test_summary_stale_update` | 生成期间水位已推进，迟到摘要覆盖新值。加入正常增量对照后 1 failed、1 passed | 增量写按读取时的 source_message_ids 匹配原记录，不匹配则不插入副本。正常推进到 12，迟到更新写入零次。2 passed |
| SC-016 / TEST-016 · SPEC-006 · TASK-012 | E · `test_limit_preflight` | 0/13 与 7/0 均先进入查询图。2 failed、2 passed | retrieval_evaluator.py 在执行整批查询前检查两路实际 K，各题记录校验后的值。非法配置在图外拒绝，10/10 与 7/13 正常。4 passed，评测与检索回归 34 passed |

沿用既有节点防御、会话锁和失败出口。仅提取共用回答检查、复用每批 K 快照并整理测试夹具，无需改图或增加业务模块。本轮改动限于上表 5 个实现文件、E / S / D 三个测试文件和相关记录。首次交付的 33 个业务及测试文件在复验时按第三节算法重新计算，SHA-256 为 `a649950c932905b640ac81d9a98e2de9233742d750645e9f4319d42cb49b2d7b`。

### TASK-022 与 TASK-023

- 以第五节原脚本复验，运行前逐字核对代码。11 种组合全部符合预期，`Unmet checks []`，退出 0。清空仍为 503 后重试 200，代次 2，旧状态 404，旧流 delta / final 为 0 / 0。截断时同步与流式均 failed，助手写入和记忆调用为 0。读摘要超时与正常对照均只生成、写入各一次。两组非法 K 的向量化、检索和模型调用均为 0。
- 既有 69 项加本轮 15 项共 **84 passed，0 failed，0 skipped**，11.33 秒，退出 0。仍有第二节所述 1 条依赖弃用警告。沙箱限制曾导致 pytest 临时目录访问失败，该次不计业务结果。使用独立临时目录在沙箱外重跑全量，保留离线夹具及禁用追踪的环境设置。
- 按原配对命令复验，基线和修复版各完成 25/25 题，逐题耗时、条件、计量缺口见[配对记录末节](../evaluations/phase-1-baseline.md)。重新核对场景、测试函数、OpenSpec、链接、改动范围及受保护文件，结果见[交接](../STATUS.md)。
- Codex 执行修正与复验，另由只读代码复核检查 SC-033、SC-036、SC-016。没有独立人工审查。真实数据库、模型、检索质量、成本及上线资格仍待验证。没有授权或执行迁移、提交、推送、归档和下一阶段。

第二节设置环境变量后，本轮全量命令如下。

```powershell
$baseTemp = Join-Path $env:TEMP ('rag-phase1-' + [Guid]::NewGuid().ToString('N'))
& $py -B -m pytest -q -p no:cacheprovider --tb=short knowledge/test/query --show-capture=no --basetemp $baseTemp
```

### 边界与回退

- 校验通过后先停旧流，即便控制表实际未提交，旧流也可能已停止。继续使用原键和代次重试，已发至网络的内容无法撤回。
- 本次保留流式增量。异常终态前可能已展示正文，最终状态为失败。当前 ChatOpenAI 路径仅接受正常 stop 或没有结束标记的兼容消息，缺少标记时无法单凭正文识别截断。
- 已有摘要按原水位条件更新。首次创建仍依赖单进程同会话在途互斥，未验证多实例竞争。摘要更新失败不影响已完成的回答。
- 若发生回归，按第四节回退，优先停用受影响路径并保留访问限制。不得恢复残稿成功写入或越权访问。

## 七、页面功能交付与补充验收 · 2026-12-26

用户明确后续只在页面上试用功能。按[验收分工](../engineering/acceptance.md)，由 Codex 负责技术检查、启动环境、浏览器走查和记录，其余审批边界不变。

### 用户可以直接试

[打开本机验收页](http://127.0.0.1:18761/front/chat.html)。在用户电脑上已用独立服务打开干净会话。样例按钮只填入问题，点击发送或按 Enter 才提交。服务从本次启动起最多运行 24 小时，退出后测试记录消失。重新交付时由 Codex 恢复服务并复查地址。

| 操作 | 页面预期 |
|---|---|
| 选「多型号追问」发送，再选「补充 B2」发送 | 先只问 B 系列，再同时显示 A1 与 B2 的接口 |
| 选「模拟中断」发送，再选「单品查询」发送 | 先提示未完成，允许重试并正常回答 |
| 取消「流式输出」，选「资料不足」发送 | 直接看到资料不足，避免编造规格 |
| 发送「单品查询」后刷新，试试取消或确认清空 | 正常问答可恢复，取消保留记录，清空只作用于当前测试会话 |

本页使用实际聊天模板、FastAPI 查询路由、会话校验、LangGraph 固定四路调度、融合、重排降级和 SSE。页面标识与样例按钮由测试入口注入。商品提取、匹配、召回数据和回答均为模拟，控制表与消息为内存替身。关闭 Web 和长期记忆，外部 Markdown 脚本不加载，使用页面已有的纯文本回退。未挂载导入、业务库或真实模型。样例仅用于观察交互，无法评判自由问答质量、真实商品参数、长记忆或 B1 推理能力。

### Codex 核验记录

- 仅增加[测试入口](../../knowledge/test/query/phase1_preview.py)和[页面流程测试](../../knowledge/test/query/test_page_acceptance.py)。第六节的 33 个既有源码及测试文件逐个指纹相同。加入 2 个测试文件后按第三节算法计算 35 个文件的 SHA-256 为 `d4e258d2e1c14d39ec958d3afd45571d0e10c9813216b74d4a4231177dbce3eb`。
- SC-039 / TEST-039。原始模板无隔离标识，test_page_offline 先 1 failed，补入离线提示和资源限制后 1 passed。守卫在最初的请求中拦截 Mongo 客户端初始化，得到 503 以及隔离断言失败，未访问真实库。接入内存替身后首批流程 16 passed。该次初始化错误只反映验收环境准备。
- SC-022、SC-023、SC-024、SC-026、SC-036、SC-039 对应同号 TEST。test_preview_clarification、test_preview_outcomes、test_preview_recovery 与 test_preview_distinct_models 覆盖双模式、补充、空结果、未识别、中断后恢复、大小写和重复型号。空格分隔的 A1 B2 被样例识别器错误拼接，补充组先 1 failed、3 passed。限定去空格范围后整个文件 20 passed，10.60 秒。所有预期保留。
- SC-029、SC-030、SC-033 对应同号 TEST。test_preview_clear_and_isolation、test_preview_rejects_foreign_origin 通过。实测双客户端、跨来源、无效主机、独立 Cookie、旧键清空重试和新消息保留。测试实例显式禁止真实客户端。
- 按第六节命令完整运行 **104 passed、0 failed、0 skipped**，12.67 秒，退出 0，1 条已有依赖弃用警告。20 项均经本地测试接口执行，浏览器操作另列。未重复计入第五节脚本或配对回放。
- 单独启动临时服务，真实回环 HTTP 请求验证 5 轮查询、流的唯一终态、清空、同键重试及历史为空。浏览器实际点击 5 个样例，检查生成期间禁发、B2 补充、截断残稿消失、切换同步重试、空白拦截、Shift+Enter 换行、Enter 发送、刷新和取消清空。浏览器未发现警告或报错。确认清空的接口及结果在隔离 HTTP 客户端中验证。走查服务已停止，用户入口使用新进程。

### 另行记录的体验问题

1. 历史接口返回 ISO 时间文本，chat.html 的 formatTime 按秒数读取，转换失败后显示当前时间。浏览器里 23:25 的消息刷新后显示为 23:26。修复时应对 ISO 与旧秒数格式分别验证。
2. 正常问答和追问可以恢复。资料不足及中断提示刷新后消失，只剩原提问。独立顺序检查得到消息数量 2、3、4。若需要复原提示，应单独表示未完成或资料不足，并验证它们不会进入成功问答及摘要。

以上问题保留在页面验收记录中。SC-031 验证排序和角色，SC-036 禁止把残稿写成成功，SC-039 保护原接口与时序。此次没有修改生产页面、持久化契约或原验收条件。

### 由 Codex 复现

沿用第二节工作树、解释器和离线设置。在独立进程中运行测试入口，核实端口空闲和页面标识后再交付。如原服务已在运行，先确认归属再决定是否复用。不要在生产服务进程内加载测试替身。

```powershell
& $py -B -m pytest -q -p no:cacheprovider --tb=short --show-capture=no knowledge/test/query/test_page_acceptance.py
& $py -B -m knowledge.test.query.phase1_preview --port 18761
```

## 八、用户页面功能验收决定

**2026-12-27（北京时间）用户决定　通过 Phase 1。** 用户在第七节页面交付后回复“可以，继续下一步”。依据[验收分工](../engineering/acceptance.md)，结合第六、七节的技术复验，记录为本阶段功能验收通过。没有另行记录用户操作了哪些样例。

范围按[启动单 v1.1](phase-1-start.md)限定为本地实现及隔离工程行为。保留第七节的两项体验问题，真实业务库、模型与检索质量、生产性能和上线资格仍待验证。本次决定允许同步本阶段正式规格、归档及准备下一阶段的审批材料。未批准 Phase 2 实施、Git 提交、推送或发布。

归档前按第二、六节环境和命令以独立临时目录再运行查询回归，104 passed、0 failed、0 skipped，13.89 秒，退出 0，仍有 1 条既有弃用警告。35 个文件的指纹与第七节一致。复核原 408 处本地链接、30 组场景与测试函数、任务 15/15，OpenSpec 2.4.1 严格校验 2/2。

## 九、正式规格与归档 · 2026-12-27

OpenSpec 2.4.1 先执行 `validate --all --strict --no-interactive`，再执行 `archive establish-reliable-rag-baseline --yes`，结果为新增 10 项、修改 0、删除 0、重命名 0。见[归档提案](../../openspec/changes/archive/2026-12-27-establish-reliable-rag-baseline/proposal.md)和[任务](../../openspec/changes/archive/2026-12-27-establish-reliable-rag-baseline/tasks.md)。

| 同步后的正式规格 | 需求 | 场景 |
|---|---|---|
| [评测](../../openspec/specs/evaluation-baseline/spec.md) | SPEC-004 至 SPEC-005 | SC-010 至 SC-015 |
| [检索](../../openspec/specs/retrieval-baseline/spec.md) | SPEC-006 至 SPEC-009 | SC-016 至 SC-027 |
| [会话](../../openspec/specs/session-isolation/spec.md) | SPEC-010 至 SPEC-011 | SC-028 至 SC-033 |
| [交付](../../openspec/specs/query-delivery/spec.md) | SPEC-012 至 SPEC-013 | SC-034 至 SC-039 |

归档后首检发现 CLI 为四份新规格生成了用途占位符，第一次补写的中文说明仍不足 50 字。补充异常场景的用途后，严格校验 **5/5**，当时无活动变更。逐份核对正式需求区与归档增量正文一致，8 个归档文件除目录迁移引起的相对链接外与验收时一致。既有阶段治理规格、Phase 0.5 归档、业务文件、题集和暂存区未变。恢复入口见[交接页](../STATUS.md)。
