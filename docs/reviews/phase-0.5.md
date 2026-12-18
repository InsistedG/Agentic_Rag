# Phase 0.5 · 工程规范建设验收单

**2026-12-18　Phase 0.5 正式验收通过。** 本页第 1 至 4 节保留 12 月 15 日的实施方自检记录。编号和版本管理的补充复核见第 5 节，最终决定和归档证据见第 6 节。

## 1. 启动依据与范围

用户在本次会话中选择阶段审批、严格 TDD、长期维护文档、轻量 OpenSpec 和双节点审批，随后授权独立完成工程规范建设。启动依据为当时列出的八项工作。首次建立模板，故在此据实补录启动记录，用户未逐项审批新文件正文。

工作树为 `shopkeeper_brain - 副本`，分支 `codex/long-term-memory`，基点 `9917d82a6a91c4bd3545c312afefffcc54191647`。启动时已存在已暂存、未暂存、未跟踪文件和一条工作树缺失路径。不得通过重置或清理工作树撤回本次变更。

**非目标**　无业务 ADR 决策、产品功能开发或缺陷修复。未接入模型或数据服务，未建立 CI 强制拦截，未选择记忆框架。识别的问题保留为风险。

## 2. 交付对照与文件清单

| 批准项 | 任务 | 交付文件 | 自检判据与结果 |
|---|---|---|---|
| 0.5.1 | 1.1 | [AGENTS.md](../../AGENTS.md) | 已按 FastAPI 路由、两张图、存储工具、评测与测试入口复核。移除过时占位描述和明文凭证 |
| 0.5.2 | 1.2 | [项目配置](../../openspec/config.yaml) 和下列变更文件 | 官方默认 schema，四份规划材料可读，严格校验通过 |
| 0.5.3 | 1.3 | [ADR 索引](../adr/README.md)、[决策模板](../adr/template.md) | 明确最终决策人、代价、复审、替代和回退。未代替用户接受决策 |
| 0.5.4 | 1.4 | [导航](../README.md)、[PRD](../prd/README.md)、[路线图](../roadmap/README.md) | 可追踪现有场景、未决问题及授权边界 |
| 0.5.5 | 2.1 | [严格 TDD](../engineering/tdd.md) | 规定有效失败、最小实现、重构、例外和回归证据。离线命令可运行 |
| 0.5.6 | 2.2 | [评测与基准](../evaluations/README.md) | 已核对候选题集数量和摘要、执行器会话风险、质量、性能及成本口径 |
| 0.5.7 | 2.3 | [启动模板](start-template.md)、[验收模板](end-template.md)、本记录 | 两次用户决定分开记录。未预填用户验收结论 |
| 0.5.8 | 2.4 | [状态与交接](../STATUS.md) | 可按文档恢复当前变更、核对工作树与待决事项，停止在验收节点 |

变更名为 `establish-engineering-workflow`。归档保留 [元数据](../../openspec/changes/archive/2026-12-18-establish-engineering-workflow/.openspec.yaml)、[提案](../../openspec/changes/archive/2026-12-18-establish-engineering-workflow/proposal.md)、[设计](../../openspec/changes/archive/2026-12-18-establish-engineering-workflow/design.md)、[流程增量规格](../../openspec/changes/archive/2026-12-18-establish-engineering-workflow/specs/phase-governance/spec.md)、[任务清单](../../openspec/changes/archive/2026-12-18-establish-engineering-workflow/tasks.md)。另有官方初始化的 `openspec/specs/.gitkeep` 与 `openspec/changes/archive/.gitkeep`。首次交付共修改 1 个已有文件，新增 19 个文件，含两个目录占位文件。原 AGENTS.md 及 docs 目录在启动时即未被跟踪。

## 3. 验证证据

本阶段没有应用行为变化，业务 RED / GREEN / REFACTOR 不适用。先检查工程材料缺项，再复查结构和实际命令。以下为执行方自检，未经过独立第三方评审。

| 检查 | 实际结果与边界 |
|---|---|
| 初始检查 | 18 个预期内容文件中缺 17 个，旧入口含占位模块描述。初始化空 Change 时，严格校验按预期因缺少增量规格失败 |
| OpenSpec | Node.js 24.14.1，npm 11.11.0，官方 CLI 2.4.1。使用项目级配置与默认 `spec-driven`，初始化选择 `--tools none`，不安装编辑器技能。严格校验通过 1 项，失败 0 项。识别 3 条流程要求、9 个场景，四类产物规则与 apply / archive 指引可读 |
| 文档复核 | 18 个内容文件齐全，16 份 Markdown 中 89 个本地链接均可解析。检查代码围栏、约定字段、乱码和敏感配置模式。核对 ADR 替代流程和两次审批状态。修正了 TDD 指南中未明确写出的弱化断言禁令 |
| 业务回归 | 按 [TDD 文档命令](../engineering/tdd.md) 运行 `knowledge/test/query`，退出码 0，10 passed，耗时 8.54 秒。仅为已有记忆和降级测试 |
| 数据核对 | 本地读取混合题集 25 条，SHA-256 与 [评测说明](../evaluations/README.md) 一致。未运行 RAGAS、集成或性能测试，不能得出质量收益 |
| 工作树保护 | 对 Git 列出的 848 条受保护路径做前后比较，847 份现有文件按内容计算 SHA-256，另 1 条已缺失路径保持缺失。汇总摘要一致，原暂存状态保留 |

保护范围为 `knowledge/`、`scripts/`、`docs/plans/`、原 Phase 0 报告、根 main.py、.gitignore、CLAUDE.md 和既有 .claude 设置的已跟踪及非忽略的未跟踪路径。不读取被忽略的密钥或整个虚拟环境。按路径排序，逐行组合文件摘要和相对路径，缺失文件记为 missing。汇总 SHA-256 为 `FB138A92C9C17442E66464FD0C188AC6BCAB32600232DD12303FBC10E815DD98`。

### 归档前的交接演练

以下命令记录变更仍在活动目录时的演练。归档后复核请使用第 6 节的命令。

```powershell
git status --short --branch
git rev-parse HEAD
$change = 'establish-engineering-workflow'
& $os validate --all --strict --no-interactive
& $os status --change $change
& $os instructions apply --change $change --json
& $os instructions archive --change $change --json
& $os list --specs
```

演练中观察到规划齐全时任务可为 0/8。实施任务全部完成时，活动变更仍保留，正式规格尚空。此处的 `instructions archive` 只读取指引。当时未执行归档或独立新会话接管。

## 4. 偏差、风险和回退

- **工具边界**　只用官方 CLI、Markdown 和项目规则。CLI 检查结构，无法强制先写测试或验证用户身份与批准。当前依赖执行者遵守规则和用户复核。
- **环境边界**　工具位于 npm 缓存。清理缓存或换机后按导航准备同版本。未修改全局工具配置或 Python 依赖。
- **存量风险**　原工作树受跟踪的 CLAUDE.md 仍有旧凭证配置示例，本次未修改。若含有效凭证，应另行评估清理与轮换。后续建立的 GitHub 基线排除了该文件和原仓库历史。
- **回退**　先核对本清单与后续编辑，保留所有他人改动。仅撤回本阶段新增内容，逐段恢复必要的旧入口约定，禁止恢复明文凭证。若已有后续 Change，先评估其引用关系。

## 5. 编号与复核补充记录

2026-12-18 用户要求后续业务开发统一编号，并将工程资产纳入 Git 版本管理。前文保留 12 月 15 日首次交付时的检查范围和统计。此处按 [编号规则](../engineering/identifiers.md) 补充工程流程的对应关系。八项工作的来源为本页第 1 节的批准记录，无新增业务 PRD 或技术 ADR。

| 要求 | 场景 | 任务 | 检查 | 方法、观察与限制 |
|---|---|---|---|---|
| SPEC-001 | SC-001 | TASK-001、TASK-004 | TEST-001 | 对照根指令与路线图，业务方案仍为草案，未启动 Phase 1 |
| SPEC-001 | SC-002 | TASK-001、TASK-007 | TEST-002 | 核对启动依据、任务及审批模板，授权范围与用户决定分开记录 |
| SPEC-001 | SC-003 | TASK-001、TASK-003 | TEST-003 | 按变更已接受决定的情形走查 ADR 生命周期，须先复审，未实际替代 ADR |
| SPEC-002 | SC-004 | TASK-005 | TEST-004 | 对照 TDD 指南检查有效失败与回归字段。本阶段没有业务实现，不声称已执行新功能 TDD |
| SPEC-002 | SC-005 | TASK-006 | TEST-005 | 核对混合题集 SHA-256、评测门槛和会话隔离说明，未运行模型评测 |
| SPEC-002 | SC-006 | TASK-002、TASK-005 | TEST-006 | 执行 OpenSpec 严格校验、链接检查与离线回归，检查范围见第 3 节 |
| SPEC-003 | SC-007 | TASK-008 | TEST-007 | 按交接页核对分支、工作树和授权，推演状态冲突时暂停的步骤，未制造真实冲突 |
| SPEC-003 | SC-008 | TASK-007、TASK-008 | TEST-008 | 归档前核对 CLI 和交接页，8 项任务完成后仍保留活动变更，直至用户授权验收 |
| SPEC-003 | SC-009 | TASK-007、TASK-008 | TEST-009 | 验收后复核正式规格、归档路径和交接页。只开始定位与架构讨论，Phase 1 未启动 |

## 6. 第二次审批

**2026-12-18　通过。** 用户明确授权正式通过 Phase 0.5 并完成 OpenSpec 归档。验收范围为八项工程规范、统一编号与 Git 版本管理。核对版本为原始工作树的 `e88c35c` 和 [GitHub 基线](https://github.com/InsistedG/Agentic_Rag/commit/284d14e06fd5e30b38d58fc41bbda42599e411d6)，两份活动变更的 Git 目录对象一致。

用户同时授权开始讨论 Agentic RAG 的项目定位和整体架构。业务方案、架构决策和 Phase 1 实施仍须另行确认。

### 归档结果

| 检查 | 2026-12-18 复核结果 |
|---|---|
| 合并和归档 | OpenSpec 2.4.1 已创建 [阶段治理正式规格](../../openspec/specs/phase-governance/spec.md)。[归档目录](../../openspec/changes/archive/2026-12-18-establish-engineering-workflow/) 的 5 个文件与归档前内容一致，当前没有活动变更 |
| 规格和编号 | 除规格标题和用途外，3 条要求与 9 个场景的正文逐项一致。8 项任务与 9 个检查编号均能反查。正式规格和归档严格校验各通过 1 项，无失败 |
| 交接 | 已更新状态页与路线图，检查两个工作树内的相对链接。原始工作树与 GitHub 基线独立维护，归档未合并旧历史 |
| 离线回归 | 两个工作树分别按第 3 节所列查询回归范围运行，各通过相同的 10 项测试。复用同一 Python 环境，核对导入路径归属。未运行外部服务、模型评测或基准测试 |

按 [文档导航](../README.md) 取得 `$os` 后，可在仓库根目录复查生效规格和归档状态。

```powershell
& $os list
& $os list --specs
& $os validate --all --strict --no-interactive
& $os validate --archived --strict --no-interactive
& $os show phase-governance --type spec
```
