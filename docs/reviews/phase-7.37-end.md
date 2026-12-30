# Phase 7.37 · 受控模型生成上限受托验收

[委托](delegation-2026-12-27.md) · [启动](phase-7.37-start.md) · [复验命令和限制](../engineering/agent-checks.md)

## SPEC-080 结果

隔离解释器执行 python -B -m pytest -q -p no:cacheprovider，选择 knowledge/test/query 下的 test_sdk_generation_cap.py、test_tool_generation_cap.py、test_sdk_scope.py、test_sdk_tool_scope.py、test_sdk_envelope.py、test_model_finality.py、test_agent_model_limits.py。使用合成输入与内存 HTTP 传输。联合 240 项通过，10.79 秒。

- TASK-263，SC-260 / TEST-260。结构化请求原先 25 失败、11 通过，修改后 36 通过。JSON 与普通客户端都保留更小的配置值。相同客户端配置为 320 时，两次并发的上限分别由 320 和 320 修正为 96 和 320。未受控调用仍保留原配置。签发请求前拒绝非法上限和透传覆盖，记录保留预留次数。
- TASK-264，SC-261 / TEST-261。工具请求原先 18 失败、2 通过，修改后 20 通过。无配置或已配置 8192 的 HyDE 与图谱抽取请求现为 2048，已有 512 继续生效。保留正常的扩展参数与 JSON 格式，截断或 2049 字节回复无法驱动后续查询。
- TASK-265。开发树 agent_acceptance 5715 通过，133.14 秒，扩展组 426 通过，45.71 秒。独立重放树 2f46e2d575405719b57c0ab6e7e56fd11cbcbc1e 分别 5715 通过，130.74 秒和 426 通过，44.92 秒。均零跳过，均有两条既有 langchain-community 和 Starlette AnyIO 弃用警告。两组存在重叠。七组硬条件两次通过，release=false，holdout 和 semantic 为空。

## 受托决定

2026-12-27，Codex 通过本机同步候选的请求契约。未改页面和共享客户端。本次验证覆盖真实 SDK 序列化，未联系外部模型。不同提供者的字段支持、实际生成量、计费、推理占用和输出质量待单独验证。
