# Phase 8 · 真实 Agentic RAG 全链路集成

2026-12-28，用户明确要求正式进入 Phase 8。范围依据上轮全链路方案、[PRD-001](../prd/PRD-001-agentic-rag-product-assistant.md)、[已接受决策](../adr/README.md) 001 至 010、012 和用户指定的 DeepSeek、本地 BGE、VMware、Mem0。按[委托](delegation-2026-12-27.md)执行技术验收。独立工作树 codex/agentic-rag，596291512，启动前 1442 条在途改动，非干净基线。未授予发布和迁移。

[提案](../../openspec/changes/archive/2026-12-28-integrate-live-agent/proposal.md) · [设计与成本](../../openspec/changes/archive/2026-12-28-integrate-live-agent/design.md) · [SPEC-148](../../openspec/changes/archive/2026-12-28-integrate-live-agent/specs/live-agent-query/spec.md) · [逐文件任务和验收映射](../../openspec/changes/archive/2026-12-28-integrate-live-agent/tasks.md)。按 TASK-545 至 552 关联 SC/TEST-475 至 482。保留原始应用和本地固定取证 API，统一的是本机真实问答页。暂缓全图恢复、生产入口替换及正式效果评测。

## 试验和退回条件

改前 test_live_manual.py 与 test_profile_long_term.py 合计 105 通过。开发题依序为 [[["华为显示器 B3-241H"],"如何使用 HDMI 连接计算机？"],[["华为显示器 B3-241H","华为显示器 B3-211H"],"对比这两款显示器，分别如何使用 HDMI 连接计算机？"],[["华为显示器 B3-241H"],"是否支持 8K 240Hz 和雷电 5 同时输出？"]]。JSON 使用 ensure_ascii=False, sort_keys=True 和默认分隔符。题组 SHA256 为 3683c3d49019eb14d499587fb5826bee7847f8d9db222cd96ac0a4d41fd64b8e，目录为 4f1ffa92d19d984192b3ebba0b4b2c86c88663e6d472fda98e6a151d909268d1。旧页三次均成功，原文 3/6/0 行，2.30/3.28/1.95 秒，3371/3570/3411 tokens。保留所有失败，不进入保留集。

前两题需各选品均有可回查的 HDMI 依据，第三题不能据无关描述确认能力。专项、原回归、OpenSpec 严格校验，浏览器核对真实页面，隔离故障、授权与边界。跨商品、越权、泄密、伪造来源、早发正文、失败写入任一退回，改选原文或重新装配 7.107。无质量增益阈值，未获正式保留集。
