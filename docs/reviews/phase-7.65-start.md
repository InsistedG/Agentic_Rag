# Phase 7.65 · 在本机真实规划页支持手写设备问题并先核对识别结果

2026-12-27，Codex 依据[委托](delegation-2026-12-27.md)受托批准以下本地范围。用户未亲自验收。

[提案](../../openspec/changes/archive/2026-12-27-confirm-local-device-questions/proposal.md) · [设计](../../openspec/changes/archive/2026-12-27-confirm-local-device-questions/design.md) · [增量](../../openspec/changes/archive/2026-12-27-confirm-local-device-questions/specs/local-device-confirmation/spec.md) · [任务](../../openspec/changes/archive/2026-12-27-confirm-local-device-questions/tasks.md)

PRD-001 B1、ADR-003、004、005、010、012，SPEC-105，SC/TEST-342 至 344，TASK-369 至 372。

按本机 7.64 分支为父，核对变更清单并恢复后允许新增 codex/agentic-rag-questions-verified 本机分支，不推送。

只给 18771 独立本机宿主新增 /front/ask.html 和无状态 POST /query/resolve。原五题页字节、/query 的五题限制、Qwen 输入指纹、模型参数、固定手册和默认应用不变。仅本机合成样例，无外联、持久化、业务数据或额外模型。

先用现有 B1Catalog 整句解析，再按完整有序 Intent 与五题比对。限 H1、D1/D2/D3/D5、S1 VGA 与 S2 HDMI、同时 1080p 75Hz，或按 A1、B2 顺序比较接口。禁止数量问题、附加要求、缺项和静默修正。冻结每题两种等义表达及至少 20 个反例，全部精确通过，拒绝时零生成、零检索。预检仅收同源有界纯文本，返回固定题号，不分配会话。页面显示将核验的原题，必须再次显式提交。实机同步及 SSE 各五题逐题与 7.63 终态和引文相同，走查拒绝、纠正和原页。单 GPU 仅在核对原临时服务身份和空闲后原址重启，不动其他进程。回退用 7.64 归档版本重启。
