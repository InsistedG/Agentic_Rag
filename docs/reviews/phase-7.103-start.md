# Phase 7.103 · 将上一阶段的 35 片合成手册与逐轮验收保留为可直接复跑的仓库专项

2026-12-27，Codex 依据[委托](delegation-2026-12-27.md)受托批准以下本地范围。用户未亲自验收。

[提案](../../openspec/changes/archive/2026-12-27-replay-manual-context-sessions/proposal.md) · [设计](../../openspec/changes/archive/2026-12-27-replay-manual-context-sessions/design.md) · [增量](../../openspec/changes/archive/2026-12-27-replay-manual-context-sessions/specs/manual-context-sessions/spec.md) · [任务](../../openspec/changes/archive/2026-12-27-replay-manual-context-sessions/tasks.md)

PRD-001 B1，ADR-006、007、008、010、012，SPEC-143，SC/TEST-459 至 461，TASK-524 至 527。

以上版 7.102 为父，增加本机 codex/agentic-rag-context-sessions-verified。仓库专项、历史负对照、双环境回归、OpenSpec 和空仓重放均须通过。不授予保留集和上线资格。

仅向现有离线查询套件添加一个测试文件及对应记录，不新增服务、端口、启动器、业务模块、依赖或上线门槛。使用 7.102 进程内实验的 7 个合成型号和 35 片独立资料，不改变已有冻结语料、金标、生产入口、页面或原有测试。无真实模型、用户数据或数据库访问。

预先固定名称、十进制原片号、标题和正文组成的行列表，按 UTF-8 JSON 的无额外空格、保留中文编码，SHA-256 为 9defda188d4e03d95d25133656bc835c647e642932e82587206164f56501c6ae。7 个型号每个 5 片，经实际 Markdown 分块、替身召回后由候选图自行核实，检索端不按频率选答案。打乱返回顺序不得改变结论和引用。直接原句、设备、ID 和结果的期望独立于候选服务。以旧版恢复仓验证测试确实能识别已知失误，不人为破坏当前源码。

D1 仅 75 Hz 待核，D3 两档待核，D2 和 D5 两档正常。每一顺序和传输的 8 题共 29 条引用，3 题无设备，5 题可重新查询。再经一段会话依次换频、撤旧、更正、重查与忘记，真实 SSE 终态交由现有 Node 页面脚本核查。回退为停用新增专项，固定实验的手工步骤保留。
