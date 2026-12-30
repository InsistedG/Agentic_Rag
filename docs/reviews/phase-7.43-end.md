# Phase 7.43 · 本机 Git 交付复核

2026-12-27，Codex 依据[启动范围](phase-7.43-start.md)受托核验，沿用 SPEC-002、SPEC-003。只涉及本地版本与说明。没有变更业务、测试、正式规格或架构。各阶段的技术限制保持有效。

## 版本与证据

- SC-006。以独立基线 596291512d501ca633f84f9c3893fff30e5e7056 为父版本。该基线共两笔公开历史，不含另一工作树的早期分支。7.41 的累计快照 9f993352e342ff7f220aa8c29a71fe08ae3dfd70 对应 786 个文件。7.42 的实测快照 1ad6a424af8565cc947d938ecbd5a24529e6c0ee 对应 801 个文件，Git 树 e39cc35ad3aff95ec49f965f94e93bc363aa62fd。两次均按受控清单核对全部文件，检查差异、敏感配置和忽略目录。全部 knowledge 下文件与 7.42 的完整回归重放一致。7.40 的修复已包含在累计版本中。
- SC-007。单独导出 7.42 完整 bundle，在无远端、无共享对象的空库执行 git bundle verify、按分支取回、git fsck --full、Git 树和 801 份工作文件的 SHA-256 比对。全部通过。恢复树运行 OpenSpec 严格校验 55/55。隔离 pytest 选择 test_bge_device、test_bge_cases、test_bge_probe、test_bge_replay、test_series_comparison、test_series_delivery、test_manual_notice_scope、test_manual_objection_delivery、test_manual_action_order、test_hertz_delivery 和 test_hertz_dissent 共 465 项通过，7.66 秒，1 条既有 AnyIO 警告。测试前后均无差异。真实权重结果参见 [Phase 7.42](../evaluations/phase-7.42-bge.md)。
- SC-008。两个启动器的 --check 均通过，服务在开发目录运行。恢复版本不含解释器、模型缓存、SQLite 插件或启动器的本机配置。独立 Phase 4 页面 TASK-065 因原地址被内置浏览器拒绝继续待验。合成资料结果不代表真实商品质量。
- SC-009。受托通过本机恢复与版本管理。最终仅另存交接文档，再校验新包、文件列表和指纹。本机引用为 codex/agentic-rag-verified。原工作树、开发分支和 GitHub 不切换或覆盖。未进行外部发布。不得将本机路径和旧历史直接发往远端。

## 重新打开

当前交付可直接从本地分支在空位置新建工作树，无须移动原工作树。完整包位于开发工作树 knowledge/temp_data/delivery/phase-7.43/agentic-rag-7.43.bundle。若要在另一目录离线复原，先准备一个不存在的目标目录名，并将 $bundle 指向上述文件的绝对路径。

```powershell
git clone --branch codex/agentic-rag-verified --single-branch -- $bundle $target
if ($LASTEXITCODE) { throw 'restore failed' }
git -C $target fsck --full
git -C $target status --short --branch
git -C $target log -3 --oneline
```

预期分支有三笔本地新增记录，最后一笔只包含五份交接文档。命令不会改动已有目录。仅恢复代码和文档，运行环境见[工程说明](../engineering/agent-checks.md)。包内的本地路径只作历史信息。
