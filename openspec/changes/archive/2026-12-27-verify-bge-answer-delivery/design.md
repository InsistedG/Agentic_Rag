# Design

## Context

真模型实验有本机权重，工作台使用合成客户端。直接安装现有演示 Lab 会覆盖重排器。

## Goals / Non-Goals

只新增显式 --delivery 模式。复用合成目录、真实 ToolRun、Graph、Controller、核验和应用，不变更服务配置、用户数据、默认行为或发布准入。

## Decisions

沿用两段隔离 CPU FP32 进程。预先为 D3 的 search_text 加一个空格和「D3 配有 HDMI 和 VGA 接口。」生成第十个向量。每次节点调用按完整文本绑定两路请求和目标。并发任务使用独立绑定，禁止按完成顺序匹配。只使用 SamplePlanner、固定 HyDE 文本和内存内积均值。工作台会话驻内存。每个请求逐项审查计划执行回执、实际重排、终止原因、已选原片、投影及 HTTP 事件。

## Risks / Trade-offs

TestClient 在 Windows 可使用标准库 socketpair 自唤醒。只允许该自唤醒，其他外联继续拒绝。内存近似不复现真实索引与服务分数。未读生产数据，不能据此判断真实 LLM 规划或真实商品泛化能力。回退时撤去新增探针并保留失败证据。
