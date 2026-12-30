# Phase 7.39 · 模型用量核对受托验收

[委托](delegation-2026-12-27.md) · [启动](phase-7.39-start.md) · [单轮对账实验](../evaluations/phase-7.39-usage.md) · [环境](../engineering/agent-checks.md)

## SPEC-082 证据

隔离解释器运行 python -B -m pytest -q -p no:cacheprovider -s，选择 knowledge/test/query 下对应文件。所有模型回报由本机内存传输产生。

- TASK-269，SC-264 / TEST-264。test_chat_usage 首次 38 项因接口缺失失败。以旧口径临时对照得 8 失败、30 通过。加入原始协议用量核对、独立计数与覆盖率后 38 通过。追加统计器异常发现正常响应误判 model_invalid，单独 1 项失败。隔离该异常后 39 项通过。
- TASK-270，SC-265 / TEST-265。test_chat_usage_workflow 首先 5 项因无快照失败。内部参数初版漏接工具分支，导致 5 个组合取证失败。改为可选后，只有规划侧计数，完整样例为 2/5，五项仍失败。两种工具共用当前预算后，正常 5/5，分别删除单项回报为 4/5，5 项通过。含 SDK、重定向、模型上限、上下文和重规划的联合组 340 项通过，12.57 秒。
- TASK-271。开发树 agent_acceptance 5829 通过，131.17 秒，扩展组 426 通过，45.47 秒。独立重放树 123ecaded8372915f8f310e66874d66a5569f964 分别 5829 通过，128.86 秒和 426 通过，44.41 秒。扩展组与基础重叠，四组零跳过。保留两条既有 langchain-community 和 Starlette AnyIO 弃用警告。七组硬条件两次通过，release=false，holdout 与 semantic 为空。

## 受托决定

2026-12-27，Codex 通过本机内部统计。所有模型回报来自合成样例。未验证真实 Token、价格或语义质量。未修改 HTTP、观测导出、记忆和页面，业务调用方不得用字节换算费用。
