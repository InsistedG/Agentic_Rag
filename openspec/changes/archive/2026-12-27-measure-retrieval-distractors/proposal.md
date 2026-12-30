## Why

测量候选数量超过召回上限时的漏证风险。每份合成手册仅五片，检索上限为十片，即使排序错误也可能全量召回。需要区分混合检索漏召、重排截断和评分遗漏。

## What Changes

仅在独立 Milvus Lite 离线命令显式开启 --distractors，固定九题、原金标和首轮向量计划。对照每型号 5 片与 15 片。共用原片向量，同一 CPU BGE-M3 编码、Milvus Lite 实查和 BGE 实时重排，使用原 ToolRun、AgentGraph.rank 和 grade。不开启补查或模型规划，不改业务路由、提示、权重、阈值、既有实验或页面。

## Impact

PRD-001 B1、ADR-005、006、007、012，SPEC-106，SC/TEST-345 至 347，TASK-373 至 376。
