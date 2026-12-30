# Phase 7.17 · 干净环境安装与恢复插件归属

[本次委托](delegation-2026-12-27.md) · [产品目标](../prd/PRD-001-agentic-rag-product-assistant.md) · [提案](../../openspec/changes/archive/2026-12-27-verify-clean-agent-environment/proposal.md) · [设计](../../openspec/changes/archive/2026-12-27-verify-clean-agent-environment/design.md) · [增量](../../openspec/changes/archive/2026-12-27-verify-clean-agent-environment/specs/clean-agent-environment/spec.md) · [任务](../../openspec/changes/archive/2026-12-27-verify-clean-agent-environment/tasks.md)

2026-12-27，codex/agentic-rag 既有 5962915 工作树差异上单独复核。中文 Windows 的默认解释器在读取含中文注释的 UTF-8 清单时以 GBK 解码失败。现有大环境有四项无关的包冲突，版本探针也无法区分插件来自基础环境还是指定目录。

确保查询、恢复与观测的依赖清单在中文 Windows 默认编码下可读取，提供全新隔离环境复现证据，恢复页只信任指定插件目录内的 SQLite 实现。不更改原解释器、已选启动路径或已运行服务，不引入模型或生产数据，不改业务行为与评测门槛。

依据 ADR-011、ADR-012。使用 pip 支持的 UTF-8 文件声明，保留中文注释。恢复清单保留基础版本约束，仅向插件目录安装插件三包，校验包元数据与实际导入文件归属，保留内存建表。只在新环境复现安装，记录实际解析差异。

|任务|规格及场景|验证|涉及文件|验收条件|
|---|---|---|---|---|
|TASK-188|SPEC-062 / SC-203|TEST-203|test/query/requirements.txt、knowledge/test/recovery/requirements.txt、knowledge/test/observability/requirements.txt、docs/engineering/agent-checks.md、test/query/test_offline_setup.py|test_offline_setup。均正确解码，按文档复建基础环境，恢复插件不重复安装基础图包，插件前后依赖校验通过|
|TASK-189|SPEC-062 / SC-204|TEST-204|test/query/preview_launcher.py、test/query/test_preview_plugin_origin.py|test_preview_plugin_origin。拒绝使用意外来源，仅兼容来自指定目录的三个恢复插件及基础环境的图包，保留原有内存探针与多轮独立运行|

TASK-190。复验定向红绿与预览启动旧契约。在新建隔离环境分别运行 pip check、基础入口、插件组合和真实 sqlite_ok 内存探针，不切换已有服务。

仅核实当前系统平台和本次解析结果，不能保证未来所有传递版本。回退可独立还原启动探针和安装说明，既有服务无需改动。

## 受托启动

2026-12-27，Codex 依据本次授权通过本地 3 项，开始时任务 0/3，材料 4/4，严格校验 31/31。编号承接 SPEC-061、SC/TEST-202、TASK-187。新增范围另行复核。

## TASK-188 复核补充

首轮空环境的 pip check 通过，插件回归中 test_agent_id_metrics_ragas 失败。PyArrow 27 在实际导入时要求 NumPy 2，现有兼容基线为 NumPy 1.26.4 与 PyArrow 23.0.1。按本次授权单独批准把这条 ABI 约束作为显式安装项，保留全部原有固定版本和精确集合检查。SC-203 在另一空环境重建并实际运行评分子进程，不能仅查元数据。只影响隔离验证清单。
