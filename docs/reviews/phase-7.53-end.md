# Phase 7.53 · 本机图谱与实测回放版本验收

2026-12-27，Codex 根据[受托范围](phase-7.53-start.md)复核并通过 SPEC-002、003 本地版本管理。对照[7.49 旧版本](phase-7.49-end.md)，只增加三份已验收的版本和一笔交接。开发目录、原始工作树和 GitHub 均保持原位。

## 本机版本

SC-006。沿用 1c9cea5a10c8589e718441059e1c9627cb1fca9e 为父版本。每个阶段在无共享对象的临时库中，按已核验的交付包重新对照基线与文件清单。经 SHA-256、逐文件比对和原有分支顺序核对。

| 阶段 | Git 树 | 文件 | 与上一版本差异文件 |
|---|---|---:|---:|
| 7.50 | `2332a7fbd1c669298d1272aade500889e97cb52f` | 885 | 19 |
| 7.51 | `f345829f9e6a76b870e6c66b31f5f89b87ff94fa` | 897 | 18 |
| 7.52 | `7b435110f78504446b80655a1f5235baba6adc6c` | 913 | 19 |

SC-007。恢复库通过 git bundle verify、git fsck --full、工作区检查、完整文件与父链比对。OpenSpec 严格 63/63。复核 1978 处链接和 308 个场景与任务的对应。按[工程命令](../engineering/agent-checks.md)使用隔离解释器，选择 knowledge/test/query 下匹配 `^test_(bge_|table_|manual_comparison_|graph_|import_|session_|manual_table_|manual_objection_|workbench_sessions|series_delivery).*\.py$` 的 39 份测试，1686 项通过，24.73 秒，1 条 AnyIO 弃用提醒。冻结文件指纹与两次传输对照见[页面验收](phase-7.52-end.md)。

SC-008。两个聊天启动器 --check 通过，另外核对导入和对照页的回环端口、HTTP 正文与合成标识。五页与使用限制见[运行架构](../architecture/local-agent-runtime.md)。独立 Phase 4 的 TASK-065 仍待验。没有切换默认查询图。浏览器页面没有在线模型或真实写入。

SC-009。最后一笔只允许根目录和 docs 两份 README、运行架构、状态、本阶段启动单和验收单。最终版本再次核对六个文件差异、恢复树、全部文件与隔离专项，均通过后方可新建本地引用。保留历史版本和开发分支，无推送。

## 离线恢复

本机分支为 `codex/agentic-rag-graph-verified`。在开发根目录执行，目标使用未占用的新目录。

```powershell
$bundle = (Resolve-Path -LiteralPath 'knowledge/temp_data/delivery/phase-7.53/agentic-rag-7.53.bundle').Path
$target = Join-Path $env:TEMP ('agentic-restore-' + [Guid]::NewGuid().ToString('N'))
git clone --branch codex/agentic-rag-graph-verified --single-branch -- $bundle $target
if ($LASTEXITCODE) { throw '版本恢复失败' }
git -C $target fsck --full
git -C $target status --short --branch
git -C $target log -4 --oneline
git -C $target diff --name-only HEAD~1 HEAD
```

预期在上一核验提交后有四笔新记录，最后一笔仅六份交接文档。完整包不提供运行环境、权重、业务资料与存储服务。合成实测回放只需准备离线测试环境。历史说明中有本机路径，不对外发布。
