# Phase 7.30 · 运行架构和本机入口核对

2026-12-27，codex/agentic-rag，基点 5962915 加已验收的 7.29。依据[本次委托](delegation-2026-12-27.md)、[PRD-001](../prd/PRD-001-agentic-rag-product-assistant.md)、ADR-001 至 012、[阶段治理](../../openspec/specs/phase-governance/spec.md)和[独立重放方法](phase-7.26-start.md)，Codex 受托批准一次 SC-006 纯文档和交付检查。本阶段不改变任何行为、ADR、正式规格或历史归档。

根 README 未列单轮入口，路线图仍将已实施的隔离能力列作规划，架构目录保留 Phase 1 的基线图。新增 docs/architecture/local-agent-runtime.md 核实默认图、单轮、会话与恢复的真实依赖和停止条件。更新 README.md、docs/README.md、docs/architecture/README.md、docs/roadmap/README.md、docs/STATUS.md 及本阶段两张审核单，不重写旧时间线。

- SC-006。按真实入口核对四条路径和三个本机链接，核对 12 项决策的实现和限制，验证 Mermaid 语法与文件链接。只在项目外临时目录加载语法检查工具，不发送项目内容。
- SC-007。复核 Git 基线与实际改动，沿用 7.29 两套目录中的 5087 项与扩展 426 项证据。若业务源码、测试、数据和启动器指纹变动则重新验收。重放补丁、检查原始题集、核实当前两个启动器。原暂存区和原工作树不动。
- SC-008。记录本地通过和待验证的边界。交付包只在本机使用，不提交或外发。若链接、语法、检查或重放失败，修正本阶段相关文件并复查。需要回退时移除新增文档与导航段即可，7.29 仍可独立运行。
