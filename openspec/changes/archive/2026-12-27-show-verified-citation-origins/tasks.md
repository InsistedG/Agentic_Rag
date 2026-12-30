# Tasks

## 1. 严格 TDD

- [x] 1.1 TASK-183 [SC-199 / TEST-199] 原片命中反查。Invoke-AgentCheck knowledge/test/query/test_citation_origin_trace.py test_citation_origin_trace。仅公开本轮同一目标可证明的命中，跨轮去重，精确保留有符号十进制原片 ID，丢失映射时不猜测。未启用时无投影。

- [x] 1.2 TASK-184 [SC-200 / TEST-200] 隔离终态交付。Invoke-AgentCheck knowledge/test/query/test_citation_origin_delivery.py test_citation_origin_delivery。宿主显式启用后仅在成功的最终结果给出窄字段。进度、失败、迟到撤回、客户端伪造、默认服务与任务收据不得包含投影，正文和调用不变。

- [x] 1.3 TASK-185 [SC-201 / TEST-201] 逐条标注。Invoke-AgentCheck knowledge/test/query/test_citation_origin_page.py test_citation_origin_page。按型号与精确 ID 对齐每条原片，清晰展示向量、HyDE 和图谱回查，区分首次与两轮补查。异常时整组不显示，答案、原有核验摘要和引用计数不变。

- [x] 1.4 TASK-186 [SC-202 / TEST-202] 页面与服务联合复验。Invoke-AgentCheck knowledge/test/query/test_citation_origin_roundtrip.py test_citation_origin_roundtrip。D2 新屏幕对分属三轮，D4 反证仅标第一次补查，D5 两片各自核对。跨轮、同步和实时进度下不串用前次标签。

## 2. 验收

- [x] 2.1 TASK-187 [SC-199 / TEST-199、SC-200 / TEST-200、SC-201 / TEST-201、SC-202 / TEST-202] 分别检查有效失败、原样复测及相关旧测试，基础和插件回归、冻结配对，冷启动并在真实浏览器检查跨渠道补查及重复型号。
