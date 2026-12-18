# Shopkeeper Brain 工程导航

从 [当前状态](STATUS.md) 开始。先看用户批准了什么、上一次停在哪里，再按问题找到对应记录。

| 要回答的问题 | 权威来源 | 何时更新 |
|---|---|---|
| 现在允许做什么 | 用户指令和 [阶段记录](reviews/)，[交接页](STATUS.md) 提供索引 | 批准、暂停、退回、验收或交接时 |
| 为什么要做、哪些不做 | [PRD 与需求入口](prd/README.md) | 业务目标变化时 |
| 先做什么 | [路线图](roadmap/README.md) | 阶段依赖或范围获批变化时 |
| 哪些架构决定已经生效 | [ADR 索引](adr/README.md) | 用户决定接受、拒绝或替代时 |
| 当前契约和本次差异 | [正式规格](../openspec/specs/) 与 [活动变更](../openspec/changes/) | 先写增量，验收后合并并 [归档](../openspec/changes/archive/) |
| 代码现在如何运行 | [源码入口](../AGENTS.md) 和实际工作树 | 入口或依赖变化时 |
| 如何从需求追到验证证据 | [统一编号规则](engineering/identifiers.md) | 立项、拆分任务、补充测试与归档时 |
| 如何证明交付合格 | [TDD](engineering/tdd.md)、[评测](evaluations/README.md)、[验收记录](reviews/) | 每个可验证行为和阶段结束时 |

## 一次变更怎么走

1. **提案**。查看正式规格与活动变更。先读相关源码，复用已有能力名。记录为何变更、影响和非目标。涉及长期架构取舍时提交 [ADR](adr/template.md)。
2. **审议**。增量规格描述行为及场景，设计说明实现取舍，任务给出小步验证。一个阶段可包含多个独立 Change。用 [启动单](reviews/start-template.md) 一次提交所有相关材料，注明版本或差异范围。
3. **实施**。用户明确批准后按任务验证。既有行为第一次纳入规格时先核实源码和真实期望。无正式规格的新能力用 `ADDED`。修改已有需求用 `MODIFIED` 并保留完整有效场景。纯整理或修复已有明确契约时按影响保留测试和记录，无需编造增量。
4. **验收**。逐条核对场景、任务和证据，提交 [验收单](reviews/end-template.md)。验收前保留活动变更。验收后检查合并结果、正式规格、归档链接和状态页，再等待新授权。

## OpenSpec 操作

使用 [官方 CLI](https://github.com/Fission-AI/OpenSpec) 和 [项目配置](../openspec/config.yaml)。版本 2.4.1 需要 Node.js ≥ 22.20.0。仓库只使用 CLI，不依赖全局安装、斜杠命令或编辑器插件。已经初始化的副本不重复运行 init。

在仓库根目录使用 PowerShell。新环境没有工具缓存时，联网准备一次。已有缓存可跳过此步。

```powershell
$env:OPENSPEC_TELEMETRY = '0'
$env:DO_NOT_TRACK = '1'
npm.cmd exec --yes --ignore-scripts --registry=https://registry.npmjs.org --package=@fission-ai/openspec@2.4.1 -- openspec --version
```

本机可用下列方式从 npm 11 工具缓存离线调用，缓存标识由 npm 返回。若本地已有同版本的独立 CLI，可直接将 `$os` 指向可执行文件。

```powershell
$env:OPENSPEC_TELEMETRY = '0'
$env:DO_NOT_TRACK = '1'
$match = npm.cmd cache npx ls | Select-String '^([a-f0-9]+): @fission-ai/openspec@2\.4\.1$' | Select-Object -First 1
if (-not $match) { throw '请先准备 OpenSpec 2.4.1' }
$cacheId = $match.Matches[0].Groups[1].Value
$os = Join-Path (npm.cmd config get cache) "_npx\$cacheId\node_modules\.bin\openspec.cmd"
& $os --version
& $os list
& $os list --specs
& $os validate --all --strict --no-interactive
```

针对 [交接页](STATUS.md) 指定的活动变更，将其名称赋给 `$change` 后只读检查。

```powershell
& $os status --change $change
& $os show $change --json --deltas-only
& $os instructions apply --change $change --json
```

`status` 反映规划材料是否齐全，`instructions apply` 的 progress 反映任务勾选，`validate` 检查规格结构。三者都不验证业务效果或用户授权。创建新变更时使用 `& $os new change $change`，仅在用户正式验收后执行 `& $os archive $change`。归档前后对比需求与场景，复查归档结果并重新严格校验，发现差异时先保留证据再处理。

## 历史资料

[Phase 0 审计](SHOPKEEPER_BRAIN_2.0_IMPLEMENTATION_PLAN.md) 保留当时的观察和建议。[旧记忆设计](plans/2026-06-15-long-term-memory-design.md) 与 [旧实施方案](plans/2026-06-15-long-term-memory-implementation.md) 供溯源。引用历史材料时标明日期，执行前复核源码、风险和当前授权。
