# Phase 7.45 · 明确标注屏幕端口

2026-12-27，Codex 根据[本轮委托](delegation-2026-12-27.md)独立复审并批准。开发树 codex/agentic-rag，基线 5962915。PRD-001 B1，沿用 ADR-003、004、007、008、010。已核对编号和原有整句、目录、会话、原片规则。未调整默认查询图。

[提案](../../openspec/changes/archive/2026-12-27-bind-explicit-display-ports/proposal.md) · [设计与回退](../../openspec/changes/archive/2026-12-27-bind-explicit-display-ports/design.md) · [增量规格](../../openspec/changes/archive/2026-12-27-bind-explicit-display-ports/specs/explicit-display-ports/spec.md) · [逐项任务](../../openspec/changes/archive/2026-12-27-bind-explicit-display-ports/tasks.md)

## 复现与任务边界

在禁网解释器，单轮与多轮对「H1 通过 D2 同时连接 S1 和 S2，1080p 75Hz 可行吗？」进入核验，改用「S1（VGA）和 S2（HDMI）」或「S2(HDMI) 和 S1(VGA)」均要求澄清。错位、单边标注、无标注倒序也澄清。前三种应等价，后三种必须继续拒绝。

先加失败测试，再修复共享 knowledge/processor/query_process/agent/routing.py。多轮澄清提示限定在 knowledge/test/query/memory_samples.py。用户可见提示限 knowledge/api/agent_workbench.html 和 knowledge/test/query/memory_lab.html。新增四份测试均在 knowledge/test/query。更新 docs/architecture/local-agent-runtime.md、docs/README.md、docs/STATUS.md、docs/reviews/phase-7.45-end.md 和 OpenSpec。保持页面已有按钮、自动填充及默认输入不变。

## 冻结判据

按 H1 经 D1 至 D5 接 S1 VGA 与 S2 HDMI、1080p 75Hz，依次预期 no、yes、unknown、no、conflict，原片数 4、4、3、4、5。D2 接 S5 VGA 和 S6 HDMI 应为 yes，4 条原片包含两轮补查。单轮两种传输均对照无标签版本，明确补充和不合法输入不应增加调用。多轮检查先问后补、条件更正、重复取证、错误输入清空旧目标及不同会话隔离。真实页面在原有合成预览地址体验，更新前检查进程归属和在途连接。两套目录基础、插件与规格均需过关。只验证合成目录，生产准入关闭。
