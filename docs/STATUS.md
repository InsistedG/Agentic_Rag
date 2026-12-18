# 项目交接

**2026-12-18 · Phase 0.5 已通过验收并归档 · 当前讨论 Agentic RAG 项目定位与整体架构**

| 恢复项 | 当前记录 |
|---|---|
| 原始工作树 | `shopkeeper_brain - 副本`，`codex/long-term-memory`，启动时 HEAD 为 `9917d82a6a91c4bd3545c312afefffcc54191647`，含既有未提交和未跟踪文件 |
| GitHub 基线 | [InsistedG/Agentic_Rag](https://github.com/InsistedG/Agentic_Rag) 的 `main` 独立起始，使用当前检出的分支与 HEAD 核实版本。禁止推送或合并含旧配置的历史 |
| 复核补充 | 用户要求后续业务开发采用 [统一编号](engineering/identifiers.md) 并纳入 Git 版本管理。当前流程场景、任务和复核项的对应关系见阶段记录第 5 节 |
| 实施依据 | 用户批准独立完成八项工程规范建设，范围见 [阶段记录](reviews/phase-0.5.md) |
| 生效规格 | [阶段治理](../openspec/specs/phase-governance/spec.md) · [验收决定及验证证据](reviews/phase-0.5.md) |
| 已归档 | [提案](../openspec/changes/archive/2026-12-18-establish-engineering-workflow/proposal.md) · [增量规格](../openspec/changes/archive/2026-12-18-establish-engineering-workflow/specs/phase-governance/spec.md) · [设计](../openspec/changes/archive/2026-12-18-establish-engineering-workflow/design.md) · [任务](../openspec/changes/archive/2026-12-18-establish-engineering-workflow/tasks.md) |
| 当前边界 | 无活动变更。用户已授权讨论项目定位和整体技术架构。尚无已接受的业务 ADR，Phase 1 未获实施授权 |
| 下一步 | 用实际产品问题确认首要用户、正确行为和成功指标，再比较方案。讨论结果经用户确认后再形成相应规格和启动材料 |

## 换会话时

1. 核对 [根指令](../AGENTS.md)、最新用户指令与上表中的阶段审批记录。无法确认批准时保留待审批状态。
2. 执行 `git status --short --branch` 和 `git rev-parse HEAD`。核对相关文件的实际差异，包括暂存区与未跟踪文件。历史 HEAD 仅标识基点。
3. 按 [工具说明](README.md) 查看活动变更和任务进度，找到最后一次验证证据。若任务打勾但证据缺失，先核实。若出现新冲突，保留用户工作并说明影响。
4. 交接时更新日期、阶段、分支、授权依据、变更链接、最后验证、待决项和允许的下一步。归档后将活动链接替换成实际归档路径。历史结论留在阶段记录，不依赖对话记忆。
