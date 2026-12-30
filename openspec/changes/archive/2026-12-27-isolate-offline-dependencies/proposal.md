# 离线环境复现与模型按需加载

## Why

默认清单没有声明 FlagEmbedding，离线预览安装替身之前却在模块级导入真实模型类。隔离探针已重现缺包即失败。另有 RAGAS 版本断言、PyMilvus 内部类型和本机缓存路径无法由旧安装说明复现。

## What Changes

让本地合成测试和预览无需导入真实 BGE 模型包即可启动，提供可核对的离线直接依赖清单与重建命令，保留正式调用的加载、缓存、失败和日志约定。

## Capabilities

### New Capabilities

- `offline-dependencies` — 离线环境复现与模型按需加载。

### Modified Capabilities

无。

## Impact

[审批单](../../../../docs/reviews/phase-7.7-start.md)。不切换图、不下载模型、不变更已有解释器和全局依赖、不更新业务模型版本、不引入线上功能。仅用本机现有分发包与断网模拟，不宣称完成异机或全新联网安装。
