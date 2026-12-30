# Phase 7.64 · 检验同一组设备改变刷新率后能否重新取证

2026-12-27，Codex 依据[委托](delegation-2026-12-27.md)受托批准以下本地范围。用户未亲自验收。

[提案](../../openspec/changes/archive/2026-12-27-evaluate-display-mode-grounding/proposal.md) · [设计](../../openspec/changes/archive/2026-12-27-evaluate-display-mode-grounding/design.md) · [增量](../../openspec/changes/archive/2026-12-27-evaluate-display-mode-grounding/specs/display-mode-grounding/spec.md) · [任务](../../openspec/changes/archive/2026-12-27-evaluate-display-mode-grounding/tasks.md)

PRD-001 B1、ADR-005、006、007、010、012，SPEC-104，SC/TEST-338 至 341，TASK-364 至 368。

只在独立实验进程运行，禁用外联和业务配置。按本机 7.63 分支为父，核对变更清单并恢复后允许新增 codex/agentic-rag-modes-verified 本机分支，不推送。

以 7.63 为基线，在已有独立 Milvus Lite 实验命令增加显式选项 --modes。继续使用同一份冻结的 45 片手册、BGE-M3、BGE 重排、真实 Agent 图和两种交付。原题原金标不动，新增四个 1080p 60Hz 合成对照。只改变条件，采用 SamplePlanner 消除生成差异。保留 18770、18771 与默认服务、规划、排序、阈值、权限和模型加载方式。

冻结 75Hz 的 D1 不可行、D2 可行、D3 缺证、D5 冲突和 A1/B2 对比。新增 60Hz 四题的每一项只认对应型号的第 0 片。先锁定清单，再运行。新模式需要原十个标准查询和七个新增目标，检索和排序必须按完整目标绑定，禁止混合频率。每种传输九题 35 次检索、175 条命中、34 条最终引文。额外交替同一组 75→60→75，核对旧证据未延用。缺项、未开放频率与错端口不产生确定性肯定。任何实际模型失败按原结果记录，不调阈值或篡改金标。实验结果不能替代独立业务集，关闭参数即回退。
