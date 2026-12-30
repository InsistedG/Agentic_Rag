# 单轮模型用量对账

[阶段判据](../reviews/phase-7.39-start.md) · [离线复验环境](../engineering/agent-checks.md) · [预算实现](../../knowledge/processor/query_process/agent/context.py)

## 怎样读数

给 DecisionService 传入本次查询独占的 Budget，执行一次 respond 后读取同一对象的 chat_usage()。reserved 是已经预留的模型调用次数，不保证实际发出。reported 是通过原始响应协议与用量三项校验的回包数。主链、增量计划和工具使用同一把锁记录，只保留整数。非受控客户端、无模型的 Fast Path、没有全量覆盖的运行均不报告 Token 合计。价格未知，cost 始终为空。

受控客户端在 SDK 转换类型前读取单个成功完成的 Chat Completions 回包。prompt_tokens、completion_tokens 和 total_tokens 要求为原生正整数、位于 INT64 范围，前两项之和必须等于第三项。截断、拒答、传输失败、协议错误、缺字段或非法值不补数。业务层拒绝已完整生成的 JSON 草稿时，已确认的模型消耗仍然保留。统计自身异常不能使正常查询失败或追加重试。

## 两次规划和跨工具回查

隔离解释器运行 python -B -m pytest -q -p no:cacheprovider -s knowledge/test/query/test_chat_usage.py knowledge/test/query/test_chat_usage_workflow.py。SDK 真实序列化请求，httpx.MockTransport 回放固定答案和固定用量。并发执行 H1 经 D2 连接 S5、S6 和 A1 接口查询。双屏链路执行四次向量初查、两次 HyDE 和一次图谱回查，结论为可行，显示四条来源。另一条单品查询只有向量检索，模型预留 0，回报 0，用量未知。

|模型请求|次数|每次输入|每次输出|
|---|---|---|---|
|首轮规划|1|120|44|
|HyDE|2|30|7|
|增量重规划|1|70|18|
|图谱抽取|1|44|9|
|合计|5|294|85|

上表是**测试常量**。五份齐全时合计 379。分别去掉首轮规划、一份 HyDE、增量重规划或图谱抽取的回报，每种情况下只记录 4/5，三项 Token 合计全部为空，业务结论不变。此处不计向量化、重排、数据库请求或模型实际计价。没有向外部提供者发请求，不能作为真实成本、延迟、语义表现或发布证据。
