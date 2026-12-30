# Phase 7.7 · 离线环境复现与模型按需加载

[本次委托](delegation-2026-12-27.md) · [产品目标](../prd/PRD-001-agentic-rag-product-assistant.md) · [提案](../../openspec/changes/archive/2026-12-27-isolate-offline-dependencies/proposal.md) · [设计](../../openspec/changes/archive/2026-12-27-isolate-offline-dependencies/design.md) · [增量](../../openspec/changes/archive/2026-12-27-isolate-offline-dependencies/specs/offline-dependencies/spec.md) · [任务](../../openspec/changes/archive/2026-12-27-isolate-offline-dependencies/tasks.md)

2026-12-27，codex/agentic-rag 既有 5962915 工作树差异上单独复核。默认清单没有声明 FlagEmbedding，离线预览安装替身之前却在模块级导入真实模型类。隔离探针已重现缺包即失败。另有 RAGAS 版本断言、PyMilvus 内部类型和本机缓存路径无法由旧安装说明复现。

让本地合成测试和预览无需导入真实 BGE 模型包即可启动，提供可核对的离线直接依赖清单与重建命令，保留正式调用的加载、缓存、失败和日志约定。不切换图、不下载模型、不变更已有解释器和全局依赖、不更新业务模型版本、不引入线上功能。仅用本机现有分发包与断网模拟，不宣称完成异机或全新联网安装。

依据 ADR-005、ADR-006、ADR-012。真实构造器首次按需导入。重排缺少路径不导入，失败仍脱敏降级，嵌入加载失败继续传播。保留历史测试的重排构造器注入点。将离线直接依赖与生产安装说明分开，标明 Python、Node、CLI 及恢复和观测插件边界。基线解释器按实际路径传入，插件路径可独立指定。独立子进程须安装 RAGAS 自身，不能依靠 PYTHONPATH。

|任务|规格及场景|验证|涉及文件|验收条件|
|---|---|---|---|---|
|TASK-136|SPEC-052 / SC-161|TEST-161|knowledge/tools/reranker_utils.py、knowledge/tools/embedding_utils.py、test/query/test_offline_models.py|test_offline_models。静态导入和替身路径不需要 FlagEmbedding 或 pymilvus.model，真实调用按原参数构造和复用，失败保留旧上层语义|
|TASK-137|SPEC-052 / SC-162|TEST-162|test/query/requirements.txt、README.md、docs/README.md、docs/engineering/agent-checks.md、test/query/test_offline_setup.py|test_offline_setup。提供独立离线直接依赖清单，声明必要运行时和已使用的固定接口版本，避免默认引入模型包、恢复与观测插件。示例命令可跨工作树使用|

TASK-138。原样回归和插件均无失败跳过。另在阻止模型包导入的进程实测查询回归、检查当前解释器版本和可解析依赖，确认实际端口冷启动和两页可用。核对 Git 与规格归档。

清单限定在本地验证用的直接依赖，不声称锁定所有传递依赖。保留原知识导入与查询部署的独立依赖清单。回退时还原模型构造位置，仍按原环境准备真实依赖。不得从本次试验推断真实 GPU 配置或权重可用。

## 受托启动

2026-12-27，Codex 依据本次授权通过本地 3 项，开始时任务 0/3，材料 4/4，严格校验 21/21。编号承接 SPEC-051、SC/TEST-160、TASK-135。新增范围另行复核。
