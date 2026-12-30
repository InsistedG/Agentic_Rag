# Phase 7.49 · 本机交付和独立恢复

2026-12-27，Codex 受托复核[本机版本范围](phase-7.49-start.md)，按 SPEC-002、003 通过本地交付。无业务变更或数据库迁移。

## 范围核对

SC-006。沿用本机 31b2aeeac8a97f5a3efb54be012469bd14bed359。每次先按已核定的 SHA-256 核对交付 ZIP、清单与补丁，再从公开基点 5962915 重放文件。每笔提交都以前一阶段为父版本。核对全部工作文件、路径、指纹、树与暂存差异，编辑历史未混入原业务树。

| 阶段 | Git 树 | 文件 | 与上一阶段差异文件 |
|---|---|---:|---:|
| 7.44 | `4f347db851939e50b13a611bf5430cb90040a959` | 819 | 21 |
| 7.45 | `831e1c3d006bcbcb216155ea4c0aa0b43058e527` | 831 | 19 |
| 7.46 | `7c8212a5c8ea9a189f28df9221badf3df7d58ad2` | 843 | 16 |
| 7.47 | `63c46c6fc4a66df162d78ca5a098517671637e66` | 856 | 20 |
| 7.48 | `39119f7c3dfa1aaacde5add8b81de40248dd7ae8` | 870 | 20 |

SC-007。五阶段 bundle 经 git bundle verify、无远端及共享对象的空库恢复、git fsck --full、父链顺序、指纹与干净工作区检查。复核 1904 处链接、296 个场景到测试的映射，唯一未结为 TASK-065。OpenSpec 严格校验 60/60。在恢复目录用[隔离环境](../engineering/agent-checks.md)选取 knowledge/test/query 下文件名匹配 `^test_(bge_|import_|session_|manual_table_|manual_objection_|workbench_sessions|series_delivery).*\.py$` 的 28 份测试，1068 项通过，19.31 秒，一条 AnyIO 弃用警告。实测模型结果另见[五题及表格复验](../evaluations/phase-7.48-tables.md)。

SC-008。开发目录两个预览启动器的 --check 均通过。四个端口仅监听回环。导入页 GET 返回 200，交互验收见[导入状态](phase-7.47-end.md)。咨询页仍使用合成客户端，不加载表格实验。Phase 4 原页的浏览器策略限制未解除，仍留待验。无生产准入。

SC-009。交接版本只允许新增上述启动单、本验收单及更新两份导航和状态。交付时再验证空库恢复、五文件差异、源码一致性和隔离专项，全通过后才能新建本地分支。保留两处原工作树、索引、旧引用与远端。未推送。

## 离线提取

完整包存于开发目录 `knowledge/temp_data/delivery/phase-7.49/agentic-rag-7.49.bundle`。在开发根目录选用新的空位置。

```powershell
$bundle = (Resolve-Path -LiteralPath 'knowledge/temp_data/delivery/phase-7.49/agentic-rag-7.49.bundle').Path
$target = Join-Path $env:TEMP ('agentic-restore-' + [Guid]::NewGuid().ToString('N'))
git clone --branch codex/agentic-rag-manual-verified --single-branch -- $bundle $target
if ($LASTEXITCODE) { throw '恢复失败' }
git -C $target fsck --full
git -C $target status --short --branch
git -C $target log -6 --oneline
git -C $target diff --name-only HEAD~1 HEAD
```

预期在上一已验提交之后有六笔记录，末笔仅五个交接文件。依赖、模型、本机配置、真实商品数据均不随包提供。历史文件含本地路径，交付限本机使用。
