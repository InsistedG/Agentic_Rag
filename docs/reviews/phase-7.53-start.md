# Phase 7.53 · 本机图谱与实测回放版本

2026-12-27，Codex 根据[本次委托](delegation-2026-12-27.md)和用户纳入 Git 的要求，按[前次本机版本范围](phase-7.49-start.md)单独受托批准。沿用 SPEC-002、003，无业务或架构变更。只在原核验提交 1c9cea5a10c8589e718441059e1c9627cb1fca9e 后记录 7.50 至 7.52 与本次交接。新建本地 codex/agentic-rag-graph-verified，不移动任何原引用，不推送或合并，不更改原工作树与开发目录暂存区。

## 范围和判据

- SC-006。以三个已核验的 ZIP、完整文件指纹及 Git 树为准，逐笔在独立临时库重放。排除工作数据、环境和本机配置。核对上一提交、版本与路径范围，确保没有混入其他历史。
- SC-007。完整 bundle 在无远端、无共享对象的空库恢复，核对文件、顺序、指纹、工作区、git fsck --full、OpenSpec、链接和编号。复跑模型探针、图谱、导入、手册回放、会话与 B1 专项。独立核对冻结输入的指纹。
- SC-008。核实五个用户入口、只读页文案和能力边界。保留 Phase 4 原页面待验事项。恢复目录不得另开现有端口。
- SC-009。最后一笔只允许修改根和 docs 两份 README、docs/STATUS.md、docs/architecture/local-agent-runtime.md、docs/reviews/phase-7.53-start.md 与 phase-7.53-end.md。最终恢复同样进行隔离验证。只在目标分支不存在且全部门槛通过后新增引用。本机保留 ZIP 和完整 bundle。失败时保留全部现有版本，不作清理和强制切换。
