# Phase 7.57 · 本机模型工作台恢复验收

2026-12-27，Codex 根据[启动范围](phase-7.57-start.md)受托核验。仅新增本地分支 codex/agentic-rag-bge-verified。上一个核验提交为 08433d3dd4e9e1d9348c2870245c9efad5443222。保留开发目录的工作树与索引，不推送远端。

## 本机版本与验证

SC-006。按 [7.53 完整包](phase-7.53-end.md)复原上一版本。每份已验 ZIP 按完整包 SHA-256、CRC、清单与补丁 SHA-256 核对。每次在独立临时库从 5962915 应用对应补丁。树与归档清单必须相同。新提交以先前核验版本为父节点。

|范围|归档后 Git 树|文件总数|比上次变化|
|---|---|---:|---:|
|[7.54 商品身份](phase-7.54-end.md)|abe14121d4a1c7620ef17b2504c0e6766418dc95|929|20|
|[7.55 实时重排](phase-7.55-end.md)|e34e14c11f41f7491b8a3abc5da3343c6647b1d0|944|21|
|[7.56 启动器](phase-7.56-end.md)|bdd1efeda4f4668e19450676e76c211b57d80177|956|21|

SC-007。三笔合并的完整包在无共享对象、无远端的空库恢复，核对全部模式、对象字节、工作区文件、父链、git fsck --full、2059 处链接、319 个场景、严格 OpenSpec 66/66。使用[工程环境](../engineering/agent-checks.md)选择 knowledge/test/query 内名称匹配下式的 65 份文件，首次 2794 通过，53.46 秒，1 条已有 AnyIO 弃用警告。此处使用离线替身，模型实测见 7.55 与 7.56。

`^test_(bge_|table_|manual_comparison_|graph_|import_|item_|session_|manual_table_|manual_objection_|workbench_|series_delivery|preview_).*\.py$`

SC-008。三个启动器 --check 返回 0，核实多轮、恢复、模拟单轮与实时重排。导入页与手册对照首页分别 HTTP 200，内容与模板渲染逐字节相同，分别为 20715、7662 字节。独立 Phase 4 原址 TASK-065 仍待验。生产准入保持关闭。

SC-009。最后一笔只允许两份 README、状态、运行架构、启动与验收共六份文件。交接后完整包仍须从空库恢复，复查全量指纹、父链、规格、工作区与同一专项。全部通过后才可新建本地引用。

## 离线还原

在开发目录运行。新目标不覆盖任何目录。恢复后应见四笔中文提交，最后一笔仅有交接文档。

```powershell
$bundle = (Resolve-Path 'knowledge/temp_data/delivery/phase-7.57/agentic-rag-7.57.bundle').Path
$target = Join-Path $env:TEMP ('agentic-restore-' + [Guid]::NewGuid().ToString('N'))
git clone --branch codex/agentic-rag-bge-verified --single-branch -- $bundle $target
if ($LASTEXITCODE) { throw '恢复失败' }
git -C $target fsck --full
git -C $target status --short --branch
git -C $target log -4 --oneline
git -C $target diff --name-only HEAD~1 HEAD
```

本机包不含用户配置、模型文件或虚拟环境。历史文档含本机路径，保留在本机。还原后按[模型说明](../engineering/agent-checks.md#本机实时重排)单独配置。已有服务不由新目录接管。
