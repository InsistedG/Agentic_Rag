# Phase 7.75 · 让用户从核验结果直接展开查看被引用的整片手册

2026-12-27，Codex 依据[委托](delegation-2026-12-27.md)受托批准以下本地范围。用户未亲自验收。

[提案](../../openspec/changes/archive/2026-12-27-inspect-markdown-citations/proposal.md) · [设计](../../openspec/changes/archive/2026-12-27-inspect-markdown-citations/design.md) · [增量](../../openspec/changes/archive/2026-12-27-inspect-markdown-citations/specs/markdown-citation-preview/spec.md) · [任务](../../openspec/changes/archive/2026-12-27-inspect-markdown-citations/tasks.md)

PRD-001 B1、ADR-006、009、010、012，SPEC-115，SC/TEST-372 至 374，TASK-409 至 412。

以上版 7.74 为父，仅增加本机 codex/agentic-rag-manual-reader-verified，不推送。

独立 18773 本机受限预览。沿用 7.74 已核验的八道规范题、35 片合成 Markdown、CPU BGE、临时 Milvus Lite、固定规划和模拟 HyDE。复用既有控件、同源与签名会话，页面仅包含本实验的公开合成切片，不接受资料路径或任意文件。展开查看完整原文并突出本句，同时保留同片的其他模式或反证。已有 18771、18772 和默认应用保持不变。

仅核验后展示原句与来源。按十进制片号及型号、原句、当前条件核对，错误不得展示错片。切换条件清理所有旧结果，缺证不伪造片号。Node 脚本覆盖两种传输、八题、错片和跨频。独立服务以空闲端口、临时库和独立锁启动，预检 19 次提交及 78 次检索后才监听。验证启动故障、外部来源和会话隔离。启动前核对资源，若不足不终止已有服务。内置浏览器逐次检查 D1 切换、D3 缺证与 D5 同片冲突。只可验收真实成功走查的页面。关闭新服务或退回 7.74 即可回退。
