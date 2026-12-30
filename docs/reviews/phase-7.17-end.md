# Phase 7.17 · 干净环境安装与恢复插件归属验收

[启动记录](phase-7.17-start.md) · [委托](delegation-2026-12-27.md) · [复验环境](../engineering/agent-checks.md) · [逐项命令](../../openspec/changes/archive/2026-12-27-verify-clean-agent-environment/tasks.md)

本阶段仅运行本地隔离验证。业务模型、商品手册、向量与图谱客户端均采用合成替身。以下各组存在重叠。

|任务|规格|场景与测试|选择器|失败和原样复验|
|---|---|---|---|---|
|TASK-188|SPEC-062|SC-203 / TEST-203|test_offline_setup|三份清单 3 失败 3 通过 → 6 通过。增加二进制兼容约束后 2 失败 4 通过 → 6 通过|
|TASK-189|SPEC-062|SC-204 / TEST-204|test_preview_plugin_origin|修正错误的内存建表桩后 20 失败 4 通过 → 24 通过。增加内部包名错位 3 失败 24 通过 → 27 通过，旧启动器 44 通过|

## TASK-190 受托验收

在两个新建 Python 3.12.8 venv 中使用 pip 24.3.1、PyPI 官方包源、独立缓存和安装报告，未加载原环境包。按[复验步骤](../engineering/agent-checks.md)使用独立目录替换示例路径。安装增加 -I、--isolated、--only-binary=:all: 和 --no-binary=crcmod，只有 COS SDK 的 crcmod 1.7 从源码包构建。只用 wheel 时此包无对应分发。修复前 -I 及 -X utf8=0 复现 CP936 异常。修复后以 pip 的自动解码器读取三份清单，真实安装不依赖外部 PYTHONUTF8。两个插件目录分别安装 SQLite 三包和观测三包，复用于两次验证。

第一轮基础解析出 117 个包，pip check 在基础与插件配置下均正常。基础阶段性快照 3701 项通过，但插件组 365 通过、1 失败。RAGAS 通过 datasets 导入 PyArrow 27.0.0 时报告必须使用 NumPy 2。仅钉住已验证的 PyArrow 23.0.1，保留 NumPy 1.26.4 和 27 个原始固定版本，在另一空环境重新安装 28 个显式依赖，合计 114 个分发，不含 pip。解析器同时调整了 datasets、fsspec、huggingface_hub，未再安装 httpx2、httpcore2 和 truststore。外层与插件配置分别执行 pip check 均已通过。真实 test_agent_id_metrics_ragas 单测重新通过，无外部模型。两种解释器的 sqlite_ok 以各自指定目录实际建表，旧解释器的启动器 --check 仍可核对两页。该检查不验证包的密码学完整性。

最终环境复跑清单和启动器相关 77 项，全部通过。基础 3704 项通过（86.92 秒），插件 366 项通过（33.79 秒）。均无失败或跳过，各两条弃用警告，分别来自 langchain-community 和 Starlette 使用的 AnyIO 别名。LOCAL_CHECKS 通过，release 为 false。复核命令中的五段 PowerShell 语法通过。本次未替换旧解释器，原环境四项冲突仍在。无模型、索引、排序或页面行为变更。未验证其他操作系统和未来的依赖解析。

2026-12-27，Codex 依据本次委托通过以上本机增量，同意归档并同步 SPEC-062。默认图、发布条件、生产质量和 Phase 4 独立页面均不在本次结论内。可按[启动记录](phase-7.17-start.md)回退。
