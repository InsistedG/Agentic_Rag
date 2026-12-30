## Why

把适用条件筛选从单独的首轮评分接到完整候选服务。仅有首轮 9/9 还不能证明补查、跨轮合并、回答核验和两种传输在同型号干扰下仍可交付正确原片。

## What Changes

为 AgentQueryService 和 DecisionService 增加仅由服务器传递的严格布尔配置，默认关闭。仅在独立本机命令 --scoped-delivery 显式启用。使用 135 片冻结手册、17 个已核实的向量目标、真实 CPU BGE 与 Milvus Lite、受限 SamplePlanner 和固定 HyDE 文本。保留其他实验、生产 API、已开网页、Qwen 五题、数据归属、依赖与预算。

## Impact

PRD-001 B1、ADR-005、006、007、010、012，SPEC-108，SC/TEST-351 至 353，TASK-381 至 384。
