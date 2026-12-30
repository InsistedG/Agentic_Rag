# Phase 7.38 · 原片编号归属

[启动判据](../reviews/phase-7.38-start.md) · [复验环境](../engineering/agent-checks.md) · [实际适配器](../../knowledge/processor/query_process/retrieval/adapters.py)

导入模块 [import_milvus](../../knowledge/processor/import_process/nodes/import_milvus.py) 定义 INT64 自增主键 chunk_id。PyMilvus 2.6.12 的 Hit 兼容字典，读取缺少的外层名称时会回查 entity。本次只在外层确实存在同名键时核对两处原片号，复用 decimal_id 全程用整数或十进制字符串。未使用浮点数还原 ID。

## 两组实验

隔离解释器运行 python -B -m pytest -q -p no:cacheprovider -s knowledge/test/query/test_milvus_hit_identity.py knowledge/test/query/test_milvus_identity_delivery.py。

1. 用真实 SDK 将合成 SearchResultData 转为命中记录，经过实际向量或 HyDE 节点、ToolRun 与适配器。四条记录中第一和第三条错配时，保留原第二、第四位。外层与内层同时声明 chunk_id 才有双编号约束。通用 id 和其他主键仍使用原规则。SDK 解析后的非法值另行注入。旧实现 32/54，新实现 54/54。
2. 多轮 ASGI 入口的同步与 SSE 各跑八种字典记录。原片 P 为 9007199254740993，超出 JavaScript 安全整数范围。核对最终正文、来源、会话设备及“再查一下”。修前每种模式 5/8，修后各 8/8。

|场景|原先返回|当前返回与记忆|
|---|---|---|
|外整数与内文本同号|P|P，单品 A1|
|仅内层|P|P，单品 A1|
|通用 id 另取 P+1|P|P，单品 A1|
|缺内层原片号|失败|失败，无目标|
|外 P，内 P+1|P+1|失败，无目标|
|外层浮点|P|失败，无目标|
|内层布尔|失败|失败，无目标|
|错配 P+1 加独立正常 P+2|两条均被引用|只引用 P+2，单品 A1|

所有坏行仍计入 invalid。若无合法记录，工具返回 invalid_response。独立正常记录仍有资格支持核验。没有对真实服务器注入故障，没有测量真实索引召回或 SDK 与指定服务器的交互。两个字段一致也不能证明内容正确，仍要通过商品、版本、条件与引文核验。
