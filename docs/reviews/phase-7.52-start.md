# Phase 7.52 · 可交互的双屏和接口实测对照

2026-12-27，Codex 根据[本次委托](delegation-2026-12-27.md)独立复审批准。PRD-001 B1、ADR-006、007、010、012、SPEC-094、SC/TEST-305 至 308、TASK-321 至 325。

[提案](../../openspec/changes/archive/2026-12-27-show-bge-manual-comparison/proposal.md) · [规格](../../openspec/changes/archive/2026-12-27-show-bge-manual-comparison/specs/manual-comparison-preview/spec.md) · [设计](../../openspec/changes/archive/2026-12-27-show-bge-manual-comparison/design.md) · [任务](../../openspec/changes/archive/2026-12-27-show-bge-manual-comparison/tasks.md)

## 范围与门槛

[旧版结果](../evaluations/phase-7.44-delivery.md)与[表格结果](../evaluations/phase-7.50-delivery.md)以本轮重跑的原始探针输出为准。原语料和表格实验去掉计时字段后 SHA-256 分别是 160e25dd2649597b3c8052b8560ae309b192a18a168ffe97eb149a416ca4cfc5 和 db7c73baec5852363c381e0937529da7c342da3397514e3b546e14f2a5ef3dbe。每组均须包含同步与 SSE 的一致结果，不能把任一组充当在线调用或商品实测。不得读取外部输入文件或用户信息。

批准本机 127.0.0.1:18769 的独立只读离线页面。按 D2、D1、D3、D5、A1/B2 五题查看同一问题两版结论、工具与补查次数、停止条件和真实交付的原片。须标注合成语料、冻结时间和模型，区分资料不足、冲突及不确定性来源，不泄漏内部假设和未引用片段原文。服务只允许固定路径、五种选择和纯静态交互。无 JS、无外网访问、无模型加载、无业务路由或写入。按 TDD 核验数据完整性、语义与逐题展示、错误路径、浏览器走查、两套目录回归和 OpenSpec。回退关闭本机服务并移除独立页面组件，既有预览和业务代码不受影响。
