# Phase 2 启动单 · 给固定四路检索增加工具治理和证据池

**状态　已批准启动 · B 完整本地方案 · v1.0 · 2026-12-27**

## 一、本次需要决定什么

建议批准 **B，完整实施 16 项本地任务，在隔离页面验收，保持默认服务不变**。审批对象仅限此版本。你只需决定是否启动，交付时试用页面。Codex 负责准备环境、技术检查、故障复验和页面走查。

对 [B1 多商品兼容性问题](../prd/PRD-001-agentic-rag-product-assistant.md)，即使两台屏的参数都查齐，扩展坞的互斥限制仍可能决定整套方案。本阶段要证明同一片资料不会反复占位、来源不会因并发或重排丢失，给定一条关键限制时能在候选名额不足的情况下保护它。自动识别这条限制、规划补查和核验最终结论仍需后续阶段。

| 选项 | 本次交付 | 成本与约束 |
|---|---|---|
| A · 只做状态验证 | TASK-024 至 TASK-026，冻结对照、建立状态模型、检验合并。范围缩小时另行明确缩减后的验收表 | 较早验证并发模型，暂时无法通过完整页面验证工具治理和排序 |
| **B · 完整本地方案** | TASK-024 至 TASK-039，原图默认保留，隔离入口显式使用新路径。完成技术复验后，交付一页可试用的聊天界面 | 增加一套装配、状态校验与临时内存，需要两套对照和后续清理兼容层的决策 |
| 暂缓或修改 | 保留 Phase 1 和本提案，按意见再评审 | 无新增运行风险，也不引入后续规划依赖的检索契约 |

**选择 B 时一并确认的边界**

1. 只在受控本地验证入口启用候选。一次请求运行一套图。公共 API、默认服务和已有页面保持原状，关闭候选即可切回。保留固定四路、原分支名称、澄清直出与现有 SSE 正文增量。
2. 每个检索运行仅一个 root 任务、一轮，每路最多派发一次，合计最多 4 次，Web 默认关闭，不自动重试。复用当前 12 个工作槽与实际 K=10/10。多轮、多任务及已标注的反证仅作离线输入。真实模型、Token 和费用额度均未获授权。
3. 严格校验来源与拒绝规则。非法配置、越界补丁、同键冲突、失效代次、不可安全表达的过滤、坏响应和非有限分数按增量单测。普通输入按原基线逐题比对。候选若无法确认旧 KG 关系和跨快照片段的对应，则省略不明关系并单独记录。新增校验可能多读隔离控制表，单列计数，不得增加检索、生成或持久化写入。
4. 复用已有依赖，仅做本地脱敏计量和 OTel 字段映射。暂不安装 SDK、部署 Langfuse、接入业务库、模型或公网。没有数据迁移、清库、导入重建、Git 提交、推送及发布授权。

**非目标**　Phase 3 的规则与 LLM 路由、Fast Path、Planner 和动态 DAG，Phase 4 的事实评分、ReAct、重规划、Token 管理及核验后发布，后续 Mem0、Checkpointer、跨进程恢复与取消 API 均未纳入。本轮不改变历史显示与持久化契约。[Phase 1 验收单第七节](phase-1-end.md)的历史时间偏差和刷新后提示丢失继续列为已知限制。

## 二、材料与现状

- [Phase 1 通过与归档](phase-1-end.md)为前置。独立工作树 `codex/agentic-rag` 跟踪 `github/main`，HEAD 为 `596291512d501ca633f84f9c3893fff30e5e7056`。业务基线包括尚未提交的本地更改，不能根据 HEAD 还原。在准备本批材料前已有 34 个修改和 51 个未跟踪文件。原始副本的其他工作不在范围内。
- [PRD-001](../prd/PRD-001-agentic-rag-product-assistant.md) · [架构导读](../architecture/README.md) · [分阶段路线](../roadmap/agentic-rag-roadmap.md)。[ADR-002](../adr/ADR-002-agent-state-management.md)、[005](../adr/ADR-005-tool-registry-execution.md)、[006](../adr/ADR-006-evidence-pool-fusion.md)、[012](../adr/ADR-012-observability-evaluation.md) 原则已接受。现有 [SPEC-004 至 SPEC-013](../../openspec/specs/) 继续生效。新材料只申请分阶段落地，不替代已接受的 ADR。
- 活动变更 `introduce-governed-retrieval` · [提案](../../openspec/changes/archive/2026-12-27-introduce-governed-retrieval/proposal.md) · [技术设计与文件表](../../openspec/changes/archive/2026-12-27-introduce-governed-retrieval/design.md) · [任务](../../openspec/changes/archive/2026-12-27-introduce-governed-retrieval/tasks.md) · [逐项 TDD 计划和命令](../plans/2026-12-27-governed-retrieval.md)。
- 增量草案共 4 项能力、12 条需求和 36 个场景。[状态 SPEC-014 至 015](../../openspec/changes/archive/2026-12-27-introduce-governed-retrieval/specs/retrieval-state/spec.md) · [工具 SPEC-016 至 019](../../openspec/changes/archive/2026-12-27-introduce-governed-retrieval/specs/retrieval-tools/spec.md) · [证据 SPEC-020 至 022](../../openspec/changes/archive/2026-12-27-introduce-governed-retrieval/specs/evidence-pool/spec.md) · [兼容 SPEC-023 至 025](../../openspec/changes/archive/2026-12-27-introduce-governed-retrieval/specs/retrieval-projection/spec.md)。

## 三、实施和验证矩阵

每行关联 PRD-001。Q 表示 `knowledge/processor/query_process/`，N 和 R 分别为 Q 下的 nodes/ 和拟增 retrieval/，T 表示 `knowledge/test/query/`。计划涉及 7 个现有源码文件、8 个新增源码文件（含包入口）、9 个新增测试与体验文件、9 个文档及任务文件。表中省略 .py，操作明细和文档文件以[设计表](../../openspec/changes/archive/2026-12-27-introduce-governed-retrieval/design.md)为准。TEST 当前为待执行检查项，测试组对应执行计划中的 pytest 选择器。每个 SC 单独完成 RED、GREEN 和回归，已存在的等价特征先锁定。

| 任务 | 决策、需求、场景 | 操作与文件 | 依赖 | 验证 | 通过条件 |
|---|---|---|---|---|---|
| TASK-024 | ADR-002、ADR-005、ADR-006、ADR-012<br>SPEC-023、SPEC-024<br>SC-067、SC-071、SC-072 | 冻结 Phase 1 对照<br>T/phase2_fixtures、T/test_retrieval_equivalence | 批准启动 | TEST-067、TEST-071、TEST-072<br>测试组 baseline | 基线可单独重放，漏一行、改一个来源或多一次调用都会被发现。 |
| TASK-025 | ADR-002<br>SPEC-014<br>SC-040、SC-041、SC-042 | 建立候选状态边界<br>Q/state、`R/__init__`、R/contracts、T/test_retrieval_state | TASK-024 | TEST-040、TEST-041、TEST-042<br>测试组 state_boundary | 合法往返无损，非法输入在合并前被拒绝，状态不串用。 |
| TASK-026 | ADR-002、ADR-012<br>SPEC-015<br>SC-043、SC-044、SC-045 | 合并分支事件<br>Q/state、R/merge、T/test_retrieval_state | TASK-025 | TEST-043、TEST-044、TEST-045<br>测试组 merge | 24 种顺序一致，重放不重复计量，冲突稳定阻断。 |
| TASK-027 | ADR-005<br>SPEC-016<br>SC-046、SC-047、SC-048 | 校验四路声明与参数<br>R/contracts、R/registry、T/test_retrieval_tools | TASK-025 | TEST-046、TEST-047、TEST-048<br>测试组 registry | 非法参数整组拒绝，10/10 与 7/13 可分辨，公开查询只传两个业务参数。 |
| TASK-028 | ADR-002、ADR-005<br>SPEC-017<br>SC-049、SC-050、SC-051 | 预留额度与验证归属<br>R/merge、R/registry、R/executor、T/phase2_fixtures、T/test_retrieval_tools | TASK-026、TASK-027 | TEST-049、TEST-050、TEST-051<br>测试组 admission | 越权或重复启动为零，失败和超时不返还已用额度。 |
| TASK-029 | ADR-005<br>SPEC-018<br>SC-052、SC-053、SC-054 | 统一时限与资源回收<br>Q/base、N/web_search_mcp、R/executor、T/phase2_fixtures、T/test_retrieval_tools | TASK-028 | TEST-052、TEST-053、TEST-054<br>测试组 lifecycle | 以最早截止为准，资源不提前释放，迟到无效，清理一次。 |
| TASK-030 | ADR-005、ADR-006<br>SPEC-016、SPEC-019<br>SC-048、SC-055、SC-056、SC-057 | 适配现有检索节点<br>N/query_kg、N/web_search_mcp、R/contracts、R/adapters、T/phase2_fixtures、T/test_retrieval_adapters | TASK-029 | TEST-048、TEST-055、TEST-056、TEST-057<br>测试组 adapter | 真实节点被调用，结果可溯源，正常空和故障分开，Web 默认零连接。 |
| TASK-031 | ADR-002、ADR-006<br>SPEC-020<br>SC-058、SC-059、SC-060 | 建立运行内证据池<br>N/rrf、R/contracts、R/evidence、T/test_evidence_pool | TASK-026、TASK-030 | TEST-058、TEST-059、TEST-060<br>测试组 identity | 精确 ID、跨快照、同号异文、无地址和非证据全部符合要求。 |
| TASK-032 | ADR-006<br>SPEC-021<br>SC-061、SC-062、SC-063 | 按子任务融合与重排<br>N/rrf、N/rerank、R/evidence、T/test_evidence_pool | TASK-031 | TEST-061、TEST-062、TEST-063<br>测试组 ranking | 同路一票，任务独立，截断项不复活，异常有界降级。 |
| TASK-033 | ADR-006<br>SPEC-022<br>SC-064、SC-065、SC-066 | 验证全局候选覆盖<br>R/evidence、T/test_evidence_pool | TASK-032 | TEST-064、TEST-065、TEST-066<br>测试组 coverage | 上限 0 至 3 不超额，决定性限制受保护，无自动扩召。 |
| TASK-034 | ADR-002、ADR-005、ADR-006、ADR-012<br>SPEC-014、SPEC-015、SPEC-017、SPEC-023、SPEC-024<br>SC-042、SC-043、SC-049、SC-067、SC-072 | 装配候选固定图<br>Q/base、Q/main_graph、R/executor、R/projection、T/phase2_fixtures、T/test_retrieval_projection | TASK-030、TASK-033 | TEST-042、TEST-043、TEST-049、TEST-067、TEST-072<br>测试组 graph | 两条原图路径不变，默认关闭，重复派发为零，漏一个环节能被发现。 |
| TASK-035 | ADR-002、ADR-005、ADR-006<br>SPEC-019、SPEC-023<br>SC-057、SC-068、SC-069 | 核对交付与可见证据<br>Q/main_graph、N/rrf、N/rerank、R/projection、T/test_retrieval_projection | TASK-034 | TEST-057、TEST-068、TEST-069<br>测试组 delivery | 可见内容等于实参，终态唯一，故障不产生成功记录，旧流不串入新代次。 |
| TASK-036 | ADR-002、ADR-005、ADR-012<br>SPEC-015、SPEC-017、SPEC-024<br>SC-044、SC-051、SC-070 | 核对脱敏观测<br>R/executor、T/test_retrieval_projection | TASK-035 | TEST-044、TEST-051、TEST-070<br>测试组 observation | 合成标记泄漏和外部导出为零，接收失败不改变结果或计量。 |
| TASK-037 | ADR-002、ADR-005、ADR-006、ADR-012<br>SPEC-015、SPEC-022、SPEC-023、SPEC-024<br>SC-043、SC-066、SC-068、SC-071、SC-072 | 执行配对回放与全量技术回归<br>T/phase2_fixtures、T/test_retrieval_equivalence | TASK-036 | TEST-043、TEST-066、TEST-068、TEST-071、TEST-072<br>测试组 paired | 两侧各 25/25，差异符合预先声明的口径，旧测及新增测试无失败或跳过。 |
| TASK-038 | ADR-002、ADR-005、ADR-006、ADR-012<br>SPEC-023、SPEC-025<br>SC-069、SC-073、SC-074、SC-075 | 走查并交付隔离聊天页<br>T/phase2_fixtures、T/phase2_preview、T/test_phase2_page | TASK-037 | TEST-069、TEST-073、TEST-074、TEST-075<br>测试组 preview | 两种模式、局部故障和重试可用，回退无重放，页面标明模拟边界。 |
| TASK-039 | ADR-005、ADR-006、ADR-012<br>SPEC-024、SPEC-025<br>SC-070、SC-071、SC-072、SC-073、SC-074、SC-075 | 复核材料并提交阶段验收<br>文档、证据索引和任务记录 | TASK-038 | TEST-070、TEST-071、TEST-072、TEST-073、TEST-074、TEST-075<br>全量复核 | 36 个场景均有实际结论，技术未达标则报告阻断，达标后停在用户页面验收。 |

## 四、交付时你能试什么

**以下是拟交付的隔离体验，当前尚未实现。** Codex 先在独立进程确认模型、召回、存储、时钟与故障替身生效，并验证新图路径。再打开带明显模拟标识的干净聊天页，提供实际地址、有效时间和样例按钮。使用现有聊天模板，不要求你准备环境、看日志或核对技术材料。

| 操作 | 页面可见预期 | Codex 另查 |
|---|---|---|
| 问“A1 和 B 系列有哪些接口？”后补充“B2” | 先只追问 B，再显示 A1 与 B2 的接口，各出现一次 | 澄清零检索，向量和 HyDE 返回同片但不重复投票 |
| 问“A1 模拟单路超时”，再问“C1 有哪些接口？” | 前者仍有 A1 的有效资料，后者明确资料不足 | 超时分支迟到不生效，正常空不调用生成，不把超时当作产品不支持 |
| 试“A1 模拟全部失败”与“A1 模拟中断”，再问“A1 有哪些接口？” | 前两次可识别为未完成，最后一次能正常作答 | 流式与同步动作对应，残稿不写成功，按钮恢复，重试不复用旧结果 |
| 切换流式，刷新正常问答，取消或确认清空 | 正常记录可恢复，取消保留记录，确认只清当前测试会话 | 双会话隔离、旧流撤销、清空重试均单独核对 |

以上样例用虚构商品。页面复用真实 FastAPI、LangGraph 和消息时序，模拟模型、客户端与数据。双屏反证选择由 Codex 用带标签的合成案例检查，不把预设答案包装成模型推理。

## 五、技术门槛与停止条件

### 基线与比较口径

2026-12-27 在独立工作树按[已有命令](phase-1-end.md)复测，Python 3.12.8、pytest 9.0.3、LangGraph 1.2.2、Pydantic 2.13.3、FastAPI 0.136.1。**104 passed、0 failed、0 skipped，13.89 秒，退出 0**。既有 langchain-community 弃用警告 1 条。以下为当前事实和拟冻结输入，批准后在第一次改动前复核。

| 项目 | 值与限制 |
|---|---|
| 35 个既有业务及测试文件的聚合 SHA-256 | `d4e258d2e1c14d39ec958d3afd45571d0e10c9813216b74d4a4231177dbce3eb`，由 Phase 1 第七节确认 |
| 主图 SHA-256 | `a78e1859fa8ecd79c36cd1b0279b1924a0657199d37379e40a7a7f06546a96e2` |
| 提示文件 SHA-256 | `956defaaa08ea1704c4aea169030d4ec44f4c0a72193e065c54f00b2d603c980`，本阶段保持 |
| [原题](../../knowledge/evaluation/data/testset_mixed.json) SHA-256 | `5c8a209659d015f0387dfa6d61489947eeea70e1bc2b55c135389276c975d23b`，25 题、35 个大整数标识、32 个不同值。无真实索引映射 |
| 运行条件 | 单机独立进程，禁网络与外部追踪。初始 K=10/10、RRF 平滑常数 60、四路权重 1/1/0.7/0.7、RRF 上限 10，重排上限 10、下限 3、断崖相对值 0.25 和绝对值 0.5，上下文 12000 字符。Web 关闭。总截止 25 秒，向量和 KG 各 15 秒、HyDE 20 秒、Web 8 秒。作为离线受控值显式核对，不读取业务密钥 |
| 对照与故障组 | 以当前工作树的 Phase 1 图为对照，候选只改装配。两侧使用同一确定性商品、编码、模型、数据库和重排替身。每题独立作用域，奇数题先基线，偶数题先候选，每题两侧各执行一次。Web 在正常组仅核对图分支与跳过原因，许可组单独验证真实节点和模拟 MCP。故障、许可 Web、7/13、冲突、覆盖和极小预算另组验证，不计入 25 题正常分母 |

[Phase 1 回放](../evaluations/phase-1-baseline.md)曾直接替换四路节点。新对照保留原回归，另在客户端边界注入冻结返回，不能拿原报告当作新路径基线。逐题记录匿名题键、真实节点顺序、动作、状态、贡献、候选与可见证据、各类调用、缺失和时间。展示用的耗时由单调时钟另测，故障窗口用受控时钟。禁止改原题、重算基线来掩盖差异或把合成命中率当作真实质量。

### 硬性条件

| 检查 | 通过门槛 |
|---|---|
| 回归与证据 | 原 104 项及新增测试全部通过，零失败、零跳过，不削弱旧断言。36 个场景逐项给出可执行验证、实际结果与限制。缺一项不得通过相应技术验收 |
| 状态与计量 | 四路 24 种排列、不同分组与重复事件一致，同键冲突不得静默覆盖。每个授权实际派发至多一次，超额、重复扣费、不可用材料入池均为 0。取消、异常与超时后占用可按预期回收 |
| 取证 | 有效 ID 和次序完全一致，独立手算 RRF 绝对误差不超过 1e-12。合成三目标在容量 3 时全部覆盖，容量 1 优先留互斥限制。缺失、冲突和配额省略分别记录。只测候选选择 |
| 配对 | 两侧各 25/25 完成且有 25 对共同有效结果。逐题动作、候选 ID 及来源顺序、重排输入、实际入模文本、旧业务字段、模型与检索调用次数一致。允许差异仅为运行标识、时钟值、新增内部记录与明确单列的授权校验读数。并发节点比较同一拓扑和分支集合，非相依事件不要求墙钟顺序相同 |
| 隔离与交付 | 未授权连接、越权、撤销后泄漏、错误成功、重复写入、敏感诊断和真实外发均为 0。成功 SSE 终态恰好一次，撤销后旧流新发正文及终态均为 0。Codex 验证浏览器、HTTP、失败后恢复、回退和干净页面 |
| 成本与效果 | 记录独立构图、执行与总时长，样本量及 p50/p95、状态体积和内存峰值。无额外真实请求。外部评测未授权，三项真实 RAGAS 有效数各 0/25。真实质量、B1 成功率、生产时延、真实成本和上线资格保持待验证，离线耗时不设生产阈值 |

### 停止、回退与验收

任何硬性失败均须记录并复现。范围内按 TDD 修正后复验。发现越权、资料泄漏、不可控外发或无法确保单次派发时立即停用候选。需要调整接口、核心依赖、默认路径、审批边界或判据时暂停对应任务并复审。退出隔离宿主并恢复原图绑定，原样重跑基线。不得对已派发请求自动切图重试，不改历史数据、不清库、不重置工作树。

[严格校验](../README.md)使用 OpenSpec 2.4.1，已核对 5 份正式规格与 1 个活动变更，6/6 通过，规划材料 4/4，12 项 ADDED，实施 0/16。这些数字不代表候选通过测试。文件范围、依赖、风险和回退以[技术设计](../../openspec/changes/archive/2026-12-27-introduce-governed-retrieval/design.md)为准。实施完成后由 Codex 提交验收记录和可试用页面。用户确认通过后才合并增量与归档。

## 六、第一次审批

**2026-12-27 用户决定　B，完整批准 Phase 2。** 明确要求实施全部 16 项任务并严格执行 TDD。按第一节 B 与四项边界、第三节矩阵及第五节判据执行。按照既有分工，由 Codex 完成技术验收、边界测试、故障模拟、回归及独立模拟页面的打开和走查，用户负责功能体验与阶段确认。保留未授权项。
