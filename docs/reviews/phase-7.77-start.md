# Phase 7.77 · 手写双屏问题，只补缺失条件，确认后核对手册原文

2026-12-27，Codex 依据[委托](delegation-2026-12-27.md)受托批准以下本地范围。用户未亲自验收。

[提案](../../openspec/changes/archive/2026-12-27-clarify-manual-questions/proposal.md) · [设计](../../openspec/changes/archive/2026-12-27-clarify-manual-questions/design.md) · [增量](../../openspec/changes/archive/2026-12-27-clarify-manual-questions/specs/manual-question-clarification/spec.md) · [任务](../../openspec/changes/archive/2026-12-27-clarify-manual-questions/tasks.md)

PRD-001 B1、ADR-003、010、012，SPEC-117，SC/TEST-377 至 380，TASK-416 至 420。

以上版 7.76 为父，仅增加本机 codex/agentic-rag-manual-clarification-verified，不推送。

保持 18773 原始页面、启动命令和问题白名单不变。在手册宿主增加 /front/guide.html 和 /query/conditions。仅接收 200 字符和 800 字节内的同源纯文本，H1、S1（VGA）、S2（HDMI）与 D1、D2、D3、D5 的 1080p 60 或 75 Hz。缺扩展坞、分辨率、刷新率的任意组合由用户明确补齐。只在确认后按既有规范题提交。无用户记忆、无新模型、无生产入口改动。

复用目录和 display_parts，从服务器给定的有限规范意图匹配候选。保留已有条件及明确标注的端口顺序，不默认补齐唯一分辨率。预检不检索、不建会话，只返回固定字段，不把手写原文送入规划或检索。客户端改问清空旧结果，拦截迟到响应。新进程才加载新路由。保留正在服务的 18773。为减轻本机内存负担，另在 127.0.0.1:18774 运行标明为模拟检索的同版页面供内置浏览器走查，复用真实分块、候选图和传输，向量、检索库、重排用替身，不调用 18773 或增加模型进程。停用模拟启动并回退 7.76 可撤销。
