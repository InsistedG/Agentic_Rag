# Tasks

## 1. 严格 TDD

- [x] 1.1 TASK-139 [SC-163 / TEST-163] 结构化模型终态和撤销。Invoke-AgentCheck knowledge/test/query/test_model_finality.py test_model_finality。禁止带拒绝、工具动作、错误状态或未完成的消息控制决策。预留间失权后零实际调用，保留受控失败和预算。

- [x] 1.2 TASK-140 [SC-164 / TEST-164] 工具内模型终态。Invoke-AgentCheck knowledge/test/query/test_tool_finality.py test_tool_finality。坏响应不再编码或检索，预算照扣。独立旧节点不变，候选工具沿用统一检查。

- [x] 1.3 TASK-141 [SC-165 / TEST-165] 写作窗口与证据。Invoke-AgentCheck knowledge/test/query/test_writer_window.py test_writer_window。按实际写作请求扣除固定开销，保留可放入的必要证据。受限不得挤掉独立反证或引用卸载片段，最终预留与核验不放宽。

- [x] 1.4 TASK-142 [SC-166 / TEST-166] 决策端到端核验。Invoke-AgentCheck knowledge/test/query/test_model_decisions.py test_model_decisions。冲突回包不能凭其正文取得肯定结论和写入资格。合法 D2 和 A1 仍准确，异常文本不外泄。

## 2. 验收

- [x] 2.1 TASK-143 [SC-163 / TEST-163、SC-164 / TEST-164、SC-165 / TEST-165、SC-166 / TEST-166] 独立运行四组选择器、基础与插件回归及冻结配对，复核实际客户端派发数、预算和合成消息路径。确认预览可用，结构检查通过。
