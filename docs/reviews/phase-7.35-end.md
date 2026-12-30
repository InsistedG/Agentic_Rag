# Phase 7.35 · RAGAS 逐题归属受托验收

[委托](delegation-2026-12-27.md) · [启动](phase-7.35-start.md) · [评测协议](../evaluations/README.md) · [复验环境](../engineering/agent-checks.md)

## SPEC-078 证据

使用隔离解释器执行 python -B -m pytest -q -p no:cacheprovider -s，选择 knowledge/test/query 下的 test_judge_alignment.py、test_ragas_result_frame.py、test_trial_scores.py、test_trial_ranking.py、test_trial_report.py、test_evaluation_baseline.py。联合 150 项通过，用时 5.48 秒。

- TASK-256，SC-255 / TEST-255。对照组首次 22 失败、8 通过，补齐混合行后 24 失败、8 通过。旧实现只核对行数。统一输入投影后逐行核对四项回显，保留管道失败原因、正确行和原题数，32 项通过。
- TASK-257，SC-256 / TEST-256。真实 RAGAS 0.4.3 使用本地固定分数，SDK 原始输出正常。在取到结果后分别注入四类故障。旧聚合器将五组都计作 2/2 并允许排名，测试 1 失败。修正后通过，进程记录零次外联尝试。未调用真实语义裁判。

|情形|题一|题二|有效题数|可进入本次排名|
|---|---|---|---|---|
|正常|0.2|0.9|2/2|是|
|整行倒序|缺失|缺失|0/2|否|
|重复首行|0.2|缺失|1/2|否|
|第二行没有输入列|0.2|缺失|1/2|否|
|第二题上下文逆序|0.2|缺失|1/2|否|

TASK-258。开发树 agent_acceptance 5548 通过，131.12 秒；扩展组 426 通过，46.35 秒。独立重放树 3b054129d220f008bbfa7b493710919216eb5e3e 分别 5548 通过，129.00 秒和 426 通过，45.17 秒。四组均零跳过，有两条既有的 langchain-community 与 Starlette AnyIO 弃用警告。扩展组与基础重叠。七组硬条件两次通过，release=false，holdout 与 semantic 为空。

## 受托决定

2026-12-27，Codex 通过上述本机评测范围。无 UI 变更。只能校验真实返回且可区分的输入。无法发现仅分数错位、完全相同输入的交换或纯分数旧接口的错序。本次没有证明裁判语义或业务质量，未启用生产、真实记忆或真实索引。
