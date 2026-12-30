# Phase 16 · 属性充分性与复核条件验证

**2026-12-29 UTC，v1 受托启动。** 依用户明确续授全部审核、验收、修复及后续自动推进办理独立启动。[委托](delegation-2026-12-27.md) · [上期验收](phase-15-end.md) · [前序问题](../evaluations/phase-15-live.md)。工作树 codex/agentic-rag，HEAD 596291512d501ca633f84f9c3893fff30e5e7056，启动前含分支 1681 行，暂存为空，已有改动保留。PRD-001 B1，已接受 ADR-003、006、007、009、010、012，保持原架构和默认链路，未替代 ADR。

[提案](../../openspec/changes/archive/2026-12-29-verify-manual-answer-fields/proposal.md) · [增量](../../openspec/changes/archive/2026-12-29-verify-manual-answer-fields/specs/manual-answer-fields/spec.md) · [方案、取舍、判据与撤回](../../openspec/changes/archive/2026-12-29-verify-manual-answer-fields/design.md) · [逐文件任务](../../openspec/changes/archive/2026-12-29-verify-manual-answer-fields/tasks.md)。按依赖与严格 TDD 实施 7 项。先处理有害误采，再核对精确边界和唯一可证明的能力。既有反证不可翻为许可。单问保留一次原语义复核，沿用真实图与模型、工具、时间预算。无新增模型请求、存储、依赖、对外接口、用户资料、提交、推送或发布。

Phase 15 原件 SHA-256 `6b62f32f163e3f356f88f0cc8407ad89d9a4c631b8dd2f012fea7916c649ad85`，已见开发回放使用其中 clause 48 条，成绩 43/48、19/24，错误肯定 1、误拒 4。复核前锁定新业务文件。按设计第 5 项核对独立外验前置条件，不涉及默认采用。页面可浏览差异、切换原有或模拟标签和初选，核实原句、判据与手工反例，检查浏览器、窄屏和文件安全性。隔离回归基线 14526，插件 456，启动器 441，旧专项 796，分组有交叠。

**启动审核决定**　Codex 按明确授权受托批准。已核对前序判据、真实入口与测试、工作树及可见历史，SPEC-156、SC/TEST-546 至 552、TASK-616 至 622 对应唯一。OpenSpec 严格校验 125/125。若证据不足或技术门槛未满足，保留结果并另审纠偏。若通过，只能进入独立评测。原五项待办维持状态。

## 18:18 UTC · 业务锁定

首组业务复核及真实编排的模拟依赖测试共 1324 项通过，另核对历史 26 组既有判定均一致。锁定前对 226 组单句核对辅助判据与真实复核输出，无差异。已将对照补到最终采纳层，移除两个仅供单测便利的业务包装函数，原断言仍通过。合规不能推断绝对安全，型号全称与唯一按键分支才能在模型判为事实时恢复。服务端明确反向仍保守。下列文件以 knowledge/ 为根、换行归一 LF，在完整首批开发回放前冻结，不按回放分数修改。

| 文件 | SHA-256 |
|---|---|
| services/field_action.py | `c935fc1344c73dee10f1a3fb68f4f61e8f8a4bcc1e29197fdb48b0e079e80f17` |
| services/field_facts.py | `7c7e0167607cecf6ba77d88f8731becf7945fcf79eca6555915c25ea428a429d` |
| services/field_review.py | `d5b4c234df0cfdb4706f3e009cb7873a511f10b2c94dceddd808e810da090ded` |
