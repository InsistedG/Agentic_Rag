# Phase 11 · Agent 决策质量与推理效率优化

2026-12-29。用户明确启动，沿用[本次审核委托](delegation-2026-12-27.md)以及真实集成阶段追加的 DeepSeek Flash、本地 BGE、VMware 和合成手册测试授权。Codex 办理两个节点，不代表用户亲测。codex/agentic-rag 基点 596291512d501ca633f84f9c3893fff30e5e7056，初始状态含分支行 1493 行。

[Phase 10 结果](../evaluations/phase-10-live.md) · [提案](../../openspec/changes/archive/2026-12-29-tune-live-decisions/proposal.md) · [规格](../../openspec/changes/archive/2026-12-29-tune-live-decisions/specs/live-decision-quality/spec.md) · [设计和预登记](../../openspec/changes/archive/2026-12-29-tune-live-decisions/design.md) · [逐项任务](../../openspec/changes/archive/2026-12-29-tune-live-decisions/tasks.md)

受托启动 PRD-001 B1、ADR-003 至 012、SPEC-148 至 151 下 TASK-568 至 575。按 SC-498 至 505 执行严格 TDD。先冻结分组和评测协议，独立选题后在实测前固定题集及目录指纹。优化双商品取证、决策与推理开销，不以跳过核验提速。备选逐商品初选可降低耦合，仍用作对照与预算不足回退。合批存在跨商品混淆风险，逐槽验证，异常拒绝。页面只增加离线评测报告，可看同题重复与过程差异。原真实手册页保留默认。无公开契约、身份、依赖、数据迁移或生产配置变更，不提交推送。


## 留出运行前冻结

已完成开发组和专项检查。H04 两版都在补查后命中，候选调用 6 次，当前版 8 次。H08 两版均通过，H11 仅候选通过。原文 H07 三次拿到摘录但均未命中要求的关键片语，上轮未分类的执行失败没有复现。保留旧题结果。候选不再更改。

- 新留出共 20 题 14 款，题集 SHA-256 为 dcd2793f99b41c33cc035a247567fa4043a517828896bd11b1186b58816b3143。261 片目录 84abec3aa1dd02f3af69fcf4dc16179d53507af61f1dad17ec4e2dee6673383d，236 个唯一归属 a170272a3cfdfa4849b4afcbba2cf028e294026f7d982e04ed940e4f7cda1bdf。候选实现与选题分工，未对留出输出调参。
- 文件 SHA-256 前 16 位依次为 live_agent.py 50e557369e15b541、live_evidence.py 0b146f51d0679215、live_manual_service.py 600ef55b69288d94、live_decisions.py 5655e12dacf45768。评测和门槛拆到 decision_benchmark.py 8a962acf61a64ed4、decision_metrics.py 3ef7a4fb01a279b2，校准 live_calibration.py 2851917adcf3ee24，业务探针 live_phase11_probe.py f117a41f7aa64b94。另复用旧探针抽出的只读查询。裁判接线与本次实际产物指纹在业务批次结束后绑定。
